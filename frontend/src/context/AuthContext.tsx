import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, tokenStore } from "../api/client";

interface AuthState {
  email: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [email, setEmail] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // On page load, if we have a saved token, check it is still valid.
  useEffect(() => {
    if (!tokenStore.get()) {
      setLoading(false);
      return;
    }
    api
      .me()
      .then((u) => setEmail(u.email))
      .catch(() => tokenStore.clear())
      .finally(() => setLoading(false));
  }, []);

  const finish = useCallback(async (token: string) => {
    tokenStore.set(token);
    const me = await api.me();
    setEmail(me.email);
  }, []);

  const login = useCallback(async (e: string, p: string) => finish((await api.login(e, p)).access_token), [finish]);
  const register = useCallback(async (e: string, p: string) => finish((await api.register(e, p)).access_token), [finish]);
  const logout = useCallback(() => {
    tokenStore.clear();
    setEmail(null);
  }, []);

  return <AuthContext.Provider value={{ email, loading, login, register, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
