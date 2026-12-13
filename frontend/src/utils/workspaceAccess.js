/**
 * Presentation-only navigation derived from API-issued permissions,
 * organizational roles, and the separately authenticated platform-role context.
 */

export const WORKSPACE_NAVIGATION = [
  // MAIN
  { id: "overview", label: "Overview", group: "MAIN", permissions: [] },

  // CAMPAIGN OPERATIONS
  { id: "campaigns", label: "Campaign Management", group: "CAMPAIGN OPERATIONS", permissions: ["campaigns:read"] },
  { id: "ai-campaigns", label: "AI Campaign Assistant", group: "CAMPAIGN OPERATIONS", permissions: ["campaigns:read", "campaigns:create"] },
  { id: "audience", label: "Audience Management", group: "CAMPAIGN OPERATIONS", permissions: ["audiences:read"] },
  { id: "segments", label: "Audience Segmentation", group: "CAMPAIGN OPERATIONS", permissions: ["segments:read"] },

  // GOVERNANCE
  { id: "approvals", label: "Governance & Approvals", group: "GOVERNANCE", permissions: ["approvals:read"] },
  { id: "audit", label: "Audit Logs", group: "GOVERNANCE", permissions: ["audit:read"] },

  // ADMINISTRATION
  { id: "organization", label: "Organization Management", group: "ADMINISTRATION", permissions: ["organization:read", "members:read"] },
  { id: "content", label: "Communication Channels", group: "ADMINISTRATION", permissions: ["templates:read", "templates:create"] },
  { id: "analytics", label: "Analytics & Reports", group: "ADMINISTRATION", permissions: ["analytics:read", "campaigns.analytics.view"] },
  { id: "roles", label: "User & Role Management", group: "ADMINISTRATION", permissions: ["roles:read", "roles:assign"] },
  { id: "org-settings", label: "Settings", group: "ADMINISTRATION", permissions: ["organization:update"] },

  // Additional / Platform
  { id: "consent", label: "Consent & Suppression", group: "CAMPAIGN OPERATIONS", permissions: ["consent:read", "suppression:read"] },
  { id: "distribution", label: "Mock Distribution", group: "CAMPAIGN OPERATIONS", permissions: ["distribution:mock_execute", "campaigns.distribution.manage"] },
  { id: "platform", label: "Platform Administration", group: "ADMINISTRATION", permissions: [], platformOnly: true },
];

export const REQUIRED_ADMIN_WORKSPACES = [
  "overview",
  "campaigns",
  "ai-campaigns",
  "audience",
  "segments",
  "approvals",
  "audit",
  "organization",
  "content",
  "analytics",
  "roles",
  "org-settings",
];

export function normalizeRoleName(role) {
  const value = typeof role === "string" ? role : role?.name;
  if (typeof value !== "string") return "";
  const normalized = value.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
  const aliases = {
    org_admin: "organization_administrator",
    organization_admin: "organization_administrator",
    admin: "organization_administrator",
    comms_team: "communication_team",
    content_manager: "communication_team",
    post_manager: "communication_team",
    super_admin: "platform_operator",
    platform_admin: "platform_operator",
  };
  return aliases[normalized] || normalized;
}

export function hasPlatformRole(platformRoles = []) {
  return (Array.isArray(platformRoles) ? platformRoles : [])
    .some((role) => normalizeRoleName(role) === "platform_operator");
}

export function isAuthorizedAdmin(roles = [], platformRoles = [], permissions = [], activeOrg = undefined) {
  if (hasPlatformRole(platformRoles)) return true;
  const names = (Array.isArray(roles) ? roles : []).map(normalizeRoleName);
  if (names.includes("organization_administrator") || names.includes("admin")) return true;
  if (permissions.includes("organization:update") || permissions.includes("members:create")) return true;
  if (activeOrg === null) return true;
  return false;
}

