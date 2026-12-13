"""Tenant-safe generation job lifecycle operations."""

# ruff: noqa: E501
from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ai.job_models import AIGenerationJob
from ai.privacy import contains_direct_identifier


class AIGenerationJobService:
    def __init__(self, session: AsyncSession, organization_id: uuid.UUID):
        self.session, self.organization_id = session, organization_id

    async def _find_existing(
        self, user_id: uuid.UUID, key: str
    ) -> AIGenerationJob | None:
        return await self.session.scalar(
            select(AIGenerationJob).where(
                AIGenerationJob.organization_id == self.organization_id,
                AIGenerationJob.requested_by_user_id == user_id,
                AIGenerationJob.idempotency_key == key,
            )
        )

    async def create(
        self,
        user_id: uuid.UUID,
        key: str,
        instructions: dict,
        override_reason: str | None = None,
    ) -> AIGenerationJob:
        existing = await self._find_existing(user_id, key)
        if existing:
            return existing

        is_sensitive = contains_direct_identifier(
            json.dumps(instructions, ensure_ascii=False)
        )

        for attempt in range(2):
            job = AIGenerationJob(
                organization_id=self.organization_id,
                requested_by_user_id=user_id,
                idempotency_key=key,
                status="queued",
                stage="queued",
                instructions=instructions,
                sensitive=is_sensitive,
                redaction_override_reason=override_reason,
                deadline_at=datetime.now(UTC) + timedelta(minutes=15),
            )
            try:
                async with self.session.begin_nested():
                    self.session.add(job)
                    await self.session.flush()
                return job
            except IntegrityError:
                existing = await self._find_existing(user_id, key)
                if existing:
                    return existing
                if attempt == 1:
                    raise
        raise RuntimeError("Failed to create or recover idempotent generation job")

    async def get(self, job_id: uuid.UUID, *, lock: bool = False) -> AIGenerationJob:
        job = await self.session.scalar(
            (
                select(AIGenerationJob).with_for_update()
                if lock
                else select(AIGenerationJob)
            ).where(
                AIGenerationJob.id == job_id,
                AIGenerationJob.organization_id == self.organization_id,
            )
        )
        if job is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Generation job not found")
        return job

    async def cancel(self, job_id: uuid.UUID) -> AIGenerationJob:
        job = await self.get(job_id, lock=True)
        if job.status in {"completed", "failed", "cancelled"}:
            raise HTTPException(status.HTTP_409_CONFLICT, "Generation job is terminal")
        job.status, job.stage, job.worker_token = "cancelled", "cancelled", None
        job.completed_at = datetime.now(UTC)
        job.lease_expires_at = None
        await self.session.flush()
        return job
