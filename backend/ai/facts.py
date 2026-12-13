"""Conservative equivalences for structured facts. Unknown wording needs review."""

import re
import unicodedata
from datetime import date

from app.services.campaign_text import TOKEN

MONTHS = "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split()
ENGLISH = (
    (
        "January February March April May June July August "
        "September October November December"
    )
    .lower()
    .split()
)
ANCHOR = re.compile(r"{{[^{}]+}}|\d+(?:[-/:.]\d+)*")


def normalize(text):
    text = "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c
        for c in unicodedata.normalize("NFC", text)
    )
    text = re.sub(r"[–—−‑]", "-", text.casefold())
    for idx, (hi, en) in enumerate(zip(MONTHS, ENGLISH, strict=True), 1):
        text = re.sub(
            rf"(?<!\d)(\d{{1,2}})\s+(?:{hi}|{en}|{en[:3]})[ ,]+(\d{{4}})(?!\d)",
            rf"\g<1>/{idx}/\2",
            text,
        )

    def canonical(m):
        a, b, c = m.groups()
        try:
            return (
                date(int(c), int(b), int(a)).isoformat()
                if len(c) == 4
                else date(int(a), int(b), int(c)).isoformat()
            )
        except ValueError:
            return m[0]

    return re.sub(
        r"(?<!\d)(\d{4}|\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{1,2})(?!\d)",
        canonical,
        text,
    )


def meaning(text):
    text = normalize(text)
    for pattern, replacement in (
        (r"निःशुल्क|निशुल्क|मुफ़?्त|बिना शुल्क|विनामूल्य|বিনামূল্যে|இலவசம்|ఉచితం|મફત|ಉಚಿತ|ਮੁਫ਼ਤ", "free"),
        (r"पल्स पोलियो (?:अभियान|ड्राइव)", "pulse polio drive"),
        (
            r"(?:जिला|ज़िला|जिले|ज़िले)(?: के)?(?: सभी)? "
            r"(?:phcs?|पीएचसी|प्राथमिक स्वास्थ्य केंद्र(?:ों)?)",
            "district phcs",
        ),
    ):
        text = re.sub(pattern, replacement, text)
    return " ".join(text.split())


def fact_warnings(text, facts):
    warnings = []
    body = meaning(TOKEN.sub(" ", text))
    for key, value in facts.items():
        if not value:
            continue
        expected = meaning(value)
        if TOKEN.search(value) or "{{" + key + "}}" in text:
            warnings.append(
                f"Key fact '{key}' is unresolved. Confirm the value before delivery."
            )
        elif not re.search(r"(?<!\w)" + re.escape(expected) + r"(?!\w)", body) or (
            expected == "free"
            and re.search(
                r"not free|free नहीं|free नही|free नहीं है|free "
                r"नहीं होगा|free of charge नहीं",
                body,
            )
        ):
            warnings.append(f"Key fact '{key}' ('{value}') not found in draft text.")
    return warnings
