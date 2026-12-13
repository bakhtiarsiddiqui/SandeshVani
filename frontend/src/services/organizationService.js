/**
 * services/organizationService.js
 *
 * Application-level business operations for organization lifecycle.
 * Orchestrates API calls and applies domain validation rules that are
 * independent of React component state.
 *
 * Rules:
 * - Slug must be lowercase letters, numbers and hyphens only.
 * - Slug must be 3–63 characters.
 * - Name must be non-empty after trimming.
 */

import apiClient from "../api/client";

/**
 * Validate an organization name and slug before submitting.
 * @param {string} name
 * @param {string} slug
 * @returns {{ valid: boolean, error: string|null }}
 */
export function validateOrgInput(name, slug) {
  const cleanName = (name || "").trim();
  const cleanSlug = (slug || "").trim().toLowerCase();

  if (!cleanName) {
    return { valid: false, error: "Organization name is required." };
  }
  if (!cleanSlug) {
    return { valid: false, error: "Tenant identifier (slug) is required." };
  }
  if (!/^[a-z0-9-]+$/.test(cleanSlug)) {
    return {
      valid: false,
      error: "Slug may only contain lowercase letters, numbers, and hyphens.",
    };
  }
  if (cleanSlug.length < 3 || cleanSlug.length > 63) {
    return { valid: false, error: "Slug must be between 3 and 63 characters." };
  }
  return { valid: true, error: null };
}

/**
 * Provision a new institutional organization.
 * @param {string} name
 * @param {string} slug
 * @returns {Promise<{ organization: object, selectResponse: object }>}
 */
export async function provisionOrganization(name, slug) {
  const cleanName = name.trim();
  const cleanSlug = slug.trim().toLowerCase();

  const orgResponse = await apiClient.post("/organizations", {
    name: cleanName,
    slug: cleanSlug,
  });
  const newOrg = orgResponse.data;

  const selectResponse = await apiClient.post("/auth/select-org", {
    organization_id: newOrg.id,
  });

  return { organization: newOrg, selectResponse: selectResponse.data };
}

/**
 * Switch the active organization context.
 * @param {string} organizationId
 * @returns {Promise<object>} select-org response
 */
export async function switchOrganization(organizationId) {
  const response = await apiClient.post("/auth/select-org", {
    organization_id: organizationId,
  });
  return response.data;
}
