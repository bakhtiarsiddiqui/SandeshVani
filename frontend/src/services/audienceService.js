/**
 * services/audienceService.js
 *
 * Application-level business operations for audience management.
 * Wraps the raw API endpoint calls from api/endpoints/audiences.js with
 * domain logic (e.g., polling, payload normalization, error extraction).
 */

import {
  listAudienceMembers,
  createAudienceMember,
  updateAudienceMember,
  uploadAudienceCsv,
  getAudienceImportJob,
  listAudienceImportErrors,
  getApiErrorMessage,
} from "../api/endpoints/audiences";

export {
  listAudienceMembers,
  createAudienceMember,
  updateAudienceMember,
  uploadAudienceCsv,
  getAudienceImportJob,
  listAudienceImportErrors,
  getApiErrorMessage,
};

/**
 * Normalize a contact payload for create/update submission.
 * Optional fields that are blank strings are coerced to null.
 * @param {object} values
 * @returns {object}
 */
export function normalizeContactPayload(values) {
  const payload = { ...values };
  for (const key of ["email", "phone", "district", "state_code", "city"]) {
    if (!payload[key]) payload[key] = null;
  }
  return payload;
}

/**
 * Poll an import job until it reaches a terminal state.
 * Returns an async generator that yields each polled job state.
 * The caller is responsible for cancellation via an AbortSignal.
 *
 * @param {string} jobId
 * @param {number} intervalMs
 * @param {AbortSignal} [signal]
 * @yields {object} job state
 */
export async function* pollImportJob(jobId, intervalMs = 2500, signal) {
  const TERMINAL = ["completed", "completed_with_errors", "failed"];
  while (!signal?.aborted) {
    const job = await getAudienceImportJob(jobId);
    yield job;
    if (TERMINAL.includes(job.status)) break;
    await new Promise((resolve, reject) => {
      const timer = setTimeout(resolve, intervalMs);
      signal?.addEventListener("abort", () => {
        clearTimeout(timer);
        reject(new DOMException("Polling aborted", "AbortError"));
      });
    });
  }
}
