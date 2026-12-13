# SandeshVani Frontend Architecture

This document describes the structure, boundaries, routing, authentication, and conventions of the **SandeshVani** React frontend (`frontend/src/`).

---

## 1. Technology Stack

- **Framework**: React 19 (JavaScript, no TypeScript)
- **Build & Dev Server**: Vite 8
- **Styling**: Tailwind CSS 3 + DaisyUI 4 (`@fontsource/mukta` for Devanagari + Latin typography)
- **HTTP Client**: Axios (`src/api/client.js`)
- **Testing**: Vitest 5 (`@testing-library/react`, `jsdom`), Playwright (E2E in `frontend/e2e/`)
- **Linting**: ESLint 10

---

## 2. Directory Responsibilities

```text
frontend/src/
├── __tests__/                  # Integration & flow tests (AuthContext, Login, ProtectedRoute, workspaceAccess, DirectAdminDashboardAccess)
├── api/                        # HTTP transport & endpoint definitions
│   ├── client.js               # Authoritative Axios instance, auth/CSRF/org headers, 401 refresh queue
│   ├── audiences.js            # Backward-compatible re-export of api/endpoints/audiences.js
│   ├── audiences.test.js       # Unit tests for audience API client
│   └── endpoints/              # Domain-grouped API endpoint modules
│       ├── index.js            # Barrel export for endpoints
│       └── audiences.js        # Canonical audience & CSV import API functions
├── assets/                     # Static images and SVGs
├── components/
│   ├── __tests__/              # Component unit tests
│   ├── dashboard/              # Reusable dashboard widgets (StatTile, DispatchPanel, DispatchGauge, ApprovalQueue)
│   ├── fx/                     # Visual/decorative auth shell & WebGL scene (AuthLayout, PointerGlow, SignalScene)
│   ├── layout/                 # Application shell & chrome (AppShell, SidebarNavigation, PageHeader)
│   ├── shared/                 # Barrel for cross-workspace shared components
│   └── ui/                     # Reusable UI primitives (Alert, Button, ConfirmDialog, DataTable, EmptyState, FormField, Input, LoadingSkeleton, StatusBadge)
├── context/                    # Canonical AuthContext implementation (AuthContext.jsx, authContextDefinition.js, useAuth.js, index.js)
├── contexts/                   # Canonical alias barrel for context/ (index.js, auth/index.js)
├── hooks/                      # Reusable React hooks (useCountUp.js)
├── layouts/                    # Semantic layout wrappers (AdminLayout.jsx, ManagerLayout.jsx -> AppShell; PublicLayout.jsx -> AuthLayout)
├── pages/
│   ├── OrgSelect.jsx           # Backward-compatible re-export of pages/workspaces/OrgSelect.jsx
│   ├── Overview.jsx            # Backward-compatible re-export of pages/workspaces/Overview.jsx
│   ├── auth/                   # Unauthenticated flows (Login, Register, VerifyEmail, ForgotPassword, ResetPassword)
│   └── workspaces/             # Authenticated workspace pages (Overview, OrgSelect, RoleWorkspaces)
├── routes/                     # Routing constants, URL token helpers, and route guards
│   ├── AppRoutes.jsx           # ROUTES constants, getInitialRoute(), stripAuthTokensFromUrl()
│   ├── ProtectedRoute.jsx      # Authentication & permission guard
│   └── RoleGuard.jsx           # Semantic alias re-exporting ProtectedRoute
├── services/                   # Application-level orchestration & domain validation
│   ├── audienceService.js      # Payload normalization, import job polling, endpoint re-exports
│   └── organizationService.js  # Organization slug/name validation & provisioning helpers
├── utils/
│   └── workspaceAccess.js      # Presentation-only RBAC navigation & workspace visibility logic
├── App.jsx                     # Top-level AppProvider, AppRouter, and Dashboard workspace switcher
└── main.jsx                    # React root mount with Mukta fonts and PointerGlow
```

---

## 3. Routing & Navigation Architecture

