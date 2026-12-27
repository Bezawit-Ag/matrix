import { apiClient, ApiError } from './apiClient';

export async function compareRepositoryVersions(repoId, baseVersion, targetVersion) {
  try {
    const res = await apiClient.post(`/repositories/${repoId}/compare`, {
      base_version: baseVersion,
      target_version: targetVersion,
    });
    return { available: true, ...res };
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 422)) {
      return {
        available: false,
        message: err.message,
      };
    }
    throw err;
  }
}
