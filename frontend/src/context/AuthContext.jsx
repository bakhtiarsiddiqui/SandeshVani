import { useState, useEffect, useCallback } from "react";
import apiClient, {
  setAccessToken,
  setCsrfToken,
  setActiveOrgId,
  clearAccessToken,
  registerAuthFailureCallback,
} from "../api/client";
import AuthContext from "./authContextDefinition";

function formatApiError(err, fallback = "Operation failed. Please try again.") {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => d.msg || "Invalid input").join("; ");
  }
  if (err?.message === "Network Error") {
    return "Cannot connect to the backend server. Please verify the API server is running on http://127.0.0.1:8000.";
  }
  return err?.message || fallback;
}

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [activeOrg, setActiveOrg] = useState(null);
  const [organizations, setOrganizations] = useState([]);
  const [roles, setRoles] = useState([]);
  const [platformRoles, setPlatformRoles] = useState([]);
  const [platformPermissions, setPlatformPermissions] = useState([]);
  const [permissions, setPermissions] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  const clearAuthState = useCallback(() => {
    setUser(null);
    setActiveOrg(null);
    setOrganizations([]);
    setRoles([]);
    setPlatformRoles([]);
    setPlatformPermissions([]);
    setPermissions([]);
    clearAccessToken();
    setCsrfToken(null);
    setActiveOrgId(null);
  }, []);

  const applyAuthSnapshot = useCallback((data) => {
    setUser(data.user || null);
    const resolvedOrg = data.context_mode === "individual" ? null : data.active_organization ?? null;
    setActiveOrg(resolvedOrg);
    if (resolvedOrg?.id) {
      setActiveOrgId(resolvedOrg.id);
    } else {
      setActiveOrgId(null);
    }
    setOrganizations(data.organizations || []);
    setRoles(data.roles || []);
    setPlatformRoles(data.platform_roles || []);
    setPlatformPermissions(data.platform_permissions || []);
    setPermissions(data.permissions || []);
    setError(null);
    return data;
  }, []);

  // Organization-scoped authorization and global platform assignments are
  // retrieved separately. A tenant role never implies platform authority.
  const fetchMe = useCallback(async () => {
    try {
      const [meResponse, platformResponse] = await Promise.all([
        apiClient.get("/auth/me"),
        apiClient.get("/platform/me"),
      ]);
      return applyAuthSnapshot({ ...meResponse.data, ...platformResponse.data });
    } catch (err) {
      if (err.response?.status === 401) {
        clearAuthState();
      }
      throw err;
    }
  }, [applyAuthSnapshot, clearAuthState]);

  useEffect(() => {
    let isMounted = true;
    registerAuthFailureCallback(() => clearAuthState());
    const initAuth = async () => {
      try {
        const refreshRes = await apiClient.post("/auth/refresh");
        if (refreshRes.data?.access_token) {
          setAccessToken(refreshRes.data.access_token);
          if (refreshRes.data.csrf_token) setCsrfToken(refreshRes.data.csrf_token);
          await fetchMe();
        }
      } catch {
        if (isMounted) clearAuthState();
      } finally {
        if (isMounted) setIsLoading(false);
      }
    };
    // StrictMode mounts effects twice. Only the surviving mount may rotate
    // the single-use refresh cookie.
    queueMicrotask(() => { if (isMounted) initAuth(); });
    return () => { isMounted = false; };
  }, [fetchMe, clearAuthState]);

  const login = async (email, password) => {
    setError(null);
    try {
      const response = await apiClient.post("/auth/login", { email, password });
      setAccessToken(response.data.access_token);
      setCsrfToken(response.data.csrf_token);
      await fetchMe();
      return response.data;
    } catch (err) {
      const message = formatApiError(err, "Authentication failed. Please check credentials.");
      setError(message);
      throw new Error(message, { cause: err });
    }
  };

  const register = async (email, password, fullName) => {
    setError(null);
    try {
      const response = await apiClient.post("/auth/register", {
        email, password, full_name: fullName,
      });
      return response.data;
    } catch (err) {
      const message = formatApiError(err, "Registration failed. Please try again.");
      setError(message);
      throw new Error(message, { cause: err });
    }
  };

  const verifyEmail = async (token) => {
    setError(null);
    try {
      const response = await apiClient.post("/auth/verify-email", { token });
      return response.data;
    } catch (err) {
      const message = formatApiError(err, "Email verification failed or token expired.");
      setError(message);
      throw new Error(message, { cause: err });
    }
  };

  const resendVerification = async (email) => {
    try {
      const response = await apiClient.post("/auth/resend-verification", { email });
      return response.data;
    } catch (err) {
      const message = formatApiError(err, "Failed to resend verification.");
      throw new Error(message, { cause: err });
    }
  };

  const logout = async () => {
    try { await apiClient.post("/auth/logout"); }
    finally { clearAuthState(); }
  };

  const logoutAll = async () => {
    try { await apiClient.post("/auth/logout-all"); }
    finally { clearAuthState(); }
  };

  const selectOrg = async (organizationId) => {
    try {
      const response = await apiClient.post("/auth/select-org", { organization_id: organizationId });
      setAccessToken(response.data.access_token);
      setActiveOrgId(response.data.active_organization?.id ?? null);
      const snapshot = await fetchMe();
      if (organizationId && snapshot.active_organization?.id !== organizationId) {
        throw new Error("Organization selection could not be confirmed.");
      }
      return response.data;
    } catch (err) {
      const message = formatApiError(err, "Failed to switch organization context.");
      setError(message);
      throw new Error(message, { cause: err });
    }
  };

  const createOrg = async (name, slug) => {
    setError(null);
    const cleanName = (name || "").trim();
    const cleanSlug = (slug || "").trim().toLowerCase();
    if (!cleanName || !cleanSlug) {
      const msg = "Please enter both organization name and unique tenant identifier (slug).";
      setError(msg);
      throw new Error(msg);
    }
    if (!/^[a-z0-9-]+$/.test(cleanSlug)) {
      const msg = "Tenant slug can only contain lowercase letters, numbers, and hyphens.";
      setError(msg);
      throw new Error(msg);
    }
    try {
      const response = await apiClient.post("/organizations", {
        name: cleanName,
        slug: cleanSlug,
      });
      const newOrg = response.data;
      try {
        await selectOrg(newOrg.id);
      } catch (err) {
        setOrganizations(old => [...old.filter(org => org.id !== newOrg.id), newOrg]);
        throw new Error("Organization created. Select it from your organization list to retry activation. " + err.message, { cause: err });
      }
      return newOrg;
    } catch (err) {
      const message = formatApiError(err, "Failed to create organization.");
      setError(message);
      throw new Error(message, { cause: err });
    }
  };

  const requestPasswordReset = async (email) => {
    try {
      const response = await apiClient.post("/auth/password-recovery", { email });
      return response.data;
    } catch (err) {
      const message = formatApiError(err, "Failed to request password reset.");
      throw new Error(message, { cause: err });
    }
  };

  const confirmPasswordReset = async (token, newPassword) => {
    try {
      const response = await apiClient.post("/auth/password-reset", {
        token, new_password: newPassword,
      });
      return response.data;
    } catch (err) {
      const message = formatApiError(err, "Failed to reset password.");
      throw new Error(message, { cause: err });
    }
  };

  const value = {
    user, activeOrg, organizations, roles, platformRoles, platformPermissions, permissions,
    isAuthenticated: Boolean(user), isLoading, error,
    login, register, verifyEmail, resendVerification, logout, logoutAll,
    selectOrg, createOrg, requestPasswordReset, confirmPasswordReset, fetchMe,
    hasPermission: (permission) => permissions.includes(permission),
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export default AuthContext;
