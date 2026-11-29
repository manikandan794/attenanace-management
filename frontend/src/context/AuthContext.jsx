import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import * as authApi from '../api/auth';
import {
  clearSession,
  getSession,
  isTokenExpired,
  onSessionChange,
  parseJwtPayload,
  refreshAccessToken,
  setSession,
} from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [session, setSessionState] = useState(() => getSession());

  // Subscribe to automatic background session refreshes from client.js
  useEffect(() => {
    const unsubscribe = onSessionChange((newSession) => {
      setSessionState(newSession);
    });
    return unsubscribe;
  }, []);

  // Safe startup recovery: inspect stored authentication state days later
  useEffect(() => {
    const current = getSession();
    if (!current) return;

    // Detect corrupted or malformed token
    if (!current.token || typeof current.token !== 'string') {
      clearSession();
      setSessionState(null);
      return;
    }

    const payload = parseJwtPayload(current.token);
    if (!payload) {
      clearSession();
      setSessionState(null);
      return;
    }

    // If access token is expired, silently recover using refresh token
    if (isTokenExpired(current.token)) {
      refreshAccessToken()
        .then((refreshed) => {
          setSessionState(refreshed);
        })
        .catch(() => {
          // If refresh token also expired/revoked, clear only stale session
          clearSession();
          setSessionState(null);
        });
    }
  }, []);

  const adminLoginFlow = useCallback(async (hostelCode, username, password) => {
    const data = await authApi.adminLogin(hostelCode, username, password);
    const partialSession = {
      role: 'admin',
      hostelCode: data.hostel_code,
      hostelName: data.hostel_name,
      token: data.access_token,
      refreshToken: data.refresh_token,
    };
    setSession(partialSession);
    setSessionState(partialSession);
    try {
      const me = await authApi.adminMe();
      const fullSession = { ...partialSession, profile: me };
      setSession(fullSession);
      setSessionState(fullSession);
      return fullSession;
    } catch {
      return partialSession;
    }
  }, []);

  const studentLoginFlow = useCallback(async (hostelCode, registerNumber, password) => {
    const data = await authApi.studentLogin(hostelCode, registerNumber, password);
    const partialSession = {
      role: 'student',
      hostelCode: data.hostel_code,
      hostelName: data.hostel_name,
      token: data.access_token,
      refreshToken: data.refresh_token,
      mustChangePassword: data.must_change_password,
    };
    setSession(partialSession);
    setSessionState(partialSession);
    try {
      const me = await authApi.studentMe();
      const fullSession = { ...partialSession, profile: me, mustChangePassword: me.must_change_password };
      setSession(fullSession);
      setSessionState(fullSession);
      return fullSession;
    } catch {
      return partialSession;
    }
  }, []);

  // Called after a successful forced password change so the session no
  // longer routes the student back to the "must change password" gate.
  const clearMustChangePassword = useCallback(() => {
    setSessionState((prev) => {
      if (!prev) return prev;
      const updated = { ...prev, mustChangePassword: false };
      setSession(updated);
      return updated;
    });
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logoutApi();
    } catch {}
    clearSession();
    setSessionState(null);
  }, []);

  const value = useMemo(() => ({
    session,
    isAuthenticated: !!session?.token,
    adminLogin: adminLoginFlow,
    studentLogin: studentLoginFlow,
    clearMustChangePassword,
    logout,
  }), [session, adminLoginFlow, studentLoginFlow, clearMustChangePassword, logout]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
