import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  getRepositories,
  getRepositoryVersions,
} from '../services/repositoryService';
import { RepositoryContext } from './useRepository';

export function RepositoryProvider({ children }) {
  const [repositories, setRepositories] = useState([]);
  const [selectedRepoId, setSelectedRepoId] = useState('');
  const [versions, setVersions] = useState([]);
  const [selectedVersionId, setSelectedVersionId] = useState('');
  const [loading, setLoading] = useState(true);
  const [backendError, setBackendError] = useState(null);

  const refreshRepositories = useCallback(async () => {
    try {
      const repos = await getRepositories();
      setBackendError(null);
      setRepositories(repos);
      if (repos.length > 0) {
        setSelectedRepoId((prev) =>
          repos.some((r) => r.id === prev) ? prev : repos[0].id
        );
      } else {
        setSelectedRepoId('');
        setVersions([]);
        setSelectedVersionId('');
      }
    } catch (err) {
      setBackendError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  const refreshVersions = useCallback(async (repoId) => {
    if (!repoId) return;
    try {
      const list = await getRepositoryVersions(repoId);
      setVersions(list);
      setSelectedVersionId((prev) =>
        list.some((v) => v.id === prev) ? prev : list[0]?.id || ''
      );
    } catch {
      setVersions([]);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    getRepositories()
      .then((repos) => {
        if (cancelled) return;
        setBackendError(null);
        setRepositories(repos);
        if (repos.length > 0) {
          setSelectedRepoId((prev) =>
            repos.some((r) => r.id === prev) ? prev : repos[0].id
          );
        }
      })
      .catch((err) => {
        if (!cancelled) setBackendError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!selectedRepoId) return;
    let cancelled = false;
    getRepositoryVersions(selectedRepoId)
      .then((list) => {
        if (cancelled) return;
        setVersions(list);
        setSelectedVersionId((prev) =>
          list.some((v) => v.id === prev) ? prev : list[0]?.id || ''
        );
      })
      .catch(() => {
        if (!cancelled) setVersions([]);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedRepoId]);

  const selectedRepo = useMemo(
    () => repositories.find((r) => r.id === selectedRepoId) || null,
    [repositories, selectedRepoId]
  );

  const value = useMemo(
    () => ({
      repositories,
      selectedRepoId,
      selectedRepo,
      setSelectedRepoId,
      versions,
      selectedVersionId,
      setSelectedVersionId,
      loading,
      backendError,
      refreshRepositories,
      refreshVersions,
    }),
    [
      repositories,
      selectedRepoId,
      selectedRepo,
      versions,
      selectedVersionId,
      loading,
      backendError,
      refreshRepositories,
      refreshVersions,
    ]
  );

  return (
    <RepositoryContext.Provider value={value}>
      {children}
    </RepositoryContext.Provider>
  );
}
