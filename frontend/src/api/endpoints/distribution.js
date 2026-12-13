/**
 * api/endpoints/distribution.js
 * Live browser-authenticated API client for Milestone 3 scheduling, multichannel distribution,
 * hybrid simulation, delivery tracking, engagement, feedback, and analytics.
 */

import apiClient from "../client";

// ---------- Schedules ----------

export async function listSchedules() {
  const { data } = await apiClient.get("/distribution/schedules");
  return data;
}

export async function createSchedule(payload) {
  const { data } = await apiClient.post("/distribution/schedules", payload);
  return data;
}

export async function updateSchedule(scheduleId, payload) {
  const { data } = await apiClient.patch(`/distribution/schedules/${scheduleId}`, payload);
  return data;
}

export async function cancelSchedule(scheduleId) {
  const { data } = await apiClient.delete(`/distribution/schedules/${scheduleId}`);
  return data;
}

// ---------- Campaign Execution, Duplication, Pause / Resume / Cancel ----------

export async function duplicateCampaign(campaignId, title) {
  const { data } = await apiClient.post(`/distribution/campaigns/${campaignId}/duplicate`, {
    title: title || undefined,
  });
  return data;
}

export async function executeCampaignDistribution(campaignId, payload) {
  const { data } = await apiClient.post(`/distribution/campaigns/${campaignId}/execute`, payload);
  return data;
}

export async function listExecutions(limit = 50) {
  const { data } = await apiClient.get("/distribution/executions", { params: { limit } });
  return data;
}

export async function pauseExecution(executionId) {
  const { data } = await apiClient.post(`/distribution/executions/${executionId}/pause`);
  return data;
}

export async function resumeExecution(executionId, runImmediately = true) {
  const { data } = await apiClient.post(
    `/distribution/executions/${executionId}/resume`,
    null,
    { params: { run_immediately: runImmediately } }
  );
  return data;
}

export async function cancelExecution(executionId) {
  const { data } = await apiClient.delete(`/distribution/executions/${executionId}`);
  return data;
}

// ---------- Delivery Messages & Append-Only Event History ----------

export async function listDistributionMessages(params = {}) {
  const { data } = await apiClient.get("/distribution/messages", { params });
  return data;
}

export async function getMessageEvents(messageId) {
  const { data } = await apiClient.get(`/distribution/messages/${messageId}/events`);
  return data;
}

// ---------- Analytics & Report Exports ----------

export async function getExecutionAnalytics(executionId) {
  const { data } = await apiClient.get(`/distribution/analytics/${executionId}`);
  return data;
}

export async function compareExecutionAnalytics(limit = 10) {
  const { data } = await apiClient.get("/distribution/analytics/compare", { params: { limit } });
  return data;
}

export async function exportExecutionAnalytics(executionId, format = "csv") {
  const { data } = await apiClient.get(`/distribution/analytics/${executionId}/export`, {
    params: { format },
    responseType: format === "csv" ? "text" : "json",
  });
  return data;
}

// ---------- Feedback & Sentiment ----------

export async function listFeedback(params = {}) {
  const { data } = await apiClient.get("/distribution/feedback", { params });
  return data;
}

export async function submitFeedback(payload) {
  const { data } = await apiClient.post("/distribution/feedback", payload);
  return data;
}

// ---------- Hybrid Simulation Engine, Configs & Non-PII Profiles ----------

export async function runSimulation(executionId, payload = {}) {
  const { data } = await apiClient.post(`/distribution/simulations/${executionId}/run`, payload);
  return data;
}

export async function listSimulationConfigs() {
  const { data } = await apiClient.get("/distribution/simulation-configs");
  return data;
}

export async function createSimulationConfig(payload) {
  const { data } = await apiClient.post("/distribution/simulation-configs", payload);
  return data;
}

export async function updateSimulationConfig(configId, payload) {
  const { data } = await apiClient.patch(`/distribution/simulation-configs/${configId}`, payload);
  return data;
}

export async function listSimulationProfiles() {
  const { data } = await apiClient.get("/distribution/simulation-profiles");
  return data;
}

export async function createSimulationProfile(payload) {
  const { data } = await apiClient.post("/distribution/simulation-profiles", payload);
  return data;
}
