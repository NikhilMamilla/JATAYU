// Holds the signed-in session and the API client.
// Token storage decision (web_design.md): in memory, mirrored to sessionStorage so a page refresh keeps
// the session for this tab only. Trade-off: script running in the page could read it (XSS), so the UI
// uses no third-party scripts, never renders HTML from data, and gets a strict CSP when served statically.
// httpOnly cookies are the Stage 3 alternative.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { ApiClient } from "../api/client";
import type { UserView } from "../api/types";

export interface Session {
  token: string;
  user: UserView;
  expiresAt: number; // epoch ms
}

interface AuthValue {
  session: Session | null;
  client: ApiClient;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

export const SESSION_STORAGE_KEY = "saakshya.session";
const AuthContext = createContext<AuthValue | null>(null);

function isSession(value: unknown): value is Session {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Partial<Session>;
  return (
    typeof v.token === "string" &&
    typeof v.expiresAt === "number" &&
    typeof v.user === "object" &&
    v.user !== null &&
    typeof v.user.username === "string"
  );
}

function readStoredSession(): Session | null {
  try {
    const raw = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!isSession(parsed) || parsed.expiresAt <= Date.now()) return null;
    return parsed;
  } catch {
    return null;
  }
}

function storeSession(session: Session | null): void {
  try {
    if (session) window.sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
    else window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
  } catch {
    // storage unavailable (private mode): the session simply lives in memory only
  }
}

export function AuthProvider({ children, fetchImpl }: { children: ReactNode; fetchImpl?: typeof fetch }) {
  const [session, setSession] = useState<Session | null>(readStoredSession);
  const sessionRef = useRef(session);
  useEffect(() => {
    sessionRef.current = session;
  }, [session]);

  const clear = useCallback(() => {
    sessionRef.current = null;
    storeSession(null);
    setSession(null);
  }, []);

  const client = useMemo(
    () =>
      new ApiClient({
        getToken: () => sessionRef.current?.token ?? null,
        onUnauthorized: clear,
        ...(fetchImpl ? { fetchImpl } : {}),
      }),
    [clear, fetchImpl],
  );

  const login = useCallback(
    async (username: string, password: string) => {
      const response = await client.login(username, password);
      const next: Session = {
        token: response.access_token,
        user: response.user,
        expiresAt: Date.now() + response.expires_in * 1000,
      };
      sessionRef.current = next;
      storeSession(next);
      setSession(next);
    },
    [client],
  );

  const logout = useCallback(async () => {
    try {
      await client.logout();
    } catch {
      // even if the server is unreachable, the local session is cleared
    } finally {
      clear();
    }
  }, [client, clear]);

  const value = useMemo(() => ({ session, client, login, logout }), [session, client, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}
