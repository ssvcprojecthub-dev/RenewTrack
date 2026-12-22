import { useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { apiRequest } from "@/api/workspace";
import { AlertIcon, EyeIcon, EyeOffIcon, LockIcon } from "@/components/icons";
import { Logo } from "@/components/Logo";

import { useAuth, type Role } from "./AuthProvider";

type InvitePreview = {
  email: string;
  role: Role;
  organization_name: string;
  expires_at: string;
};

// US-03: Public invitation acceptance page (/invites/:token).
export function AcceptInvitePage() {
  const { token = "" } = useParams();
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const nameId = useId();
  const passwordId = useId();

  const invite = useQuery({
    queryKey: ["invite-preview", token],
    queryFn: () => apiRequest<InvitePreview>(`/api/v1/invites/${token}`),
    retry: false,
  });

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!name.trim()) return setError("Enter your name.");
    if (password.length < 10) return setError("Password must be at least 10 characters.");

    setSubmitting(true);
    try {
      const res = await apiRequest<{ access_token: string; role: Role }>(
        `/api/v1/invites/${token}/accept`,
        {
          method: "POST",
          body: JSON.stringify({ name: name.trim(), password }),
        },
      );
      signIn(res.access_token, res.role);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not accept invitation.");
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
          {invite.isPending ? (
            <p className="text-center text-sm text-slate-600">Loading invitation…</p>
          ) : invite.isError ? (
            <div className="space-y-4">
              <h1 id="page-title" className="text-xl font-semibold text-slate-900">
                Invitation unavailable
              </h1>
              <p
                role="alert"
                className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-status-expired"
              >
                <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
                {invite.error instanceof Error
                  ? invite.error.message
                  : "This invitation is invalid or expired."}
              </p>
              <Link
                to="/login"
                className="inline-flex w-full justify-center rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700"
              >
                Go to sign in
              </Link>
            </div>
          ) : (
            <form onSubmit={onSubmit} className="space-y-4">
              <header>
                <h1 id="page-title" className="text-2xl font-semibold text-slate-900">
                  Join {invite.data.organization_name}
                </h1>
                <p className="mt-1.5 text-sm text-slate-600">
                  You&apos;re invited as <strong className="capitalize">{invite.data.role}</strong>{" "}
                  for <strong>{invite.data.email}</strong>.
                </p>
              </header>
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
                <label htmlFor={nameId} className="block text-sm font-medium text-slate-700">
                  Your name
                </label>
                <input
                  id={nameId}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Enter your full name"
                  className="mt-1.5 block w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label htmlFor={passwordId} className="block text-sm font-medium text-slate-700">
                  Create password
                </label>
                <div className="relative mt-1.5">
                  <LockIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    id={passwordId}
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="At least 10 characters"
                    className="block w-full rounded-lg border border-slate-300 py-2.5 pl-10 pr-11 text-sm"
                  />
                  <button
                    type="button"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    aria-pressed={showPassword}
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
                  >
                    {showPassword ? (
                      <EyeOffIcon className="h-4 w-4" />
                    ) : (
                      <EyeIcon className="h-4 w-4" />
                    )}
                  </button>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Use at least 3 of: lowercase, uppercase, digit, symbol.
                </p>
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
              >
                {submitting ? "Joining…" : "Accept invitation"}
              </button>
            </form>
          )}
        </section>
      </div>
    </main>
  );
}
