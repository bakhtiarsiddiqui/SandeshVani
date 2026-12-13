/**
 * api/endpoints/governance.js
 * Live browser-authenticated API client for segments, campaigns, versions, approvals, and mock execution.
 */

import apiClient from "../client";

export async function listSegments() {
  const { data } = await apiClient.get("/governance/segments");
  return (data.data || []).filter(segment => segment.status !== "archived");
}

export async function createSegment(payload) {
  const { data } = await apiClient.post("/governance/segments", payload);
  return data;
}

export async function createSegmentVersion(segmentId, filterAst) {
  const { data } = await apiClient.post(`/governance/segments/${segmentId}/versions`, {
    filter_ast: filterAst,
  });
  return data;
}

export async function listCampaigns() {
  const { data } = await apiClient.get("/governance/campaigns");
  return data.data || [];
}

export async function getCampaignDetail(campaignId) {
  const { data } = await apiClient.get(`/governance/campaigns/${campaignId}`);
  return data;
}

export async function createCampaign(payload) {
  const { data } = await apiClient.post("/governance/campaigns", payload);
  return data;
}

export async function createCampaignVersion(campaignId, payload) {
  const { data } = await apiClient.post(`/governance/campaigns/${campaignId}/versions`, payload);
  return data;
}

export async function createCampaignContentRevision(campaignId, versionId, renderedVariants) {
  const { data } = await apiClient.post(
    `/governance/campaigns/${campaignId}/versions/${versionId}/content-revisions`,
    { rendered_variants: renderedVariants }
  );
  return data;
}

export async function submitCampaignVersion(campaignId, versionId) {
  const { data } = await apiClient.post(
    `/governance/campaigns/${campaignId}/versions/${versionId}/submit`
  );
  return data;
}

export async function decideCampaignApproval(campaignId, versionId, { decision, rationale }) {
  const { data } = await apiClient.post(
    `/governance/campaigns/${campaignId}/versions/${versionId}/approval`,
    { decision, rationale }
  );
  return data;
}

export async function executeMockCampaign(campaignId, versionId) {
  const { data } = await apiClient.post(
    `/governance/campaigns/${campaignId}/versions/${versionId}/execute`
  );
  return data;
}

export async function getExecutionAnalytics(executionId) {
  const { data } = await apiClient.get(`/governance/executions/${executionId}/analytics`);
  return data;
}
