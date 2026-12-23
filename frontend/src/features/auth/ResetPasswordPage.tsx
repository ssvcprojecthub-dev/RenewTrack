import clsx from "clsx";
import { useId, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { ApiRequestError } from "@/api/errors";
import { AlertIcon, CheckCircleIcon, EyeIcon, EyeOffIcon, LockIcon } from "@/components/icons";
import { Logo } from "@/components/Logo";

import { authErrorMessage, confirmPasswordReset } from "./api";
import { passwordMeetsPolicy } from "./passwordPolicy";
import { PasswordStrengthChecklist } from "./PasswordStrengthChecklist";

type ResetError = {
  message: string;
  requestId?: string;
  canRequestNewLink?: boolean;
};

// US-02 (RT-151): Password reset confirmation page (/reset-password?token=...).
export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<ResetError | null>(null);
  const [fieldInvalid, setFieldInvalid] = useState(false);

  const passwordRef = useRef<HTMLInputElement>(null);
  const passwordId = useId();
  const passwordHintId = useId();
  const errorId = useId();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setFieldInvalid(false);

    if (!token) {
      setError({
        message: "Missing reset token. Please request a new reset link.",
        canRequestNewLink: true,
      });
      return;
    }
    if (password.length < 10) {
      setFieldInvalid(true);
      setError({ message: "Password must be at least 10 characters." });
      passwordRef.current?.focus();
      return;
    }
    if (!passwordMeetsPolicy(password)) {
      setFieldInvalid(true);
      setError({
        message:
          "Use 10 to 128 characters with at least 3 of: lowercase, uppercase, digit, symbol.",
      });
      passwordRef.current?.focus();
      return;
    }

    setSubmitting(true);
    try {
      await confirmPasswordReset({ token, new_password: password });
      setDone(true);
    } catch (err) {
      const friendly = authErrorMessage(err);
      if (err instanceof ApiRequestError && err.code === "VALIDATION_ERROR") {
        setFieldInvalid(true);
      }
      setError({
        message: friendly.message || "Could not reset password.",
        requestId: friendly.requestId,
        canRequestNewLink:
          friendly.code === "AUTH_TOKEN_EXPIRED" ||
          (err instanceof ApiRequestError && err.status === 400),
      });
    } finally {
      setSubmitting(false);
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
          <header>
            <h1 id="page-title" className="text-2xl font-semibold text-slate-900">
              Choose a new password
            </h1>
            {!done && (
              <p className="mt-1.5 text-sm text-slate-600">
                Saving a new password unlocks your account and signs out all existing sessions.
              </p>
            )}
          </header>

          {done ? (
            <div className="mt-5 space-y-4">
              <p
                role="status"
                className="flex items-start gap-2 rounded-lg border border-green-200 bg-green-50 p-3.5 text-sm font-medium text-status-healthy"
              >
                <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0" />
                Your password has been updated. All previous sessions were signed out.
              </p>
              <Link
                to="/login"
                state={{ passwordReset: true }}
                className="inline-flex w-full justify-center rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700"
              >
                Back to sign in
              </Link>
            </div>
          ) : (
            <form noValidate onSubmit={onSubmit} className="mt-5 space-y-4">
              {error && (
                <div
                  id={errorId}
                  role="alert"
                  className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-status-expired"
                >
                  <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
                  <div className="min-w-0">
                    <p className="font-medium leading-snug">{error.message}</p>
                    {error.requestId && (
                      <p className="mt-1 text-xs opacity-90">
                        Request ID: <code>{error.requestId}</code>
                      </p>
                    )}
                    {error.canRequestNewLink && (
                      <p className="mt-2">
                        <Link
                          to="/login?view=forgot"
                          className="text-xs font-semibold underline hover:no-underline"
                        >
                          Request a new reset link
                        </Link>
                      </p>
                    )}
                  </div>
                </div>
              )}
              <div>
                <label htmlFor={passwordId} className="block text-sm font-medium text-slate-700">
                  New password
                </label>
                <div className="relative mt-1.5">
                  <LockIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    ref={passwordRef}
                    id={passwordId}
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value);
                      if (fieldInvalid) setFieldInvalid(false);
                    }}
                    placeholder="At least 10 characters"
                    aria-invalid={fieldInvalid}
                    aria-describedby={
                      error && fieldInvalid ? `${passwordHintId} ${errorId}` : passwordHintId
                    }
                    className={clsx(
                      "block w-full rounded-lg border bg-white py-2.5 pl-10 pr-11 text-sm text-slate-900 placeholder:text-slate-500 transition",
                      fieldInvalid
                        ? "border-status-expired focus:border-status-expired"
                        : "border-slate-300 focus:border-brand-600",
                    )}
                  />
                  <button
                    type="button"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    aria-pressed={showPassword}
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                  >
                    {showPassword ? (
                      <EyeOffIcon className="h-4 w-4" />
                    ) : (
                      <EyeIcon className="h-4 w-4" />
                    )}
                  </button>
                </div>
                <PasswordStrengthChecklist password={password} id={passwordHintId} />
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
              >
                {submitting ? "Updating…" : "Update password"}
              </button>
              <p className="text-center text-sm text-slate-600">
                <Link to="/login" className="font-semibold text-brand-600 hover:text-brand-700">
                  Back to sign in
                </Link>
              </p>
            </form>
          )}
        </section>
      </div>
    </main>
  );
}
