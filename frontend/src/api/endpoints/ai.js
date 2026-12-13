/**
 * api/endpoints/ai.js
 * Live browser-authenticated API client for SandeshVani Feature 1 AI services.
 */

import apiClient from "../client";

export function getAiErrorMessage(err, fallback = "AI service request failed.") {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => d.msg || "Validation error").join("; ");
  }
  return err?.message || fallback;
}

export async function createGenerationJob(payload) {
  const { data } = await apiClient.post("/ai/jobs", payload);
  return data;
}

export async function getGenerationJob(jobId) {
  const { data } = await apiClient.get(`/ai/jobs/${jobId}`, { timeout: 12000 });
  return data;
}

export async function cancelGenerationJob(jobId) {
  const { data } = await apiClient.post(`/ai/jobs/${jobId}/cancel`);
  return data;
}

export async function translateContent(payload) {
  const { data } = await apiClient.post("/ai/translate", payload);
  return data;
}

export async function personalizeContent(payload) {
  const { data } = await apiClient.post("/ai/personalize", payload);
  return data;
}

export async function analyzeTone(payload) {
  const { data } = await apiClient.post("/ai/analyze-tone", payload);
  return data;
}

export async function runQualityCheck(payload) {
  const { data } = await apiClient.post("/ai/quality-check", payload);
  return data;
}
