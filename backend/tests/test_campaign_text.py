from types import SimpleNamespace

import pytest

from ai.providers.translator import translate_text
from ai.validators import check_translation_preservation, evaluate_quality_checks
from app.core.demographics import ENABLED
from app.services.campaign_text import render
from app.workers.audience_import_worker import _validate_contact_row
from tests.test_gmail import admin

FACTS = {
    "event": "Pulse Polio Drive",
    "date": "2026-12-15",
    "venue": "District PHCs",
    "cost": "Free",
    "contact": "1075",
}
SOURCE = "Pulse Polio Drive on {{date}} at District PHCs. Free. 1075."
HINDI = "पल्स पोलियो अभियान {{date}} को जिले के सभी PHC में। निःशुल्क। १०७५।"


class Translator:
    name = "test"
    model = "offline"

    async def generate(self, *, prompt, system):
        assert "{{date}}" not in prompt and "__SVPH1__" in prompt
        return HINDI.replace("{{date}}", "__SVPH1__")


@pytest.mark.asyncio
async def test_placeholder_integrity():
    source = "{{recipient_name}} {{district}} {{date}} {{location}} {{date}}"

    class Echo:
        async def generate(self, *, prompt, system):
            return prompt.split("Text to translate:\n")[1]

    assert await translate_text(source, "en", "hi", Echo()) == source
    for wrong in [
        "{{तारीख}}",
        "{{location}}",
        "__SVPH1__ __SVPH1__",
        "",
        "__SVPH1__ {{new}}",
    ]:

        class Bad:
            async def generate(self, wrong=wrong, **kwargs):
                return wrong

        with pytest.raises(ValueError):
            await translate_text(SOURCE, "en", "hi", Bad())
    assert render(source, {"date": FACTS["date"]})["missing"] == {
        "recipient_name": "recipient",
        "district": "campaign",
        "location": "campaign",
    }
    assert (
        render(
            "{{recipient_name}}",
            {"recipient_name": "fake"},
            SimpleNamespace(full_name="अंशु"),
        )["text"]
        == "अंशु"
    )
    assert render("{{recipient_name}}", {}, SimpleNamespace(full_name="{{date}}"))[
        "missing"
    ]


def test_multilingual_facts():
    hi = HINDI.replace("{{date}}", "१५ दिसंबर २०२६")
    source = render(SOURCE, FACTS)["text"]
    assert not check_translation_preservation(source, hi, FACTS)

    def failed(text):
        result = evaluate_quality_checks(
            text=text, language="hi", channel="sms", key_facts=FACTS, source_text=source
        )
        return {check.id: check.detail for check in result.checks if not check.passed}

    assert not failed(hi)
    assert "unresolved" in failed(HINDI)["required_facts"]
    for wrong in ["निःशुल्क नहीं", "₹50"]:
        assert "required_facts" in failed(hi.replace("निःशुल्क", wrong))
    for wrong in ["new 9999", "स्थान: दिल्ली", "2026-12-16"]:
        assert failed(hi + " " + wrong)
    for day in ["१५/१२/२०२६", "১৫-১২-২০২৬", "15 December 2026", "૧૫/૧૨/૨૦૨૬"]:
        assert not check_translation_preservation("2026-12-15", day)
    assert check_translation_preservation("{{date}}", "{{DATE}}")


async def exercise(client, sink, monkeypatch):
    monkeypatch.setattr(
        "ai.router.build_provider", lambda *args, **kwargs: Translator()
    )
    headers = await admin(client, sink)

    async def post(endpoint, body):
        return await client.post("/api/v1/" + endpoint, headers=headers, json=body)

    translated = await post(
        "ai/translate",
        {"text": SOURCE, "source_language": "en", "target_language": "hi"},
    )
    assert translated.status_code == 200, translated.text
    assert not translated.json()["preservation_warnings"]
    preview = await post(
        "ai/render",
        {"texts": {"hi": translated.json()["translated_text"]}, "values": FACTS},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["hi"]["text"] == HINDI.replace(
        "{{date}}", FACTS["date"]
    ).replace("१०७५", "1075")
    assert (
        await post(
            "ai/render", {"texts": {"hi": HINDI}, "values": {"date": "{{location}}"}}
        )
    ).status_code == 422
    if not ENABLED:
        return
    row = {
        "full_name": "Asha",
        "email": "demo@example.com",
        "age": "32",
        "gender": "Woman",
        "occupation": "Teacher",
    }
    assert isinstance(_validate_contact_row({**row, "age": "121"}), list)
    valid = _validate_contact_row(row)
    assert valid["age"] == 32
    saved = await post("audiences", valid)
    assert saved.status_code == 201, saved.text
    assert (await post("audiences", {**valid, "age": -1})).status_code == 422

    async def listed():
        return (
            await client.get(
                "/api/v1/audiences?age=32&gender=woman&occupation=teacher",
                headers=headers,
            )
        ).json()["data"]

    assert len(await listed()) == 1
    ast = {
        "op": "and",
        "children": [
            {"field": field, "operator": op, "value": v}
            for field, op, v in [
                ("age", "gte", 30),
                ("age", "lte", 40),
                ("gender", "eq", "woman"),
                ("occupation", "eq", "teacher"),
            ]
        ],
    }
    response = await post("governance/segments/preview", {"filter_ast": ast})
    assert response.json()["matched_count"] == 1, response.text
    changed = await client.patch(
        "/api/v1/audiences/" + saved.json()["id"], headers=headers, json={"age": None}
    )
    assert changed.status_code == 200 and not await listed()


@pytest.mark.asyncio
async def test_campaign_fields(async_client, development_mail_sink, monkeypatch):
    await exercise(async_client, development_mail_sink, monkeypatch)


def test_submit_stops_unresolved_campaign_facts():
    from app.services.campaign_text import validate_submission

    snapshot = {"rendered_variants": {"sms": {"hi": "{{recipient_name}} · {{date}}"}}}
    with pytest.raises(ValueError):
        validate_submission(snapshot)
    validate_submission({**snapshot, "campaign_values": {"date": "2026-12-15"}})
    with pytest.raises(ValueError):
        validate_submission(
            {"rendered_variants": {"email": {"hi": {"subject": "{{unknown}}"}}}}
        )
