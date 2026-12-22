import { useEffect, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { useAuth, type Role } from "./AuthProvider";

const VALID_ROLES: readonly Role[] = ["owner", "admin", "manager", "staff", "viewer"];

export function RequireAuth({ children }: { children: ReactNode }) {
  const { token, signIn } = useAuth();
  const location = useLocation();
  const [checking, setChecking] = useState(!token);

  useEffect(() => {
    if (token) {
      setChecking(false);
      return;
    }
    let active = true;
    fetch("/api/v1/auth/refresh", { method: "POST", credentials: "include" })
      .then(async (res) => {
        if (!res.ok) return;
        const body = (await res.json().catch(() => null)) as {
          access_token?: string;
          role?: string;
        } | null;
        if (
          active &&
          body?.access_token &&
          body.role &&
          (VALID_ROLES as readonly string[]).includes(body.role)
        ) {
          signIn(body.access_token, body.role as Role);
        }
      })
      .catch(() => undefined)
      .finally(() => {
        if (active) setChecking(false);
      });
    return () => {
      active = false;
    };
  }, [token, signIn]);

  if (token) return <>{children}</>;
  if (checking) {
    return (
      <div className="grid min-h-screen place-items-center bg-canvas text-sm text-slate-600">
        Checking session…
      </div>
    );
  }
  return <Navigate to="/login" state={{ from: location }} replace />;
}
