/**
 * Base API Client for SoftwareMetrics
 * Uses VITE_API_BASE_URL when configured, relative '/api/v1' in production builds
 * (same-origin FastAPI SPA serving), or 'http://localhost:8000/api/v1' in Vite dev.
 */

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.PROD ? '/api/v1' : 'http://localhost:8000/api/v1');

export const USE_MOCK_DATA = false;

export class ApiError extends Error {
  constructor(message, status, details = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.details = details;
  }
}

export function getStoredGitHubToken() {
  try {
    return localStorage.getItem('sm_github_token') || '';
  } catch {
    return '';
  }
}

export function setStoredGitHubToken(token) {
  try {
    if (token?.trim()) {
      localStorage.setItem('sm_github_token', token.trim());
    } else {
      localStorage.removeItem('sm_github_token');
    }
  } catch {
    // Ignore storage errors
  }
}

async function request(endpoint, options = {}) {
  const url = `${API_BASE_URL}${endpoint}`;
  const ghToken = getStoredGitHubToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(ghToken ? { 'X-GitHub-Token': ghToken } : {}),
    ...(options.headers || {}),
  };

  let response;
  try {
    response = await fetch(url, { ...options, headers });
  } catch {
    throw new ApiError(
      `Cannot reach FastAPI backend at ${API_BASE_URL}. Make sure uvicorn is running on port 8000.`,
      0
    );
  }

  if (!response.ok) {
    let errorData = null;
    try {
      errorData = await response.json();
    } catch {
      // Ignore non-JSON error payloads
    }
    throw new ApiError(
      errorData?.detail || `Request failed with status ${response.status}`,
      response.status,
      errorData
    );
  }

  if (response.status === 204) {
    return null;
  }

  return response.json();
}

export const apiClient = {
  get: (endpoint, options) => request(endpoint, { ...options, method: 'GET' }),
  post: (endpoint, body, options) =>
    request(endpoint, {
      ...options,
      method: 'POST',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),
  put: (endpoint, body, options) =>
    request(endpoint, {
      ...options,
      method: 'PUT',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),
  patch: (endpoint, body, options) =>
    request(endpoint, {
      ...options,
      method: 'PATCH',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),
  delete: (endpoint, options) =>
    request(endpoint, { ...options, method: 'DELETE' }),
};
