import { apiClient } from './apiClient';

function mapRepo(raw) {
  return {
    id: raw.id,
    name: raw.name,
    owner: raw.owner,
    provider: raw.provider,
    remoteUrl: raw.remote_url,
    defaultBranch: raw.default_branch,
    primaryLanguage: raw.primary_language || 'Multi-language',
    config: {
      branchPatterns: raw.config_json?.branch_patterns || [raw.default_branch || 'main'],
      includePaths: raw.config_json?.include_paths || ['**/*'],
      excludePaths: raw.config_json?.exclude_paths || [],
    },
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  };
}

export async function getBackendHealth() {
  return apiClient.get('/health');
}

export async function validateRepositorySource(remoteUrl) {
  return apiClient.post('/repositories/validate', { remote_url: remoteUrl });
}

export async function getRepositories() {
  const list = await apiClient.get('/repositories');
  return list.map(mapRepo);
}

export async function getRepositoryById(repoId) {
  const raw = await apiClient.get(`/repositories/${repoId}`);
  return mapRepo(raw);
}

export async function createRepository(payload) {
  const raw = await apiClient.post('/repositories', {
    remote_url: payload.remoteUrl,
    include_paths: payload.includePaths,
    exclude_paths: payload.excludePaths,
    branch_patterns: payload.branchPatterns,
  });
  return mapRepo(raw);
}

export async function updateRepositoryConfig(repoId, configUpdates) {
  const raw = await apiClient.put(`/repositories/${repoId}/config`, {
    default_branch: configUpdates.defaultBranch,
    include_paths: configUpdates.includePaths,
    exclude_paths: configUpdates.excludePaths,
    branch_patterns: configUpdates.branchPatterns,
  });
  return mapRepo(raw);
}

export async function getRepositoryTags(repoId) {
  return apiClient.get(`/repositories/${repoId}/tags`);
}

export async function selectRepositoryVersion(repoId, payload) {
  return apiClient.post(`/repositories/${repoId}/versions/select`, {
    ref_name: payload.refName,
    ref_type: payload.refType || 'tag',
    commit_sha: payload.commitSha || null,
  });
}

export async function getRepositoryAnalyses(repoId) {
  return apiClient.get(`/repositories/${repoId}/analyses`);
}

export async function getRepositoryVersions(repoId) {
  const [selected, tags, analyses] = await Promise.all([
    apiClient.get(`/repositories/${repoId}/versions`).catch(() => []),
    apiClient.get(`/repositories/${repoId}/tags`).catch(() => []),
    apiClient.get(`/repositories/${repoId}/analyses`).catch(() => []),
  ]);

  const analyzedRefs = new Set(
    analyses.filter((a) => a.status === 'completed').map((a) => a.version_ref)
  );
  const byRef = new Map();

  for (const run of analyses) {
    if (!byRef.has(run.version_ref)) {
      byRef.set(run.version_ref, {
        id: run.version_ref,
        label: `${run.version_ref}${analyzedRefs.has(run.version_ref) ? ' (Analyzed)' : ''}`,
        commit: run.commit_sha ? run.commit_sha.slice(0, 7) : '—',
        analyzed: analyzedRefs.has(run.version_ref),
      });
    }
  }

  for (const v of selected) {
    if (!byRef.has(v.ref_name)) {
      byRef.set(v.ref_name, {
        id: v.ref_name,
        label: `${v.ref_name}${analyzedRefs.has(v.ref_name) ? ' (Analyzed)' : ' (Selected)'}`,
        commit: v.commit_sha ? v.commit_sha.slice(0, 7) : '—',
        analyzed: analyzedRefs.has(v.ref_name),
      });
    }
  }

  for (const t of tags) {
    if (!byRef.has(t.name)) {
      byRef.set(t.name, {
        id: t.name,
        label: `${t.name} (Tag)`,
        commit: t.commit_sha ? t.commit_sha.slice(0, 7) : '—',
        analyzed: false,
      });
    }
  }

  return Array.from(byRef.values());
}

export async function triggerRepositoryAnalysis(
  repoId,
  versionRef = null,
  baselines = null
) {
  const body = {};
  if (versionRef) body.version_ref = versionRef;
  if (baselines && Object.keys(baselines).length > 0) {
    body.baselines = baselines;
  }
  return apiClient.post(`/repositories/${repoId}/analyses`, body);
}
