import { createContext, useContext } from 'react';

export const RepositoryContext = createContext(null);

export function useRepository() {
  const ctx = useContext(RepositoryContext);
  if (!ctx) {
    throw new Error('useRepository must be used inside a RepositoryProvider');
  }
  return ctx;
}
