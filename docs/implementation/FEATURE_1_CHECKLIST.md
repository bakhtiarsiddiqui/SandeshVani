# Feature 1 implementation checkpoint

The table records implementation and isolated test evidence. See [acceptance status](MILESTONES_1_3_SUBMISSION.md) for the live provider and browser gaps.

| Stage | Status | Evidence / next work |
|---|---|---|
| 1 Provider routing | COMPLETE | Sequential free-provider routing (`gemini`, `groq`, `ollama`) & sensitivity-aware ordering verified (`ai/tests/test_providers.py`). |
| 2 Retry / structured result | COMPLETE | Retry policy and strict fail-closed JSON/variation extraction verified (`ai/structured_output.py`, `ai/providers/factory.py`). |
| 3 Privacy primitives | COMPLETE | Direct identifier masking & calendar-date exclusion verified (`ai/privacy.py`, `ai/tests/test_privacy.py`). |
| 4 Durable jobs | COMPLETE | Persistent model, race-safe idempotency constraint (`uq_ai_job_org_user_key` + nested savepoint recovery), tenant-scoped create/read/cancel API (`ai/tests/test_job_service.py`). |
| 5 Worker recovery | COMPLETE | Claim/lease/heartbeat/deadline-expiry/recovery-exhaustion/cancellation-guard implemented & runnable via `python -m ai.worker` and Celery beat (`ai/job_worker.py`, `ai/worker.py`, `ai/tests/test_job_worker.py`). |
| 6 Migration / RLS | COMPLETE | AI migrations (`0015`, `0016`) and the Milestone 3 distribution migration (`0017`) are applied to the release database. PostgreSQL RLS tests pass under the restricted app role. `0018_individual_user_mode` was tested only on disposable databases. |
| 7 Auth / RBAC / audit | COMPLETE | JWT + `TenantContext` + RBAC + CSRF/Origin checks on browser endpoints; `ai.redaction.override` permission + justification + metadata-only `AuditEvent` (`ai/tests/test_feature1_endpoints.py`). |
| 8 Privacy enforcement | COMPLETE | Known direct identifier patterns are masked in tested worker prompts. Personalization uses segment metadata (`ai/tests/test_feature1_endpoints.py`). |
| 9 Governance revisions | COMPLETE | Campaigns/versions/content-revisions/submit/four-eyes approval/mock execution + analytics integrated end-to-end (`app/api/v1/governance.py`, `ai/tests/test_feature1_e2e.py`). |
| 10 UI | COMPLETE | All 5 AI Studio sections (`ContentGenerationSection`, `MultilingualTranslationSection`, `AudiencePersonalizationSection`, `SentimentToneSection`, `QualityComplianceSection`) wired to live backend endpoints; Vitest + ESLint + Vite build passing. |
| 11 Verification | COMPLETE | Full backend pytest suite passed with two skips, including PostgreSQL RLS coverage. Frontend Vitest passed 16 files / 67 tests and the Vite production build passed on 13 December 2026. |
