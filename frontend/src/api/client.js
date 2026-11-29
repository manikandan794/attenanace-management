import axios from 'axios';

// Single source of truth for the API base URL - never hardcode it elsewhere.
function getDefaultApiBaseUrl() {
  if (typeof window === 'undefined') return 'http://127.0.0.1:8001';
  // If explicitly configured via environment variable, respect it
  if (import.meta.env.VITE_API_BASE_URL !== undefined && import.meta.env.VITE_API_BASE_URL !== '') {
    return import.meta.env.VITE_API_BASE_URL;
  }
  // Otherwise, use same-origin relative path ('') which leverages the Vite proxy in
  // development and Nginx proxy in production. This avoids CORS and multi-port cert issues.
  return '';
}

const API_BASE_URL = getDefaultApiBaseUrl();

export const client = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  withCredentials: true,
});

const SESSION_KEY = 'hostel_session';

// Session change listeners so React AuthContext stays synchronized
const sessionListeners = new Set();

export function onSessionChange(listener) {
  sessionListeners.add(listener);
  return () => sessionListeners.delete(listener);
}

function notifySessionChange(session) {
  sessionListeners.forEach((fn) => {
    try {
      fn(session);
    } catch {}
  });
}

export function parseJwtPayload(token) {
  if (!token || typeof token !== 'string') return null;
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const json = decodeURIComponent(
      atob(base64)
        .split('')
        .map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
        .join('')
    );
    return JSON.parse(json);
  } catch {
    return null;
  }
}

export function isTokenExpired(token, bufferSeconds = 30) {
  const payload = parseJwtPayload(token);
  if (!payload || !payload.exp) return true;
  return payload.exp * 1000 <= Date.now() + bufferSeconds * 1000;
}

export function getSession() {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function setSession(session) {
  try {
    if (session) {
      localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    } else {
      localStorage.removeItem(SESSION_KEY);
    }
  } catch {}
  notifySessionChange(session);
}

export function clearSession() {
  try {
    localStorage.removeItem(SESSION_KEY);
  } catch {}
  notifySessionChange(null);
}

// Request interceptor: attach bearer token
client.interceptors.request.use((config) => {
  const session = getSession();
  if (session?.token) {
    config.headers.Authorization = `Bearer ${session.token}`;
  }
  return config;
});

// Refresh locking and queuing variables to avoid race conditions
let isRefreshing = false;
let failedQueue = [];

const processQueue = (error, token = null) => {
  failedQueue.forEach((prom) => {
    if (error) {
      prom.reject(error);
    } else {
      prom.resolve(token);
    }
  });
  failedQueue = [];
};

export async function refreshAccessToken() {
  const currentSession = getSession();
  const body = currentSession?.refreshToken ? { refresh_token: currentSession.refreshToken } : {};

  // Direct call to /api/v1/auth/refresh without interceptor loop
  const response = await axios.post(`${API_BASE_URL}/api/v1/auth/refresh`, body, {
    headers: { 'Content-Type': 'application/json' },
    withCredentials: true,
  });

  const data = response.data;
  if (!data?.access_token) {
    throw new Error('No access token received from refresh endpoint');
  }

  const updatedSession = {
    ...currentSession,
    token: data.access_token,
    refreshToken: data.refresh_token || currentSession?.refreshToken,
    hostelCode: data.hostel_code || currentSession?.hostelCode,
    hostelName: data.hostel_name || currentSession?.hostelName,
    mustChangePassword: data.must_change_password ?? currentSession?.mustChangePassword ?? false,
  };

  setSession(updatedSession);
  return updatedSession;
}

// Response interceptor: silent refresh on 401
client.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    const status = error.response?.status;

    // Handle 401 Unauthorized
    if (status === 401 && originalRequest && !originalRequest._retry) {
      const url = originalRequest.url || '';
      const isAuthEndpoint =
        url.includes('/api/v1/auth/login') ||
        url.includes('/api/v1/auth/refresh') ||
        url.includes('/api/v1/auth/logout');

      if (isAuthEndpoint) {
        if (url.includes('/api/v1/auth/refresh')) {
          // Refresh session has genuinely expired or failed
          const session = getSession();
          clearSession();
          const path = typeof window !== 'undefined' ? window.location.pathname : '';
          const isAuthPage = path.startsWith('/auth') || path.includes('/login');
          if (!isAuthPage && typeof window !== 'undefined') {
            const hostel = session?.hostelCode?.toLowerCase() || (path.includes('girls') ? 'girls' : 'boys');
            try {
              sessionStorage.setItem('hostel_session_ended', 'true');
            } catch {}
            window.location.href = `/auth/${hostel}`;
          }
        }
        return Promise.reject(normalizeError(error));
      }

      const session = getSession();
      // If no session exists at all, do not attempt refresh
      if (!session?.token) {
        return Promise.reject(normalizeError(error));
      }

      // If refresh is already in flight, queue this request
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        })
          .then((newToken) => {
            originalRequest.headers.Authorization = `Bearer ${newToken}`;
            originalRequest._retry = true;
            return client(originalRequest);
          })
          .catch((err) => Promise.reject(err));
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        const updatedSession = await refreshAccessToken();
        const newToken = updatedSession.token;
        processQueue(null, newToken);
        originalRequest.headers.Authorization = `Bearer ${newToken}`;
        return client(originalRequest);
      } catch (refreshErr) {
        processQueue(refreshErr, null);
        clearSession();
        const path = typeof window !== 'undefined' ? window.location.pathname : '';
        const isAuthPage = path.startsWith('/auth') || path.includes('/login');
        if (!isAuthPage && typeof window !== 'undefined') {
          const hostel = session?.hostelCode?.toLowerCase() || (path.includes('girls') ? 'girls' : 'boys');
          try {
            sessionStorage.setItem('hostel_session_ended', 'true');
          } catch {}
          window.location.href = `/auth/${hostel}`;
        }
        return Promise.reject(normalizeError(error));
      } finally {
        isRefreshing = false;
      }
    }

    return Promise.reject(normalizeError(error));
  }
);

export function normalizeError(error) {
  const backendError = error.response?.data?.error;
  if (backendError) {
    const message =
      typeof backendError.message === 'string'
        ? backendError.message
        : JSON.stringify(backendError.message);
    return { code: backendError.code || 'ERROR', message, status: error.response?.status };
  }
  if (error.request && !error.response) {
    return { code: 'NETWORK_ERROR', message: 'Could not reach the server. Check your connection and try again.' };
  }
  return { code: 'UNKNOWN_ERROR', message: error.message || 'Something went wrong.' };
}
