# Organization workflow verification · 13 December 2026

## Applying the repair to an existing workspace

1. Reload the app and select the intended organization. Open **Settings → Repair distribution permissions** as a system Organization Administrator with role assignment permission. Check the organization in the header before confirming. This is an explicit write. Repeat for each affected organization. Other signed-in members should refresh their session.
2. In **AI Campaign Assistant → My recent AI jobs**, choose **Check job**. A job beyond its 15-minute deadline must be marked failed and submitted again. A queued job or one with a stale lease can be resumed by its original author. The history view is a snapshot. Use Check job for current status. Check AI providers confirms reachability. Generation is independently tested below.
3. For development, the API starts a background task for a newly submitted or resumed job after commit. It shares the queue and row locks with the standalone worker. Set `AI_EMBEDDED_WORKER=false` to disable that behavior. Production and scheduled simulations need a standalone worker. Run `.venv/bin/python -m ai.worker --no-mock-executions` from backend using the intended database and the same provider configuration. The local-only launcher intentionally clears cloud keys. The standalone worker can process pre-existing queued work. Check the target before starting it.
4. Open **Audience Segmentation**. Choose a filter, preview the count and up to 25 matching names, and save. Add rule supports AND/OR and nested groups. Edit creates an immutable version. Duplicate opens an unsaved copy. Archive before deleting. Referenced segments must stay archived. Deletion hides the segment while preserving its history and reserved name. Demo filters are unsaved until explicitly saved.
5. Use the saved active version when preparing a campaign. Review and approve the exact content using another authorized account. Launch the hybrid simulation. Inspect **Delivery Tracking → Events**, then **Analytics** or **Analytics & Reports**. Gmail is optional and separate. See [Gmail setup](GMAIL.md).

## Findings and changes

| Area | Finding | Behavior after repair |
| --- | --- | --- |
| AI | A read-only check found an unclaimed job, an API process and no standalone AI worker. The job later exceeded its deadline. Polling stopped on navigation or a request error. | Development dispatch targets exactly one tenant/job. The worker enforces lease ownership and provider timeouts. Polling resumes across tabs, retries transient failures and pauses with a visible message. Cancellation locks the job and records completion. No stale result may overwrite a cancellation. |
| Segments | A generic governance form coexisted with local sample cards. The count always excluded inactive records. | One organization-scoped workspace uses stored filter versions. Explicit status rules can include inactive contacts in preview. Delivery remains active-only. Geography, English/Hindi preference, status, email/phone availability and recorded engagement are supported. Engagement can include simulated events for existing contacts. Age, gender and occupation have no stored audience fields in 0017. |
| Distribution | Five of eight active organizations had no distribution grant on their built-in administrator role. Revision 0017 enumerated roles without setting tenant context. Forced RLS can hide those roles. New organization seeding uses tenant context. | Admin repair compares only the three M3 permissions against the existing role map. It adds only missing expected grants for system roles in the selected tenant and audits changes. A repeat request writes nothing when complete. Custom roles are unchanged. Review intentionally removed baseline grants before confirming. |
| Analytics | Legacy permissions enabled UI requests the API rejected. A failed management request could prevent all reports from loading. The selector and detail fetches could race. | Controls require the exact endpoint permission. Analytics-only users use the comparison API. Requests are isolated and stale responses ignored. Both entry points use the same persisted execution data, including simulated feedback and sentiment. |
| Organization | Profile editing was a placeholder. Organization deletion via ORM could cascade to dependent records. | Update the name and slug in Settings or Organization Management. Archive deactivates access. Delete requests deactivate access and enter retention review. Both require an administrator, typed action and slug, reason and confirmation. Pending work and Gmail grants block closure. No physical purge or automatic retention deadline was introduced. |
| Gmail | An unconfigured installation could still display live controls. | Settings explains setup, and the live launcher requires an active connection and server-side switch. Simulation remains independent. No live email was sent. |

## API additions

All paths use the existing /api/v1 prefix. Organization context, permission checks and normal origin/CSRF protections apply. No new database migration is required for these repairs.

- POST /ai/jobs/{job_id}/resume
- POST /governance/segments/preview and /governance/segments/save
- PUT and DELETE /governance/segments/{segment_id}
- POST /governance/segments/{segment_id}/archive
- PATCH /organizations/{organization_id}/profile
- POST /organizations/{organization_id}/reconcile-distribution and /organizations/{organization_id}/closure

## Verification

