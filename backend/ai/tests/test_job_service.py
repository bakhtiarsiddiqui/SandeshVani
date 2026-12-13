import uuid
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from ai.job_service import AIGenerationJobService


@pytest.mark.asyncio
async def test_create_is_idempotent_and_cancellable(test_db_session):
    organization_id, user_id = uuid.uuid4(), uuid.uuid4()
    service = AIGenerationJobService(test_db_session, organization_id)
    job = await service.create(user_id, "key-12345", {"channel": "sms"})
    same = await service.create(user_id, "key-12345", {"channel": "sms"})
    assert same.id == job.id
    assert job.status == "queued"
    assert job.stage == "queued"
    cancelled = await service.cancel(job.id)
    assert cancelled.status == "cancelled"
    assert cancelled.stage == "cancelled"


@pytest.mark.asyncio
async def test_job_is_not_visible_cross_tenant(test_db_session):
    job = await AIGenerationJobService(test_db_session, uuid.uuid4()).create(
        uuid.uuid4(), "key-12345", {"channel": "sms"}
    )
    with pytest.raises(HTTPException) as error:
        await AIGenerationJobService(test_db_session, uuid.uuid4()).get(job.id)
    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_sensitive_instructions_flag_set_on_create(test_db_session):
    service = AIGenerationJobService(test_db_session, uuid.uuid4())
    job = await service.create(
        uuid.uuid4(),
        "sensitive-key-1234",
        {"channel": "sms", "key_facts": {"contact": "person@example.com"}},
    )
    assert job.sensitive is True


@pytest.mark.asyncio
async def test_idempotency_conflict_recovers_existing_job(test_db_session):
    org_id, user_id = uuid.uuid4(), uuid.uuid4()
    service = AIGenerationJobService(test_db_session, org_id)
    first = await service.create(user_id, "race-key-9999", {"channel": "sms"})

    # Simulate concurrent race where _find_existing initially missed first, then
    # hits IntegrityError
    calls = 0
    real_find = service._find_existing

    async def raced_find(uid, key):
        nonlocal calls
        calls += 1
        if calls == 1:
            return None
        return await real_find(uid, key)

    with patch.object(service, "_find_existing", side_effect=raced_find):
        recovered = await service.create(user_id, "race-key-9999", {"channel": "sms"})
    assert recovered.id == first.id