SandeshVani uses an **in-memory state router** (`AppRouter` in `src/App.jsx`) backed by route constants in `src/routes/AppRoutes.jsx`:

- **Unauthenticated Routes** (wrapped in `AuthLayout`):
  - `login` (`ROUTES.LOGIN`)
  - `register` (`ROUTES.REGISTER`)
  - `verify-email` (`ROUTES.VERIFY_EMAIL`) — also triggered via `?verify_token=...`
  - `forgot-password` (`ROUTES.FORGOT_PASSWORD`)
  - `reset-password` (`ROUTES.RESET_PASSWORD`) — also triggered via `?reset_token=...`
- **One-time token hygiene**: `getInitialRoute()` reads `verify_token` / `reset_token` from `window.location.search`, and `stripAuthTokensFromUrl()` cleans them via `window.history.replaceState` so tokens do not linger in browser history.
- **Authenticated Flow**:
  - After login or session restoration (`/auth/refresh` + `/auth/me` + `/platform/me`), authenticated users land directly in `<Dashboard />` (no mandatory intermediate `OrgSelect` interstitial).
  - Inside `<Dashboard />`, `AppShell` renders `SidebarNavigation` with items computed by `getVisibleNavigation(permissions, platformRoles, roles, activeOrg)` from `src/utils/workspaceAccess.js`.
  - When `activeOrg === null`, `Overview` renders the inline **Institutional Organization Setup** card, and `Organization Management` remains functional. Other organization-scoped workspaces display a contextual **Organization Context Required** alert with direct actions to set up or select an organization.

---

## 4. Authentication & Authorization Architecture

- **State & Persistence**:
  - `src/context/AuthContext.jsx` manages `user`, `activeOrg`, `organizations`, `roles`, `platformRoles`, `platformPermissions`, and `permissions`.
  - Access tokens, CSRF tokens, and the active organization ID are held **in memory** inside `src/api/client.js` (not `localStorage`) and restored via HttpOnly refresh cookie (`POST /auth/refresh`) on mount.
  - Platform roles (`/platform/me`) and tenant roles (`/auth/me`) are fetched separately so tenant roles never imply platform-level privileges.
- **Route & Workspace Guards**:
  - `ProtectedRoute` (`src/routes/ProtectedRoute.jsx`, aliased as `src/routes/RoleGuard.jsx`) enforces `isAuthenticated` and optional `requiredPermissions`.
  - `canAccessWorkspace()` and `getVisibleNavigation()` control presentation-only UI navigation; backend RBAC and PostgreSQL Row-Level Security (RLS) remain the authoritative security boundary.

---

## 5. API & Service Boundaries

- **`src/api/client.js`**: Single authoritative Axios instance. Attaches `Authorization: Bearer <token>`, `X-CSRF-Token`, and `X-Organization-ID` headers, and handles single-flight `401` token refresh with a queued replay mechanism.
- **`src/api/endpoints/`**: Thin, stateless HTTP endpoint functions (e.g., `audiences.js`).
- **`src/services/`**: Domain-level orchestration, payload normalization, validation, and async polling (`audienceService.js`, `organizationService.js`) without duplicating Axios setup.

---

## 6. Guidelines for Adding New Pages & Components

1. **UI Primitives**: Place generic, reusable UI controls in `src/components/ui/`.
2. **Dashboard Widgets**: Place metric cards, gauges, and overview panels in `src/components/dashboard/`.
3. **Workspaces / Pages**: Add new workspace views in `src/pages/workspaces/` (or domain-specific subfolders under `src/pages/`) and register them in `WORKSPACES` in `src/App.jsx` and `WORKSPACE_NAVIGATION` in `src/utils/workspaceAccess.js`.
4. **API Endpoints**: Add new endpoint modules under `src/api/endpoints/` and re-export them from `src/api/endpoints/index.js`.
5. **Contexts**: Import auth state from `src/contexts` (or `src/context` for legacy compatibility); do not create duplicate React Context providers for auth or organization state.
