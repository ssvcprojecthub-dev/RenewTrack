import { useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { ApiRequestError } from "@/api/errors";
import { AlertIcon } from "@/components/icons";
import { Logo } from "@/components/Logo";
import { QueryError } from "@/components/QueryError";

import { acceptInvite, previewInvite } from "./api";
import { useAuth } from "./AuthProvider";
import { passwordMeetsPolicy } from "./passwordPolicy";

const INPUT =
  "mt-1.5 block w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:border-brand-600";

// US-03: where the invitation email leads (/accept-invite?token=...).
export function AcceptInvitePage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = useId();

  const invite = useQuery({
    queryKey: ["invite-preview", token],
    queryFn: () => previewInvite(token),
    enabled: token !== "",
    retry: false,
    refetchOnWindowFocus: false,
  });
  const unusable =
    token === ""
      ? "This invitation link is incomplete. Open it again from your email."
      : invite.error instanceof ApiRequestError && invite.error.status === 410
        ? invite.error.message
        : null;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!name.trim()) return setError("Enter your name.");
    if (!passwordMeetsPolicy(password)) {
      return setError("Use at least 10 characters with 3 of: lowercase, uppercase, digit, symbol.");
    }
    setError(null);
    setSubmitting(true);
    try {
      const result = await acceptInvite({ token, name: name.trim(), password });
      signIn(result.accessToken, result.role);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not accept the invitation.");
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
          <h1 id="page-title" className="text-2xl font-semibold text-slate-900">
            {invite.data ? `Join ${invite.data.organization_name}` : "Your invitation"}
          </h1>
          {unusable ? (
            <>
              <p
                role="alert"
                className="mt-5 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3.5 text-sm font-medium text-status-expired"
              >
                <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
                {unusable}
              </p>
              <Link
                to="/login"
                className="mt-5 inline-block text-sm font-semibold text-brand-600 hover:text-brand-700"
              >
                Go to sign in
              </Link>
            </>
          ) : invite.isError ? (
            <div className="mt-5">
              <QueryError error={invite.error} onRetry={() => void invite.refetch()} />
            </div>
          ) : invite.isPending ? (
            <p className="mt-5 text-slate-600">Checking your invitation…</p>
          ) : (
            <form noValidate onSubmit={onSubmit} className="mt-2 space-y-4">
              <p className="text-sm text-slate-600">
                You&apos;re joining as {invite.data.role}. Set a password to finish.
              </p>
              {error && (
                <p
                  role="alert"
                  className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-medium text-status-expired"
                >
                  <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
                  {error}
                </p>
              )}
              <div>
                <label htmlFor={`${id}-email`} className="block text-sm font-medium text-slate-700">
                  Email
                </label>
                <input
                  id={`${id}-email`}
                  type="email"
                  autoComplete="username"
                  readOnly
                  value={invite.data.email}
                  className={`${INPUT} bg-slate-50 text-slate-600`}
                />
              </div>
              <div>
                <label htmlFor={`${id}-name`} className="block text-sm font-medium text-slate-700">
                  Your name
                </label>
                <input
                  id={`${id}-name`}
                  autoComplete="name"
                  maxLength={200}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className={INPUT}
                />
              </div>
              <div>
                <div className="flex items-center justify-between">
                  <label
                    htmlFor={`${id}-password`}
                    className="block text-sm font-medium text-slate-700"
                  >
                    Password
                  </label>
                  <button
                    type="button"
                    aria-pressed={showPassword}
                    onClick={() => setShowPassword((v) => !v)}
                    className="text-xs font-semibold text-brand-600 hover:text-brand-700"
                  >
                    {showPassword ? "Hide password" : "Show password"}
                  </button>
                </div>
                <input
                  id={`${id}-password`}
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  maxLength={128}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  aria-describedby={`${id}-hint`}
                  className={INPUT}
                />
                <p id={`${id}-hint`} className="mt-1 text-xs text-slate-500">
                  At least 10 characters with 3 of: lowercase, uppercase, digit, symbol.
                </p>
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
              >
                {submitting ? "Joining…" : "Join"}
              </button>
            </form>
          )}
        </section>
      </div>
    </main>
  );
}
