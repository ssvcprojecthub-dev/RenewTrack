import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

import { setAccessToken } from "@/api/client";

export type Role = "owner" | "admin" | "manager" | "staff" | "viewer";
export type AuthState = {
  token: string | null;
  role: Role | null;
  /** The user chose to sign out, so the next sign-in starts at the dashboard. */
  signedOut?: boolean;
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
  const value = useMemo<AuthCtx>(
    () => ({
      ...state,
      signIn: (token, role) => {
        queryClient.clear(); // never show one user's data to the next
        setAccessToken(token);
        setState({ token, role });
      },
      signOut: () => {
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
