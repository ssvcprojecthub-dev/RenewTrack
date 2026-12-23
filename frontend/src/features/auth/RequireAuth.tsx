import { useEffect, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { refreshSession } from "@/api/session";
import { QueryError } from "@/components/QueryError";

import { useAuth } from "./AuthProvider";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { token, signedOut, sessionEnded } = useAuth();
  const location = useLocation();
  if (token) return <>{children}</>;
  if (signedOut) return <Navigate to="/login" replace />;
  const toLogin = <Navigate to="/login" state={{ from: location, sessionEnded }} replace />;
  return sessionEnded ? toLogin : <RestoreSession otherwise={toLogin} />;
}

/** After a reload or in a new tab: carry on with the browser's session, if there is one. */
function RestoreSession({ otherwise }: { otherwise: ReactNode }) {
  const { signIn } = useAuth();
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<"checking" | "none" | { error: unknown }>("checking");

  useEffect(() => {
    let active = true;
    refreshSession().then(
      (session) => {
        if (!active) return;
        if (session) signIn(session.accessToken, session.role);
        else setResult("none");
      },
      (error: unknown) => active && setResult({ error }),
    );
    return () => {
      active = false;
    };
    // `signIn` changes with every sign-in; only a retry should ask again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt]);

  if (result === "none") return <>{otherwise}</>;
  return (
    <main className="grid min-h-screen place-items-center bg-canvas p-4">
      {result === "checking" ? (
        <p role="status" className="text-sm text-slate-600">
          Loading…
        </p>
      ) : (
        <QueryError
          error={result.error}
          onRetry={() => {
            setResult("checking");
            setAttempt((n) => n + 1);
          }}
        />
      )}
    </main>
  );
}
