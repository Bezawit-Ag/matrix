import { apiClient } from './apiClient';

function mapReport(raw) {
  return {
    id: raw.id,
    repositoryId: raw.repository_id,
    title: raw.title,
    version: raw.version_ref,
    compareToVersion: raw.compare_to_version,
    format: raw.format,
    createdAt: raw.created_at,
    contentJson: raw.content_json,
    contentMarkdown: raw.content_markdown,
  };
}

export async function getReports(repositoryId = 'all') {
  const query =
    repositoryId && repositoryId !== 'all'
      ? `?repository_id=${encodeURIComponent(repositoryId)}`
      : '';
  const list = await apiClient.get(`/reports${query}`);
  return list.map(mapReport);
}

export async function generateReport(payload) {
  const raw = await apiClient.post(
    `/repositories/${payload.repositoryId}/reports`,
    {
      version_ref: payload.version || null,
      compare_to_version: payload.compareToVersion || null,
      title: payload.title || null,
      format: payload.format || 'json',
    }
  );
  return mapReport(raw);
}
