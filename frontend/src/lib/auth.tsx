import { createContext, useContext, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "./api";
import type { AuthOptions, User } from "./types";

interface AuthState {
  user: User | null;
  loading: boolean;
  setUser: (u: User | null) => void;
  logout: () => Promise<void>;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const me = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      try {
        return await api.auth.me();
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    staleTime: 5 * 60_000,
    retry: false,
  });

  const setUser = (u: User | null) => qc.setQueryData(["me"], u);
  const logout = async () => {
    try {
      await api.auth.logout();
    } finally {
      qc.clear();
      qc.setQueryData(["me"], null);
    }
  };

  return (
    <Ctx.Provider value={{ user: me.data ?? null, loading: me.isPending, setUser, logout }}>{children}</Ctx.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth must be used inside AuthProvider");
  return v;
}

const NO_OPTIONS: AuthOptions = { google: false, password_reset: false, demo: false };

/** Which sign-in features this server has configured; while loading (or if it fails) nothing optional shows. */
// eslint-disable-next-line react-refresh/only-export-components
export function useAuthOptions(): AuthOptions {
  const q = useQuery({ queryKey: ["auth-options"], queryFn: api.auth.options, staleTime: Infinity, retry: 1 });
  return q.data ?? NO_OPTIONS;
}

/** Where each role lands after signing in. */
// eslint-disable-next-line react-refresh/only-export-components
export const homeFor = (u: User) => (u.role === "student" ? "/app" : "/console");
