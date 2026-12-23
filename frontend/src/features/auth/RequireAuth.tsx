import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "./AuthProvider";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { token, signedOut, sessionEnded } = useAuth();
  const location = useLocation();
  // TODO(US-02): attempt silent refresh via /auth/refresh before redirecting.
  if (!token) {
    const state = signedOut ? null : { from: location, sessionEnded };
    return <Navigate to="/login" state={state} replace />;
  }
  return <>{children}</>;
}
