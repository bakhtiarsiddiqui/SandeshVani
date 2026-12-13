import WorkspaceDialog from "./components/ui/WorkspaceDialog";
import Landing from "./pages/Landing";
import OrganizationOverview from "./pages/workspaces/OrganizationOverview";
import { ProfileEditor } from "./pages/workspaces/OrganizationTools";
import { useState, useCallback, useEffect, useMemo } from "react";
import { AuthProvider, useAuth } from "./context";
import AppShell from "./components/layout/AppShell";
import Button from "./components/ui/Button";
import Alert from "./components/ui/Alert";
import ProtectedRoute from "./routes/ProtectedRoute";
import Login from "./pages/auth/Login";
import Register from "./pages/auth/Register";
import VerifyEmail from "./pages/auth/VerifyEmail";
import ForgotPassword from "./pages/auth/ForgotPassword";
import ResetPassword from "./pages/auth/ResetPassword";
import OrgSelect from "./pages/workspaces/OrgSelect";
import Overview from "./pages/workspaces/Overview";
import AuthLayout from "./components/fx/AuthLayout";
import { ROUTES, getInitialRoute, stripAuthTokensFromUrl } from "./routes/AppRoutes";
import {
  AnalyticsWorkspace, ApprovalsWorkspace, AudienceWorkspace, CampaignManagerWorkspace,
  CommunicationWorkspace, ConsentWorkspace, DistributionWorkspace, OrganizationAdminWorkspace,
  OrganizationSettingsWorkspace, PlatformAdministrationWorkspace, SegmentsWorkspace, AuditWorkspace,
  AICampaignAssistantWorkspace, UserRoleManagementWorkspace,
} from "./pages/workspaces/RoleWorkspaces";
import { canAccessWorkspace, getDefaultWorkspace, getVisibleNavigation } from "./utils/workspaceAccess";

const WORKSPACES = {
  audience: AudienceWorkspace, segments: SegmentsWorkspace, consent: ConsentWorkspace,
  campaigns: CampaignManagerWorkspace, "ai-campaigns": AICampaignAssistantWorkspace,
  content: CommunicationWorkspace, approvals: ApprovalsWorkspace,
  distribution: DistributionWorkspace, analytics: AnalyticsWorkspace, organization: OrganizationAdminWorkspace,
  roles: UserRoleManagementWorkspace,
  "org-settings": OrganizationSettingsWorkspace, audit: AuditWorkspace, platform: PlatformAdministrationWorkspace,
};

