import { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";

import { AlertIcon, CheckCircleIcon } from "@/components/icons";
import { Logo } from "@/components/Logo";

import { resendVerification, verifyEmail } from "./api";

const PRIMARY =
  "inline-flex w-full justify-center rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60";

type Banner = { tone: "success" | "error"; text: string };

/**
 * US-01 (RT-142). With ?token=... it confirms the address. Without one it is the "check your
 * inbox" page shown after signing up, or after signing in with an unconfirmed address.
 */
export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const location = useLocation();
  const email = (location.state as { email?: string } | null)?.email;
  const [busy, setBusy] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [banner, setBanner] = useState<Banner | null>(null);

  async function run(action: () => Promise<void>, onDone: () => void) {
    setBusy(true);
    setBanner(null);
    try {
      await action();
      onDone();
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof Error ? err.message : "Something went wrong. Please try again.",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-canvas px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-7 flex justify-center">
          <Logo tagline />
        </div>
        <section
          aria-labelledby="page-title"
          className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8"
        >
          <h1 id="page-title" className="text-2xl font-semibold text-slate-900">
            {confirmed ? "Email confirmed" : token ? "Confirm your email" : "Check your inbox"}
          </h1>
          {banner && (
            <p
              role={banner.tone === "error" ? "alert" : "status"}
              className={`mt-5 flex items-start gap-2 rounded-lg border p-3.5 text-sm font-medium ${
                banner.tone === "error"
                  ? "border-red-200 bg-red-50 text-status-expired"
                  : "border-green-200 bg-green-50 text-status-healthy"
              }`}
            >
              {banner.tone === "error" ? (
                <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
              ) : (
                <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0" />
              )}
              {banner.text}
            </p>
          )}
          {confirmed ? (
            <div className="mt-4 space-y-5">
              <p role="status" className="text-sm text-slate-600">
                Your account is ready. Sign in to set up your workspace.
              </p>
              <Link
                to="/login"
                state={{ from: { pathname: "/onboarding" } }}
                replace
                className={PRIMARY}
              >
                Sign in
              </Link>
            </div>
          ) : token ? (
            // A button, because mail scanners open links and would use up the token.
            <div className="mt-4 space-y-5">
              <p className="text-sm text-slate-600">One click and your account is ready.</p>
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void run(
                    () => verifyEmail(token),
                    () => setConfirmed(true),
                  )
                }
                className={PRIMARY}
              >
                {busy ? "Confirming…" : "Confirm email"}
              </button>
            </div>
          ) : (
            <div className="mt-4 space-y-5">
              <p className="text-sm text-slate-600">
                {email ? (
                  <>
                    We sent a link to{" "}
                    <strong className="break-all font-semibold text-slate-900">{email}</strong>.
                  </>
                ) : (
                  "We sent you a link."
                )}{" "}
                Open it within 48 hours to confirm your address. If it isn&apos;t there, check your
                spam folder.
              </p>
              {email && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void run(
                      () => resendVerification(email),
                      () =>
                        setBanner({
                          tone: "success",
                          text: "We sent a new link. Only the newest one works.",
                        }),
                    )
                  }
                  className={PRIMARY}
                >
                  {busy ? "Sending…" : "Send the link again"}
                </button>
              )}
            </div>
          )}
          {!confirmed && (
            <p className="mt-6 border-t border-slate-100 pt-5 text-center text-sm">
              <Link to="/login" className="font-semibold text-brand-600 hover:text-brand-700">
                Back to sign in
              </Link>
            </p>
          )}
        </section>
      </div>
    </main>
  );
}
