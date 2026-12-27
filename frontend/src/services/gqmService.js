import { API_BASE_URL, apiClient } from './apiClient';

/**
 * Fetch merged GQM comparison summary from data/summary.json via FastAPI.
 */
export async function getGqmSummary(goalId = null) {
  const query = goalId ? `?goal_id=${encodeURIComponent(goalId)}` : '';
  return apiClient.get(`/summary${query}`);
}

/**
 * Fetch all GQM goals (G1-G5), questions, and metric status counts.
 */
export async function getGqmGoals() {
  return apiClient.get('/goals');
}

/**
 * Fetch detailed per-version metrics and supporting JSON details for one goal (e.g. G2).
 */
export async function getGoalDetails(goalId, version = null) {
  const query = version ? `?version=${encodeURIComponent(version)}` : '';
  return apiClient.get(`/goals/${encodeURIComponent(goalId)}${query}`);
}

/**
 * List untouched raw tool/API output files in raw/.
 */
export async function getRawFiles(folder = null) {
  const query = folder ? `?folder=${encodeURIComponent(folder)}` : '';
  return apiClient.get(`/raw${query}`);
}

/**
 * Preview lines of a raw output file from raw/.
 */
export async function getRawFilePreview(relativePath, maxLines = 200) {
  const params = new URLSearchParams({
    path: relativePath,
    max_lines: String(maxLines),
  });
  return apiClient.get(`/raw/content?${params.toString()}`);
}

/**
 * Direct browser download URL for any file in raw/.
 */
export function getRawDownloadUrl(relativePath) {
  return `${API_BASE_URL}/raw/download?path=${encodeURIComponent(relativePath)}`;
}
