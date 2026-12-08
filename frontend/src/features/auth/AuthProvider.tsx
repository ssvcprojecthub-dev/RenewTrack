import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

import { setAccessToken } from "@/api/client";

export type Role = "owner" | "admin" | "manager" | "staff" | "viewer";
type AuthState = { token: string | null; role: Role | null };
type AuthCtx = AuthState & { signIn: (token: string, role: Role) => void; signOut: () => void };

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ token: null, role: null });
  const value = useMemo<AuthCtx>(
    () => ({
      ...state,
      signIn: (token, role) => {
        setAccessToken(token);
        setState({ token, role });
      },
      signOut: () => {
        setAccessToken(null);
        setState({ token: null, role: null });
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
