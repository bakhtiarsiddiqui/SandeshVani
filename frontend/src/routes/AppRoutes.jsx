/**
 * routes/AppRoutes.jsx
 *
 * Centralised routing definition for SandeshVani.
 *
 * SandeshVani uses an in-memory router (useState-based) rather than
 * React Router / browser history API. This module documents the route
 * identifiers and owns the top-level route-switching logic that was
 * previously inlined in App.jsx.
 *
 * Route constants are the single source of truth for navigation targets.
 * Components navigate by calling navigate(ROUTES.X) rather than hard-coding strings.
 */

export const ROUTES = {
  HOME: "home",
  LOGIN: "login",
  REGISTER: "register",
  VERIFY_EMAIL: "verify-email",
  FORGOT_PASSWORD: "forgot-password",
  RESET_PASSWORD: "reset-password",
  ORG_SELECT: "org-select",
  DASHBOARD: "dashboard",
};

/**
 * Derive the initial route from the current URL query parameters.
 * Handles deep-links for email verification and password reset tokens.
 *
 * @returns {string} One of the ROUTES values
 */
export function getInitialRoute() {
  if (typeof window === "undefined") return ROUTES.LOGIN;
  const params = new URLSearchParams(window.location.search);
  if (params.get("reset_token")) return ROUTES.RESET_PASSWORD;
  if (params.get("verify_token")) return ROUTES.VERIFY_EMAIL;
  const view = params.get("view");
  if (window.location.pathname === "/login" && [ROUTES.FORGOT_PASSWORD, ROUTES.RESET_PASSWORD, ROUTES.VERIFY_EMAIL].includes(view)) return view;
  if (window.location.pathname === "/register") return ROUTES.REGISTER;
  return window.location.pathname === "/" ? ROUTES.HOME : ROUTES.LOGIN;
}

/**
 * Remove one-time auth token parameters from the URL after they have
 * been captured in component state, to prevent leaking tokens in browser
 * history or referer headers.
 */
export function stripAuthTokensFromUrl() {
  if (typeof window === "undefined") return;
  const params = new URLSearchParams(window.location.search);
  let changed = false;
  for (const key of ["verify_token", "reset_token"]) {
    if (params.has(key)) {
      params.delete(key);
      changed = true;
    }
  }
  if (changed) {
    const query = params.toString();
    const nextUrl = query
      ? `${window.location.pathname}?${query}${window.location.hash}`
      : `${window.location.pathname}${window.location.hash}`;
    window.history.replaceState({}, document.title, nextUrl);
  }
}
