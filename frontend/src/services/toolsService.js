import { apiClient, ApiError } from './apiClient';

export async function getWrappedToolsCatalog() {
  return apiClient.get('/tools');
}

export async function getAggregatedToolMetrics(repoId, versionId = null) {
  const query = versionId ? `?version=${encodeURIComponent(versionId)}` : '';
  try {
    const data = await apiClient.get(`/repositories/${repoId}/tools/aggregated${query}`);
    return { available: true, ...data };
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      return { available: false, message: err.message };
    }
    throw err;
  }
}

export async function syncSonarQubeMetrics(repoId, payload) {
  return apiClient.post(`/repositories/${repoId}/tools/sonarqube`, {
    base_url: payload.baseUrl,
    project_key: payload.projectKey,
    token: payload.token || null,
    version_ref: payload.versionRef || null,
  });
}

export async function importExternalToolReport(repoId, payload) {
  return apiClient.post(`/repositories/${repoId}/tools/import`, {
    tool_name: payload.toolName,
    raw_content: payload.rawContent,
    version_ref: payload.versionRef || null,
  });
}
