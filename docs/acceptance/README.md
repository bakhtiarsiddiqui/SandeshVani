# Organization demonstration on PostgreSQL 0019

## Reproduce the browser run

Install dependencies following [local development](../../LOCAL_DEVELOPMENT.md). Install Chromium from the frontend directory with `./node_modules/.bin/playwright install chromium` if absent. Leave port 4173 free. Use a dedicated test PostgreSQL cluster with permission to create temporary databases and roles. Keep credentials in the shell environment. Never point the test suite at the application database.

From the backend directory, with `SANDESHVANI_PG_TEST_URL` set to the PostgreSQL test administrator connection, run

```sh
SANDESHVANI_DEMOGRAPHICS=1 SV_BROWSER=1 .venv/bin/pytest -ra tests/test_browser_organization.py
```

The fixture creates a random database, migrates it to 0019 (or 0017 with demographics disabled), creates a restricted role and starts the API on a loopback port. It registers and verifies two synthetic accounts through the API using the test mail sink. The password is generated for that run. The frontend is served by Vite. The local outbox worker processes the CSV without a Redis broker. The default fixture disables provider credentials for the missing-configuration check. The optional local run also disables both cloud providers. It removes the temporary database and role after the test. Generated screenshots stay local. Set SV_SHOTS to choose their output directory.

## Real local AI run · 13 December 2026

Start the [local model server](../../LOCAL_DEVELOPMENT.md#free-local-generation-on-this-mac), then run the same test with `SV_LOCAL_AI=1 SV_BROWSER=1`. Chromium submits a synthetic Open Clinic brief to FastAPI. A worker claims the queued request under organization RLS. The test checks three distinct generated variations, confirms the primary text contains the required event, date, venue, price and contact, and requests a Hindi draft. Inspect the local model and job history.

The verified English output was “Join us at Town Hall on 2026-12-15 for a FREE Open Clinic, call 1075 for details.” The test fills the template with the returned English draft. The Hindi draft retained the numbers and date but has awkward phrasing and was excluded from approval. The earlier Qwen 1.5B trial introduced a different year. Numeric and placeholder mismatches now block both acceptance buttons until corrected. These checks cannot certify meaning.

The final local run passed in 118.31 seconds with Llama 3.2 3B. The AI suite passed 81 tests, Vitest passed 68 and the production build succeeded. No external messages were sent.

## Walkthrough

1. Sign in with the first verified account. Provision **Example Health Council**, refresh and verify that the organization stays active. Use **My profile** to edit the display name.
2. Open **Audience Management** and add a contact. Upload a UTF-8 CSV with full_name, email, phone, state_code and city columns. Wait for the import result. See audience.
3. Record processing basis and channel consent only with valid evidence. This test uses synthetic evidence for the imported example contact. Create **Active contacts** under **Audience Segmentation**, choose active and save a version. Verify two matches.
4. Under **Communication Channels** create **Clinic notice**, enter an English SMS and save a version. Create **Clinic access** under **Campaign Management**, choose the segment and template, save the version and submit for review.
5. Check AI provider configuration and job history. The default run uses authored text. In local AI mode generation and translation happen before step 4. Personalization, tone and quality still need a live review pass.
6. Check audit evidence. In **User & Role Management**, add the other registered user as **Approver**. Sign in separately, open **Approvals Queue**, inspect the submitted version and record a decision with a rationale.
7. In **Mock Distribution**, select the approved campaign, SMS, English, hybrid mode and accelerated execution. Run the 10,000-recipient simulator. All delivery and engagement outcomes are simulated.
8. Inspect a message under Delivery Tracking, review analytics, download CSV and return to the overview. Sign out and reload to check the session is closed.

The browser path is one specific scenario. The [acceptance matrix](../implementation/MILESTONES_1_3_SUBMISSION.md) separates it from automated component and API coverage.
