# Role-based MVP workspaces

This milestone introduces separate landing workspaces for the five established SandeshVani roles while preserving the existing Gunmetal Blue / Warm Concrete / Saffron Gold visual system, Mukta typography, Tailwind CSS 3 and DaisyUI 4.

## What is included

- Permission-driven navigation and role-appropriate default landing pages.
- Overview, audience, segmentation, consent/suppression, campaigns, content/templates, approvals, mock distribution, analytics, organization administration, organization settings, audit and platform administration screens.
- Platform role context endpoint GET /api/v1/platform/me, which returns only global role assignments belonging to the authenticated user.
- Frontend unit coverage for the five role permission profiles and multiple-role combinations.

## Release status

The Milestones 1–3 release has live organization-scoped APIs for audience,
segments, consent/suppression, templates, campaigns, approval, AI assistance,
distribution and analytics. The UI uses those endpoints where the relevant
workspace feature is enabled; role-aware landing pages remain responsible for
hiding actions a user cannot perform.

Distribution is intentionally simulated. Email, SMS, WhatsApp, push and web
channel outcomes are persisted for the academic demonstration, but no external
provider can send a real message. Personal Individual User Mode is preserved in
the working tree but is not included in the release database.

## Verification required before merge

Run backend Ruff lint/format and the full pytest suite; run frontend lint, Vitest and Vite production build; then run desktop/mobile Chromium smoke tests with users assigned each of the five established role profiles. The Platform Operator user must have an actual PlatformRoleAssignment; organization membership alone must never expose Platform Administration.
