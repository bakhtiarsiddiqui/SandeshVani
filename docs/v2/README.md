# SandeshVani V2 review

[Paired screenshot gallery](gallery.html) · [Workflow matrix](PARITY.md) · [Changed frontend files](changed-files.txt) · [Design notes](design.md) · [Contrast](contrast.md) · [Automated accessibility checks](accessibility.md)

## Implementation checklist

- [x] Audit branch feat/ai-campaign-assistant at 0c81fbd, React 19, Vite 8, DaisyUI 4, Tailwind 3. Preserved existing deletions of SandeshVani_AI_Handoff.md and prompts/AGENTS.md. Baseline 87 Vitest passes and 12 [browser captures](baseline/).
- [x] Dual theme with [shared tokens](../../frontend/src/design-tokens.json) and shared components, local artwork and provisional brand.
- [x] Public site, token entry, registration, recovery and organization setup.
- [x] Permission-aware navigation, browser history and primary workspaces.
- [x] Distribution, analytics and governance UI. Sample content separated from live data. Existing platform examples remain illustrative.
- [x] Both-theme desktop review and representative end-to-end regression, including local database workflows.
- [x] Status regression tests, contact lifecycle, version revision and simulated scheduling in both themes.
- [x] All four built-in organization roles tested with server-issued access after session refresh. Platform-only navigation tested via a browser fixture and mixed operator/admin access via Vitest.
- [ ] Exhaustive combinations of custom grants, manual WCAG certification, Redis integration and external delivery remain unverified.

## Evidence

All screenshots use synthetic accounts. The browser harness runs on loopback against disposable PostgreSQL, with cloud AI disabled. The 14 organization views were opened in Chromium in each theme and checked for document overflow at 1280×800, 1440×900 and 1920×1080. The gallery combines 1440 px full-page captures, workflow snapshots and switcher fixtures. Review included screenshot contact sheets and selected full-page imagery. Desktop width checks do not establish mobile parity.

The frontend changed without database, dependency, API, permission policy or provider configuration changes. The added chart requests up to eight records through the existing execution comparison endpoint. The status strip describes the mock distribution flow. Gmail controls retain their separate safeguards. The account form continues to show the existing unavailable individual account option. The personal ownership migration and RLS test alone do not establish a working individual sign-in journey. Scheduling remains in distribution. No unsupported calendar route or legal copy was added.

## Reproduction

Run npm test, npm run lint, npm run build and npm run test:e2e in frontend. For organization regression use [the isolated acceptance setup](../acceptance/README.md) with SV_THEME set to dark or light and SV_SHOTS pointing at a separate screenshot directory for each run. Use plain postgresql:// for SANDESHVANI_PG_TEST_URL. Never point the suite at an application database. Local generation runs use SV_LOCAL_AI=1 and the installed llama3.2:3b model. Tests without it exercise the unavailable-provider path. Authentication smoke tests intercept REST calls. The organization harness uses FastAPI, a migrated database, synthetic accounts, a test mail sink and a worker.

## Backend results

The corrected full python -m pytest -ra run passed 277 tests with five opt-in skips. The first attempt used a driver-qualified DSN which raw asyncpg rejected. The organization Chromium test was subsequently run separately in each theme. Two additional test_gmail_postgres checks passed on a private socket cluster with migration 0019 and migrations/gmail.sql. The documented 0017 setup failed because the current model reads audience_members.age. Google calls were mocked. The individual audience ownership check passed on a separate disposable 0018 database. Redis was unavailable, so the optional outbox broker test remained skipped.

## Frontend and browser results

- npm test passed all 93 tests across 21 files after updating the sidebar grouping assertions and pointing login tests to /login. npm run lint and git diff --check passed.
- npm run build passed. Vite warned about the main chunk exceeding 500 kB. Main JS changed from 157.19 to 160.57 kB gzip and CSS from 17.33 to 19.90 kB gzip. The static hero replaces the old lazy WebGL scene. The landing preview and community photograph add approximately 440 kB of JPEG assets on the public page.
- Browser organization test with providers disabled passed in dark and light. Local inference passed in both themes after increasing the interaction timeout to handle load. The local workflow generated three distinct drafts with the required facts, translated to Hindi, saved a version, obtained independent approval, simulated a 10,000-recipient run and checked persisted analytics and CSV export. Translation checks cover script and preservation warnings. A fluent reviewer should assess wording before use.
- [Dark AI draft](ai-dark/generation.png) · [Light AI draft](ai-light/generation.png) · [Dark Hindi translation](ai-dark/translation.png) · [Light Hindi translation](ai-light/translation.png)
- Checks include keyboard focus and dialog dismissal, theme persistence, an Urdu RTL example, and unblended token contrast. No full screen-reader or WCAG certification. Neither a real Gmail send nor a real external recipient was used.
- npm run test:e2e -- --workers=2 passed 15 Chromium cases with five desktop-only cases skipped on mobile. A previous 30-second multi-page capture timed out. The combined journey now has a 120-second budget. The accessibility-enabled smoke run finished in 35.4 seconds. Both themes passed the 360 px landing and Support test. Browser history, recovery form refresh and removal of verification and reset tokens from the address bar were checked on desktop. All 66 gallery images were present and nonempty.
- The changed-files list covers 39 frontend files. Additional deliverables are under docs/v2, including the report, gallery, verification matrix, design notes, four marks, contrast results and screenshot folders. The test PostgreSQL servers were stopped. No commit, push, merge or deployment was performed.


## Follow-up acceptance checks

The reviewer requested changes on the first version. The author saved a new description, checked the date placeholder and submitted a second version. After independent approval the author refreshed the record and opened simulated distribution. Both browser runs also edited a synthetic contact, toggled inactive and active, and saved, paused, resumed and cancelled a future simulation schedule. No live deliveries were scheduled.

The scheduler now displays device-local input, a selected time zone preview and an explicitly UTC next run column. Cancellation requests confirmation. Status badges preserve unfamiliar API states instead of showing Draft. The approval view requires a manual refresh to load another user's changes.

To repeat the accessibility checks, set SV_AXE to an absolute local path to axe-core 4.10.3 axe.min.js for both browser suites. The checker was installed only in a temporary directory. Checks cover 25 rendered states per theme. The scanner found contrast and keyboard scrolling issues during development. The final results are linked in the accessibility table. These scans do not cover every possible state or constitute an accessibility certification.

## Role and access review

The organization harness assigns and revokes roles on an isolated reviewer account through the member directory. It reloads the session, checks the exact list of visible destinations, and opens each destination for Approver, Campaign Manager and Communication Team. The latter two roles have different creation permissions. The harness checks for contact and campaign creation controls for the manager and their absence for the communication role. The administrator separately runs the end-to-end workflow. The platform fixture checks the existing illustrative tabs. A unit regression covers platform operators who also hold an organization administrator role.

Campaigns, templates and approvals now have a visible record list with version and status information. The browser run tests the pending-only filter, no matching records, selection and submission of a review decision. The author must refresh to see another user's changes.

The individual workspace switch remains unavailable. The backend explicitly sets INDIVIDUAL_WORKSPACES_ENABLED to False in backend/app/api/deps.py. The unaffiliated account can still sign in and provision an organization. No client-side permissions were inferred for personal data.