export function getVisibleNavigation(permissions = [], platformRoles = [], roles = null, activeOrg = undefined) {
  const platformRole = hasPlatformRole(platformRoles);
  const isDashboardContext = roles !== null || activeOrg !== undefined;

  if (isDashboardContext) {
    if (platformRole && (!permissions || permissions.length === 0) && (!roles || roles.length === 0)) {
      return [
        { id: "overview", label: "Overview", group: "MAIN" },
        { id: "platform", label: "Platform Administration", group: "ADMINISTRATION" },
      ];
    }

    const normalizedRoles = (Array.isArray(roles) ? roles : []).map(normalizeRoleName);
    const isOrgAdmin = normalizedRoles.includes("organization_administrator") || normalizedRoles.includes("admin");
    const isSetupMode = activeOrg === null;

    if (isOrgAdmin || isSetupMode) {
      return [
        { id: "overview", label: "Overview", group: "MAIN" },
        { id: "campaigns", label: "Campaign Management", group: "CAMPAIGN OPERATIONS" },
        { id: "ai-campaigns", label: "AI Campaign Assistant", group: "CAMPAIGN OPERATIONS" },
        { id: "audience", label: "Audience Management", group: "CAMPAIGN OPERATIONS" },
        { id: "segments", label: "Audience Segmentation", group: "CAMPAIGN OPERATIONS" },
        ...WORKSPACE_NAVIGATION.filter(item =>
          ["distribution", "consent"].includes(item.id) && activeOrg &&
          item.permissions.some(permission => permissions.includes(permission))
        ),
        { id: "approvals", label: "Governance & Approvals", group: "GOVERNANCE" },
        { id: "audit", label: "Audit Logs", group: "GOVERNANCE" },
        { id: "organization", label: "Organization Management", group: "ADMINISTRATION" },
        { id: "content", label: "Communication Channels", group: "ADMINISTRATION" },
        { id: "analytics", label: "Analytics & Reports", group: "ADMINISTRATION" },
        { id: "roles", label: "User & Role Management", group: "ADMINISTRATION" },
        { id: "org-settings", label: "Settings", group: "ADMINISTRATION" },
        ...(platformRole ? [{ id: "platform", label: "Platform Administration", group: "ADMINISTRATION" }] : []),
      ];
    }
  }

  // Base permission-based filtering (maintains strict compatibility with role-filtered specs)
  const permissionSet = new Set(Array.isArray(permissions) ? permissions : []);
  const baseOrder = [
    ...(isDashboardContext && permissionSet.has("campaigns:content:update")
      ? [WORKSPACE_NAVIGATION.find(item => item.id === "ai-campaigns")] : []),
    { id: "overview", label: "Overview", group: "MAIN", permissions: [] },
    { id: "audience", label: "Audience & Contacts", group: "CAMPAIGN OPERATIONS", permissions: ["audiences:read"] },
    { id: "segments", label: "Segments", group: "CAMPAIGN OPERATIONS", permissions: ["segments:read"] },
    { id: "consent", label: "Consent & Suppression", group: "CAMPAIGN OPERATIONS", permissions: ["consent:read", "suppression:read"] },
    { id: "campaigns", label: "Campaigns", group: "CAMPAIGN OPERATIONS", permissions: ["campaigns:read"] },
    { id: "content", label: "Posts & Templates", group: "ADMINISTRATION", permissions: ["templates:read", "templates:create"] },
    { id: "approvals", label: "Approvals Queue", group: "GOVERNANCE", permissions: ["approvals:read"] },
    { id: "distribution", label: "Mock Distribution", group: "CAMPAIGN OPERATIONS", permissions: ["distribution:mock_execute", "campaigns.distribution.manage"] },
    { id: "analytics", label: "Delivery Analytics", group: "ADMINISTRATION", permissions: ["analytics:read", "campaigns.analytics.view"] },
    { id: "organization", label: "Members & Roles", group: "ADMINISTRATION", permissions: ["members:read", "roles:read"] },
    { id: "org-settings", label: "Organization Settings", group: "ADMINISTRATION", permissions: ["organization:update"] },
    { id: "audit", label: "Audit Log", group: "GOVERNANCE", permissions: ["audit:read"] },
    { id: "platform", label: "Platform Administration", group: "ADMINISTRATION", permissions: [], platformOnly: true },
  ];

  return baseOrder.filter((item) => {
    if (item.id === "overview") return true;
    if (item.platformOnly) return platformRole;
    return item.permissions.some((permission) => permissionSet.has(permission));
  }).map(({ id, label, group }) => ({
    id,
    label: id === "content" && !permissionSet.has("templates:create") ? "Template Library" : label,
    group,
  }));
}

export function canAccessWorkspace(workspaceId, permissions = [], platformRoles = [], roles = null, activeOrg = undefined) {
  if (workspaceId === "overview") return true;
  if (workspaceId === "platform") return hasPlatformRole(platformRoles);
  if (isAuthorizedAdmin(roles, platformRoles, permissions, activeOrg)) return true;
  return getVisibleNavigation(permissions, platformRoles, roles, activeOrg).some((item) => item.id === workspaceId);
}

export function getDefaultWorkspace(roles = [], platformRoles = [], permissions = []) {
  if (hasPlatformRole(platformRoles)) return "platform";
  const names = (Array.isArray(roles) ? roles : []).map(normalizeRoleName);
  const preferred = [
    ["organization_administrator", "organization"],
    ["campaign_manager", "campaigns"],
    ["communication_team", "content"],
    ["approver", "approvals"],
  ];
  for (const [roleName, workspace] of preferred) {
    if (names.includes(roleName) && canAccessWorkspace(workspace, permissions, platformRoles, roles)) return workspace;
  }
  return "overview";
}
