# SandeshVani frontend

React and Vite client for the organization-mode Milestones 1–3 release. It provides authenticated role-aware workspaces for audience, governance, AI campaign assistance, simulated distribution and analytics.

## Local development

Create `frontend/.env.local` with the API base URL:

```ini
VITE_API_URL=http://127.0.0.1:8000/api/v1
```

Then run:

```bash
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

## Verification

```bash
npm test -- --run
npm run build
```

On 13 December 2026, Vitest passed 16 files and 67 tests; the production Vite
build passed. The simulator UI represents simulated messages only and cannot
contact external email, SMS, WhatsApp, push or web providers. Individual User
Mode is not enabled for this release.