function Dashboard({ onManageOrganizations }) {
  const { activeOrg, organizations = [], logout, permissions, roles, platformRoles, user, selectOrg } = useAuth();
  const [showOrgModal, setShowOrgModal] = useState(false);
  const [switchingId, setSwitchingId] = useState(null);
  const [switchError, setSwitchError] = useState("");
  const navItems = useMemo(
    () => getVisibleNavigation(permissions, platformRoles, roles, activeOrg),
    [permissions, platformRoles, roles, activeOrg]
  );
  const defaultWorkspace = getDefaultWorkspace(roles, platformRoles, permissions);
  const [activeWorkspace, setActiveWorkspace] = useState(defaultWorkspace);
  // Derive a valid page when an organization switch or role revocation changes grants.
  const selected = navItems.some((item) => item.id === activeWorkspace)
    ? activeWorkspace
    : defaultWorkspace;
  const Workspace = WORKSPACES[selected];

  const handleSwitchOrg = async (orgId) => {
    setSwitchingId(orgId);
    setSwitchError("");
    try {
      await selectOrg(orgId);
      setShowOrgModal(false);
    } catch (err) {
      setSwitchError(err.message || "Failed to switch organization context.");
    } finally {
      setSwitchingId(null);
    }
  };

  const actions = (
    <div className="flex items-center gap-1">
      {organizations.length > 1 && (
        <Button variant="ghost" size="sm" onClick={() => setShowOrgModal(true)}>
          Switch organization
        </Button>
      )}
      {!activeOrg && organizations.length > 0 && (
        <Button variant="primary" size="sm" onClick={() => setShowOrgModal(true)}>
          Select organization
        </Button>
      )}
      {!activeOrg && organizations.length === 0 && (
        <Button variant="primary" size="sm" onClick={() => setActiveWorkspace("overview")}>
          + Create organization
        </Button>
      )}
      <span className="hidden sm:inline text-xs text-base-content/60">{user?.email || ""}</span>
      <ProfileEditor />
      <Button variant="ghost" size="sm" onClick={logout}>
        Sign out
      </Button>
    </div>
  );

  const [simulationTarget, setSimulationTarget] = useState(null);
  const navigate = useCallback((target, campaignId) => {
    if (canAccessWorkspace(target, permissions, platformRoles, roles, activeOrg)) {
      setSimulationTarget(target === "distribution" && typeof campaignId === "string" ? {org:activeOrg?.id,campaignId} : null);
      if (target !== selected) {
        window.history.replaceState({ workspace: selected }, "");
        window.history.pushState({ workspace: target }, "");
      }
      setActiveWorkspace(target);
    }
  }, [permissions, platformRoles, roles, activeOrg, selected]);

  useEffect(() => {
    const restore = ({ state }) => {
      setSimulationTarget(null);
      setActiveWorkspace(navItems.some(item => item.id === state?.workspace) ? state.workspace : defaultWorkspace);
    };
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, [navItems, defaultWorkspace]);

  const displayRoles = [...(platformRoles || []), ...(roles || [])];
  const orgDisplayName = activeOrg?.name || (organizations.length > 0 ? "Select organization context" : "Setup Required (No organization)");

  return (
    <AppShell
      activeNav={selected}
      onNavigate={navigate}
      navItems={navItems}
      headerActions={actions}
      organizationName={orgDisplayName}
      roles={displayRoles}
    >
      {/* Organization Switcher Dialog / Modal */}
      {showOrgModal && (
        <WorkspaceDialog aria-labelledby="org-switch-modal-title" busy={!!switchingId} onDismiss={() => setShowOrgModal(false)}>
          <div className="w-full max-w-lg rounded-xl border border-base-300 bg-base-100 p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between border-b border-base-300 pb-3">
              <div>
                <h3 id="org-switch-modal-title" className="text-base font-bold text-base-content">Switch Institutional Organization</h3>
                <p className="text-xs text-base-content/60">Choose an active tenant context to manage your resources.</p>
              </div>
              <Button variant="ghost" size="sm" onClick={() => setShowOrgModal(false)}>✕</Button>
            </div>
            {switchError && (
              <Alert variant="error" title="Switch Error">{switchError}</Alert>
            )}
            <div className="max-h-60 overflow-y-auto space-y-2">
              {organizations.map((org) => {
                const isActive = activeOrg?.id === org.id;
                return (
                  <div key={org.id} className={`flex items-center justify-between p-3 rounded-lg border ${isActive ? "border-primary bg-primary/10" : "border-base-300 bg-base-200/50"}`}>
                    <div>
                      <span className="font-semibold text-sm text-base-content">{org.name}</span>
                      <span className="ml-2 font-mono text-xs text-base-content/60">({org.slug})</span>
                      {isActive && <span className="ml-2 text-xs font-bold text-primary bg-primary/10 px-1.5 py-0.5 rounded">Active</span>}
                    </div>
                    {isActive ? (
                      <Button size="sm" variant="outline" disabled>Current</Button>
                    ) : (
                      <Button size="sm" variant="primary" isLoading={switchingId === org.id} onClick={() => handleSwitchOrg(org.id)}>
                        Switch
                      </Button>
                    )}
                  </div>
                );
              })}
            </div>
            <div className="flex items-center justify-between pt-2 border-t border-base-300">
              <Button variant="outline" size="sm" onClick={onManageOrganizations}>
                + Provision New Organization
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setShowOrgModal(false)}>Close</Button>
            </div>
          </div>
        </WorkspaceDialog>
      )}

      {selected === "overview" ? (
        activeOrg ? <OrganizationOverview canOpenStudio={navItems.some(item => item.id === "ai-campaigns")} key={activeOrg.id} permissions={permissions} onNavigateWorkspace={navigate} /> : <Overview actions={null} onNavigateWorkspace={navigate} />
      ) : !activeOrg && selected !== "platform" && selected !== "organization" ? (
        <div className="max-w-2xl mx-auto my-8 p-6 bg-base-100/90 backdrop-blur-sm border border-base-300 rounded-lg shadow-sm space-y-4 text-center">
          <Alert variant="warning" title="Organization Context Required">
            This module operates within an active institutional tenant. Please provision or select an organization to proceed.
          </Alert>
          <div className="flex justify-center gap-2 pt-2">
            <Button variant="primary" onClick={() => setActiveWorkspace("overview")}>
              Go to Organization Setup
            </Button>
            <Button variant="outline" onClick={() => setActiveWorkspace("organization")}>
              Organization Management
            </Button>
            {organizations.length > 0 && (
              <Button variant="outline" onClick={() => setShowOrgModal(true)}>
                Select Organization
              </Button>
            )}
          </div>
        </div>
      ) : Workspace ? (
        <ProtectedRoute>
          <Workspace initialCampaignId={simulationTarget?.org === activeOrg?.id ? simulationTarget?.campaignId : undefined} key={activeOrg?.id} onNavigateWorkspace={navigate} permissions={permissions} roles={roles} platformRoles={platformRoles} />
        </ProtectedRoute>
      ) : (
        activeOrg ? <OrganizationOverview canOpenStudio={navItems.some(item => item.id === "ai-campaigns")} key={activeOrg.id} permissions={permissions} onNavigateWorkspace={navigate} /> : <Overview actions={null} onNavigateWorkspace={navigate} />
      )}
    </AppShell>
  );
}

