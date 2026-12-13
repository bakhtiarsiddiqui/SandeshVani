# SandeshVani acceptance record · 13 December 2026

## Release verification · 13 December 2026

The organization release targets 0019 directly from 0017. The repository includes disabled personal ownership work. Use the [setup instructions](../../LOCAL_DEVELOPMENT.md) and [audience field and placeholder contracts](../CAMPAIGN_FACTS_AND_AUDIENCE.md).

Chromium used a restricted role in isolated PostgreSQL. The Gemini 3.1 Flash Lite job completed through the API and produced three distinct variations. Hindi translation preserved the location and date placeholders and the helpline. The primary English draft passed quality checks and went through independent approval. The simulated run persisted 10,000 messages, 9,893 deliveries and 107 failures. Gmail remained disabled. Generated browser output stays outside the commit.

## Earlier baseline and limitations

**Organization-mode demonstration verified on a disposable 0017 database. Full acceptance remains open.** The baseline used authored text. A second browser test used real local Llama 3.2 generation and Hindi translation. The existing application database was excluded from the run. Individual login remains disabled.

[Reproduce the demonstration](../acceptance/README.md) · [Setup](../../LOCAL_DEVELOPMENT.md) · [API routes](../api/API_CONTRACT.md) · [AI models and jobs](../ai/api.md)

## Feature inventory and acceptance matrix

“Verified” below applies only to the stated scenario. API, isolated worker and component evidence is separate from browser evidence. The review did not exercise every permutation of every control.

| Area | Status | Evidence and remaining work |
| --- | --- | --- |
| M1 · Installation, PostgreSQL, FastAPI, Vite, routing | Verified in isolated setup | Migrated to 0017, restricted NOBYPASSRLS runtime, local HTTP and Chromium. The test app uses a dedicated origin list, mail sink and upload folder. Existing workstation configuration and data were not exercised. |
| Registration, verification, login, profile, logout, restoration | Verified for demo path | API registration and verification of two accounts, browser login, organization activation, reload, profile name change and logout. Recovery and token flows have automated coverage. External mail delivery remains untested. |
| Organizations and RBAC | Partially functional | Browser creates an organization, adds a registered user with Approver role and uses independent approval. Role assignment and revocation use member IDs. Campaign Manager and Communication Team permissions have automated coverage. Full multi-role browser coverage and invitation delivery remain open. |
| Contacts | Partially functional | Persistent name, email, phone, preferred language, state code, district, city and status. Browser creation and API update verified. Search, filtering, cursor pagination and status changes have UI paths. Age, gender and occupation fields are missing on 0017. Language selection for contacts is English or Hindi. |
| CSV | Verified for demo path | A valid upload goes through the durable outbox and local import worker. Validation, duplicate detection and row error handling have backend coverage. Redis transport was skipped. |
| Segmentation | Partially functional | Versioned status, language, district, state and city filters, AND/OR, alternatives and active-recipient counts. Two matches verified. Demographic, occupation, hierarchy and engagement-history filters are missing. |
| Templates and posts | Partially functional | Organization templates are persisted and versioned. A version can retain channel and language variants, subject and body. Name and category are captured at creation. Preview substitutes sample values for full_name and organization. Server validation rejects unknown placeholders. The simulator records events without rendering recipient-specific messages. Standalone post examples remain local. |
| Campaigns | Partially functional | Title, purpose, objective, version metadata, segment and template linkage, immutable content, submission, independent review, cancellation and history. Version date bounds are descriptive. Scheduling is a separate operation. The simple form saves one channel per version. Cancellation requires active schedules and runs to be stopped first. |
| Approval governance | Verified for demo path | Separate signed-in reviewer, decision and rationale. API tests cover self-approval denial, concurrency and mandatory approval. |
| M2 · Provider status, routing and job history | Partially functional | Real local Ollama model and completed job history verified in Chromium. Missing configuration also tested. Cloud routing uses isolated tests. No paid calls. |
| Generation and regeneration | Partially functional | The local worker generated three distinct options and persisted the job. The primary English draft passed the required-fact checks and was used in a template and approved simulation. Live regeneration remains unverified. |
| Translation and personalization | Partially functional | Local English to Hindi translation preserved the date and helpline. The phrasing needs review. Live personalization, translation history and other languages remain open. |
| Sentiment, tone, quality, compliance | Partially functional | Rule-based analysis, sensitive-content and factual-anchor warnings, review UI and campaign integration have automated coverage. Optimized output and human review of actual model drafts remain open. These checks cannot establish truth or legal compliance. |
| M3 · Distribution and scheduling | Verified for demo path | One accelerated English SMS hybrid run completed with 10,000 messages. The fixture matched the imported contact to one nonsynthetic recipient row and counted 9,999 synthetic rows. Every delivery was simulated. Five channel adapters, scheduling, worker dispatch, pause, resume, cancellation and retries have automated coverage. |
| Tracking, feedback and analytics | Verified for demo path | Browser opened persisted delivery events and checked total, delivered, permanently failed, channel and language totals, CSV download and overview. Feedback sentiment, charts, comparisons and JSON export need broader browser coverage. |
| Consent, suppression and audit | Partially functional | Processing basis and consent recorded for the imported fixture. Audit events retrieved in Chromium. Suppression writes have API coverage. The sample history remains illustrative. |
| Settings and platform administration | Partially functional / UI-only | Active organization identity and current platform permissions are live. Global tenant and user lists, operational examples and additional settings are illustrative. No unrestricted cross-tenant API was added. |
| Individual User Mode | Blocked | 0018 remains separate. Tests cover isolated migrations and owner-context checks. Service, AI worker, distribution and navigation parity are incomplete. Keep personal workspaces disabled. |

## Test report

| Check | Result |
| --- | --- |
| Baseline full backend suite before local AI changes with PostgreSQL and Chromium enabled | 253 passed, 1 skipped for missing SANDESHVANI_REDIS_TEST_URL |
| PostgreSQL RLS and migration coverage | API, AI worker, concurrent approvals and distribution exercised on 0017 and head, plus isolated individual-audience transaction reset checks |
| Separate dual-owner SQLite test | 1 passed with SANDESHVANI_DUAL_OWNER_SCHEMA=1 and a test-only workspace override |
| Frontend Vitest | 68 passed across 16 files. JSDOM emitted canvas warnings. |
| Production build | Passed with large-chunk warning |
| Playwright smoke, desktop and mobile Chromium | 9 passed, 1 skipped for desktop-only keyboard check. API responses were intercepted for these smoke tests. |
| Real browser acceptance | Both the baseline and opt-in local generation path passed. The latter ran in 118.31 seconds on disposable PostgreSQL with the Llama 3.2 3B model. |

An initial approval concurrency run used the supplied PostgreSQL maintenance connection directly. It inserted temporary test rows and temporarily disabled user triggers during its cleanup transaction. Cleanup restored the triggers and removed fixture records. The run failed on the old JSON comparison guard. The test now uses disposable migrated databases without altering triggers. An earlier browser assertion also expected an obsolete login heading. The revised test verifies the logout response and signed-out state after reload.

## Release boundary

Keep the original checkpoint and index intact. The working tree includes migration 0018 for isolated testing. A separately staged package excluding that revision has not been certified. Do not run an unqualified Alembic upgrade on the existing database. Keep .env files, credentials, runtime uploads, temporary databases, caches, build output, reports and traces out of version control. The example screenshots use disposable data only.
