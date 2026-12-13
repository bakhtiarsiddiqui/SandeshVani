/**
 * layouts/PublicLayout.jsx
 *
 * Layout wrapper for unauthenticated / public-facing pages (login, register, verify, reset).
 * Re-exports AuthLayout from its canonical location in components/fx/.
 * Consumers: App.jsx AppRouter, future public pages.
 */
export { default } from "../components/fx/AuthLayout";