function AppRouter() {
  const { isAuthenticated, isLoading } = useAuth();
  const [route, setRoute] = useState(getInitialRoute);
  const [verifyEmailAddress, setVerifyEmailAddress] = useState("");
  const [verifyToken, setVerifyToken] = useState(() => typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("verify_token") || "" : "");
  const [resetToken, setResetToken] = useState(() => typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("reset_token") || "" : "");
  const navigate = useCallback((target) => {
    if ([ROUTES.LOGIN, ROUTES.REGISTER, ROUTES.VERIFY_EMAIL, ROUTES.FORGOT_PASSWORD, ROUTES.RESET_PASSWORD].includes(target)) {
      const path = target === ROUTES.REGISTER ? "/register" : target === ROUTES.LOGIN ? "/login" : "/login?view=" + target;
      if (window.location.pathname + window.location.search !== path) {
        window.history.pushState(null, "", path);
      }
    }
    setRoute(target);
  }, []);
  // Strip one-time auth tokens from the URL after capturing them in state.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const tokenView = params.get("reset_token") ? ROUTES.RESET_PASSWORD : params.get("verify_token") ? ROUTES.VERIFY_EMAIL : null;
    stripAuthTokensFromUrl();
    if (tokenView) {
      const clean = new URL(window.location.href);
      clean.pathname = "/login";
      clean.searchParams.set("view", tokenView);
      window.history.replaceState(null, "", clean);
    }
    const restore = () => {
      setResetToken("");
      setVerifyToken("");
      setVerifyEmailAddress("");
      setRoute(getInitialRoute());
    };
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, []);
  if (isLoading) return <div className="min-h-screen flex items-center justify-center bg-base-200"><div className="text-center space-y-3"><div className="inline-block w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" /><p className="text-sm text-base-content/60 font-medium">Authenticating institutional session…</p></div></div>;
  if (isAuthenticated) {
    if (route === ROUTES.ORG_SELECT) {
      return (
        <div className="min-h-screen bg-base-200 py-8 px-4">
          <OrgSelect onSelectComplete={() => navigate(ROUTES.DASHBOARD)} />
        </div>
      );
    }
    return (
      <ProtectedRoute onNavigateToLogin={() => navigate(ROUTES.LOGIN)}>
        <Dashboard onManageOrganizations={() => navigate(ROUTES.ORG_SELECT)} />
      </ProtectedRoute>
    );
  }
  if (route === ROUTES.HOME) return <Landing />;
  return <AuthLayout>
    {route === ROUTES.REGISTER && <Register onNavigateLogin={() => navigate(ROUTES.LOGIN)} onNavigateVerify={(email, token) => { setVerifyEmailAddress(email); if (token) setVerifyToken(token); navigate(ROUTES.VERIFY_EMAIL); }} />}
    {route === ROUTES.VERIFY_EMAIL && <VerifyEmail initialEmail={verifyEmailAddress} initialToken={verifyToken} onNavigateLogin={() => { setVerifyToken(""); navigate(ROUTES.LOGIN); }} />}
    {route === ROUTES.FORGOT_PASSWORD && <ForgotPassword onNavigateLogin={() => navigate(ROUTES.LOGIN)} />}
    {route === ROUTES.RESET_PASSWORD && <ResetPassword initialToken={resetToken} onNavigateLogin={() => { setResetToken(""); navigate(ROUTES.LOGIN); }} />}
    {(route === ROUTES.LOGIN || route === ROUTES.ORG_SELECT || route === ROUTES.DASHBOARD) && <Login onNavigateRegister={() => navigate(ROUTES.REGISTER)} onNavigateForgot={() => navigate(ROUTES.FORGOT_PASSWORD)} onNavigateVerify={(email) => { setVerifyEmailAddress(email); navigate(ROUTES.VERIFY_EMAIL); }} onSuccess={() => navigate(ROUTES.DASHBOARD)} />}
  </AuthLayout>;
}

export default function App() {
  return <AuthProvider><AppRouter /></AuthProvider>;
}
