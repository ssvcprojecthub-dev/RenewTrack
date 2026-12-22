import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

import { setAccessToken } from "@/api/client";

import { devDataset } from "./devSession";

export type Role = "owner" | "admin" | "manager" | "staff" | "viewer";
export type AuthState = { token: string | null; role: Role | null };
type AuthCtx = AuthState & { signIn: (token: string, role: Role) => void; signOut: () => void };

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({
  children,
  initialState = { token: null, role: null },
}: {
  children: ReactNode;
  /** For tests only: start already signed in. */
  initialState?: AuthState;
}) {
  const [state, setState] = useState<AuthState>(() => {
    setAccessToken(initialState.token);
    return initialState;
  });
  const value = useMemo<AuthCtx>(
    () => ({
      ...state,
      signIn: (token, role) => {
        setAccessToken(token);
        setState({ token, role });
      },
      signOut: () => {
        const currentToken = state.token;
        setAccessToken(null);
        setState({ token: null, role: null });
        if (currentToken && !devDataset(currentToken)) {
          void fetch("/api/v1/auth/logout", { method: "POST", credentials: "include" }).catch(
            () => undefined,
          );
        }
      },
    }),
    [state],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
