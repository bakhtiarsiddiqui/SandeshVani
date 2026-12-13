# Campaign facts and audience fields

## Organization workflow

1. Add contacts or upload a CSV in Audience Management. Use **Export filtered CSV** to download the matching pages. The export includes personal contact data. Store it securely.
2. In Audience Segmentation, preview a filter, save it and select the saved version. Editing creates a new version. The AI assistant uses the same editor for inline creation. Save a campaign version before leaving the workspace to keep edits.
3. In AI Campaign Assistant replace the example Pulse Polio brief with verified event, date, venue, cost and contact values. Generate a draft, translate it and review the translated text before accepting. A pending translation is excluded from a campaign version.
4. In Quality & Compliance, select the campaign and segment. Review each language, enter missing campaign values and check the delivery preview. Remove unneeded language text. Save the draft version. If the brief changes, create a new version. A content revision inherits the source version's fact context.
5. Submit the version. A separate approver reviews the content, structured brief and warnings in Governance & Approvals. A successful heuristic check does not establish the accuracy of a public notice.
6. After approval, choose **Open hybrid simulation** from Campaign Management. Check the selected campaign, channels, languages and recipient count. Run the simulation and inspect Delivery Tracking and Analytics. Gmail is a separate opt-in operation.

## Placeholder contract

The server registry lives in `backend/app/services/campaign_text.py`. Use literal double braces around lowercase identifiers. The authenticated `POST /api/v1/ai/render` route requires `campaigns:read` and the normal origin and CSRF checks. For example, a test request can use the following JSON.

```json
{
  "texts": {"hi": "{{recipient_name}}, {{date}} को {{location}} पर आएँ।"},
  "values": {"date": "2026-12-15"}
}
```

The result for each language contains rendered `text` and a `missing` map. This example still needs a campaign location and a recipient name. The preview sends no audience lookup to an AI provider.

| Source | Identifiers |
| --- | --- |
| Explicit campaign values | event, date, time, location, venue, district, village_name, cost, contact |
| Contact record | recipient_name, full_name, name, recipient_district, city, state_code |
| Organization | organization |

Campaign inputs cannot override contact or organization bindings. The server performs a single substitution pass. Unknown placeholders and missing campaign values stop submission. Gmail checks each eligible recipient before constructing the send plan. Missing or malformed bindings stop the batch. Simulation does not authorize a live send.

The version API accepts optional `campaign_values` and `brief_facts`. They are included in the content hash when provided. The review compares values, recognized translations, dates, numeric anchors and selected patterns for additional claims. Unknown paraphrases, names, places, negation and regional phrasing require human verification. Never treat the sample brief as a source of official facts.

## Database compatibility

The existing schema has full_name, email, phone, preferred_language, state_code, district and city. The optional 0019 migration adds nullable age (integer 0–120), gender (up to 60 characters) and occupation (up to 150 characters) to the same RLS-protected audience table. Existing rows remain null. No backfill runs.

**Keep the flag unset on 0017.** After authorization and a verified backup, a schema owner can target only the following revision from the backend directory using the intended migration connection.

```sh
.venv/bin/alembic upgrade 0019_audience_demographics
```

0019 branches directly from 0017. The separate merge revision 0020 joins 0018 and 0019. **Do not use upgrade head for an organization-only upgrade** because it includes Individual User Mode schema changes. Confirm the exact revision before enabling the fields.

After 0019, set `SANDESHVANI_DEMOGRAPHICS=1` in the process environment of both the API and CSV workers before startup. Restart both. This flag is read at import time. Keep the ownership setting unchanged. The downgrade refuses to discard populated demographics.

The list API and segment listing expose `demographics_enabled`. The audience list accepts age, gender, occupation, city and state_code alongside the existing filters. Segment rules accept numeric age with eq, gte and lte and case-insensitive gender and occupation with eq and in. An AND group can define an inclusive age range. Existing CSV headers continue to work. A full header after 0019 is shown below.

```csv
full_name,email,phone,preferred_language,state_code,district,city,age,gender,occupation
```

## Verification on isolated fixtures

- Backend default run passed 225 tests with 13 optional skips. Frontend passed 87 tests. Production build passed with a chunk size warning.
- Separate PostgreSQL runs exercised 0017 with demographics disabled and 0019 with demographics enabled, as well as the merged head. Chromium exercised the demographic form, date preview, segment selection, version approval, 10,000-recipient simulation and analytics on a disposable database.
- The AI job, translation, approval, mock execution and analytics test used a deterministic test provider. Gmail tests substituted the Google transport. Neither suite verifies live provider output or real delivery.
- Additional PostgreSQL checks passed for Gmail isolation (2), individual audience isolation (1), AI, distribution, token and post-commit behavior (21), and the RLS integration suite (20). The latter suite initially exposed a downgrade guard incompatible with forced RLS. All 20 cases passed on rerun after replacing the query with a database constraint. An explicit populated-row rollback attempt retained the record, as did the subsequent upgrade to the merge revision.
- Redis integration was unavailable. No live Google, Gemini, Groq or Ollama request was used for these checks.

## Files changed in this task

The following 47 source and test files changed in addition to this document.

- `backend/ai/facts.py`
- `backend/ai/providers/translator.py`
- `backend/ai/router.py`
- `backend/ai/schemas.py`
- `backend/ai/tests/test_feature1_e2e.py`
- `backend/ai/validators.py`
- `backend/alembic/versions/0019_audience_demographics.py`
- `backend/alembic/versions/0020_merge_audience_ownership.py`
- `backend/app/api/v1/audiences.py`
- `backend/app/api/v1/governance.py`
- `backend/app/core/demographics.py`
- `backend/app/distribution/gmail_plan.py`
- `backend/app/models/audience_member.py`
- `backend/app/repositories/audience_repo.py`
- `backend/app/schemas/audience.py`
- `backend/app/schemas/governance.py`
- `backend/app/services/audience_import_service.py`
- `backend/app/services/campaign_text.py`
- `backend/app/services/governance_service.py`
- `backend/app/services/segment_filters.py`
- `backend/app/workers/audience_import_worker.py`
- `backend/tests/conftest.py`
- `backend/tests/test_audience_import_worker.py`
- `backend/tests/test_browser_organization.py`
- `backend/tests/test_campaign_text.py`
- `backend/tests/test_gmail.py`
- `backend/tests/test_postgres_api_rls.py`
- `backend/tests/test_postgres_org_repairs.py`
- `frontend/e2e/organization.mjs`
- `frontend/src/App.jsx`
- `frontend/src/components/CampaignPreview.jsx`
- `frontend/src/components/SegmentSelector.jsx`
- `frontend/src/components/__tests__/CampaignFields.test.jsx`
- `frontend/src/components/__tests__/GovernanceTargets.test.jsx`
- `frontend/src/components/ai/AIStudio.jsx`
- `frontend/src/components/ai/AudiencePersonalizationSection.jsx`
- `frontend/src/components/ai/ContentGenerationSection.jsx`
- `frontend/src/components/ai/MultilingualTranslationSection.jsx`
- `frontend/src/components/ai/QualityComplianceSection.jsx`
- `frontend/src/components/ai/aiConstants.js`
- `frontend/src/components/ai/anchors.js`
- `frontend/src/components/audienceCsv.js`
- `frontend/src/components/distribution/DistributionStudio.jsx`
- `frontend/src/hooks/useCampaignPreview.js`
- `frontend/src/pages/workspaces/GovernancePanel.jsx`
- `frontend/src/pages/workspaces/RoleWorkspaces.jsx`
- `frontend/src/pages/workspaces/Segments.jsx`