- Backend pytest over tests and ai/tests with isolated PostgreSQL enabled passed 269 tests. Two were skipped in that invocation. The opt-in browser test passed separately. The Redis broker smoke test was unavailable.
- Vitest passed 78 tests in 18 files. Vite production build passed with a chunk-size warning. jsdom reported missing optional canvas support.
- Chromium ran against a fresh 0017 database under a restricted role. It covered login, organization creation and activation, profile save and reload, permissions repair, unconfigured Gmail, empty analytics, audience creation and CSV import, consent, preview and stored segment, template, campaign, Gemini generation, Hindi translation, saving the generated message, independent approval, simulation, persisted analytics after reload, CSV export and logout.
- Real Gemini used gemini-3.1-flash-lite on a synthetic clinic brief with other providers disabled. The final SMS simulation used one imported and 9,999 synthetic recipients. Persisted results were 9,874 delivered, 126 permanently failed, 14,113 engagement events and 15 synthetic feedback entries. No external campaign dispatch occurred.
- Separate API regressions removed a grant from a disposable administrator fixture, observed 403, restored it, checked idempotence and verified the audit event. They also tested cross-tenant denial, stale revisions, archive and retained deletion, expired AI jobs and unauthorized access. Migration 0018 was exercised only in disposable test databases.
- No changes were applied to the existing database. Its legacy grants and existing jobs were left untouched.

To repeat the browser check, use a disposable PostgreSQL cluster with a role allowed to create test roles and databases. From backend set SANDESHVANI_PG_TEST_URL to that isolated admin URL, SV_BROWSER=1, SV_GEMINI=1 and SV_SHOTS to a separate output directory. Run `.venv/bin/python -m pytest tests/test_browser_organization.py`. This opt-in test uses the configured Gemini key for a synthetic request and translation. Omit SV_GEMINI for the non-provider browser path.

## Changed files in this repair

- [backend/.env.example](../../backend/.env.example)
- [backend/ai/job_service.py](../../backend/ai/job_service.py)
- [backend/ai/job_worker.py](../../backend/ai/job_worker.py)
- [backend/ai/router.py](../../backend/ai/router.py)
- [backend/ai/schemas.py](../../backend/ai/schemas.py)
- [backend/ai/tests/test_job_worker.py](../../backend/ai/tests/test_job_worker.py)
- [backend/app/api/router.py](../../backend/app/api/router.py)
- [backend/app/api/v1/governance.py](../../backend/app/api/v1/governance.py)
- [backend/app/api/v1/organization_settings.py](../../backend/app/api/v1/organization_settings.py)
- [backend/app/core/config.py](../../backend/app/core/config.py)
- [backend/app/main.py](../../backend/app/main.py)
- [backend/app/services/governance_service.py](../../backend/app/services/governance_service.py)
- [backend/app/services/segment_filters.py](../../backend/app/services/segment_filters.py)
- [backend/tests/test_browser_organization.py](../../backend/tests/test_browser_organization.py)
- [backend/tests/test_org_workflow_repairs.py](../../backend/tests/test_org_workflow_repairs.py)
- [backend/tests/test_postgres_org_repairs.py](../../backend/tests/test_postgres_org_repairs.py)
- [docs/implementation/ORGANIZATION_REPAIRS.md](../../docs/implementation/ORGANIZATION_REPAIRS.md)
- [frontend/e2e/organization.mjs](../../frontend/e2e/organization.mjs)
- [frontend/src/api/endpoints/ai.js](../../frontend/src/api/endpoints/ai.js)
- [frontend/src/api/endpoints/governance.js](../../frontend/src/api/endpoints/governance.js)
- [frontend/src/components/__tests__/AIStudio.test.jsx](../../frontend/src/components/__tests__/AIStudio.test.jsx)
- [frontend/src/components/__tests__/DistributionWorkspace.test.jsx](../../frontend/src/components/__tests__/DistributionWorkspace.test.jsx)
- [frontend/src/components/__tests__/WorkspaceRepairs.test.jsx](../../frontend/src/components/__tests__/WorkspaceRepairs.test.jsx)
- [frontend/src/components/ai/AIStudio.jsx](../../frontend/src/components/ai/AIStudio.jsx)
- [frontend/src/components/ai/ContentGenerationSection.jsx](../../frontend/src/components/ai/ContentGenerationSection.jsx)
- [frontend/src/components/distribution/AnalyticsPanel.jsx](../../frontend/src/components/distribution/AnalyticsPanel.jsx)
- [frontend/src/components/distribution/DistributionStudio.jsx](../../frontend/src/components/distribution/DistributionStudio.jsx)
- [frontend/src/components/distribution/GmailControls.jsx](../../frontend/src/components/distribution/GmailControls.jsx)
- [frontend/src/pages/workspaces/OrganizationProfile.jsx](../../frontend/src/pages/workspaces/OrganizationProfile.jsx)
- [frontend/src/pages/workspaces/RoleWorkspaces.jsx](../../frontend/src/pages/workspaces/RoleWorkspaces.jsx)
- [frontend/src/pages/workspaces/Segments.jsx](../../frontend/src/pages/workspaces/Segments.jsx)
- [frontend/src/utils/workspaceAccess.js](../../frontend/src/utils/workspaceAccess.js)
