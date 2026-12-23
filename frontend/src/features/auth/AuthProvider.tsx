import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { setAccessToken } from "@/api/client";
import { ApiRequestError } from "@/api/errors";
import { endSession, type Role } from "@/api/session";

import { devDataset } from "./devSession";

export type { Role };
export type AuthState = {
  /** From when this session started; requests use the current one in `@/api/client`. */
  token: string | null;
  role: Role | null;
  /** The user chose to sign out, so the next sign-in starts at the dashboard. */
  signedOut?: boolean;
  /** The server no longer accepts the session: it expired, or the user was deactivated. */
  sessionEnded?: boolean;
};
type AuthCtx = AuthState & {
  signIn: (token: string, role: Role) => void;
  signOut: () => void;
  /** An admin changed this user's role while they were signed in. */
  updateRole: (role: Role) => void;
};

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({
  children,
  initialState = { token: null, role: null },
}: {
  children: ReactNode;
  /** For tests only: start already signed in. */
  initialState?: AuthState;
}) {
  const queryClient = useQueryClient();
  const [state, setState] = useState<AuthState>(() => {
    setAccessToken(initialState.token);
    return initialState;
  });
  const { token } = state;
  useEffect(() => {
    if (!token || devDataset(token)) return;
    const endIfRefused = (error: unknown) => {
      if (!(error instanceof ApiRequestError) || error.status !== 401) return;
      queryClient.clear();
      setAccessToken(null);
      setState({ token: null, role: null, sessionEnded: true });
    };
    const stopQueries = queryClient.getQueryCache().subscribe((event) => {
      if (event.type === "updated" && event.action.type === "error") {
        endIfRefused(event.action.error);
      }
    });
    const stopMutations = queryClient.getMutationCache().subscribe((event) => {
      if (event.type === "updated" && event.action.type === "error") {
        endIfRefused(event.action.error);
      }
    });
    return () => {
      stopQueries();
      stopMutations();
    };
  }, [token, queryClient]);

  const value = useMemo<AuthCtx>(
    () => ({
      ...state,
      signIn: (token, role) => {
        queryClient.clear(); // never show one user's data to the next
        setAccessToken(token);
        setState({ token, role });
      },
      signOut: () => {
        if (!devDataset(state.token)) void endSession();
        queryClient.clear();
        setAccessToken(null);
        setState({ token: null, role: null, signedOut: true });
      },
      updateRole: (role) => setState((s) => ({ ...s, role })),
    }),
    [state, queryClient],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
