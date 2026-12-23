import clsx from "clsx";
import { useId, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";

import { ApiRequestError } from "@/api/errors";
import {
  AlertIcon,
  ArrowLeftIcon,
  BellIcon,
  CalendarIcon,
  CheckCircleIcon,
  ClockIcon,
  EyeIcon,
  EyeOffIcon,
  LockIcon,
  MailIcon,
  ShieldIcon,
} from "@/components/icons";
import { Logo } from "@/components/Logo";

import { authErrorMessage, loginUser, requestPasswordReset } from "./api";
import { useAuth } from "./AuthProvider";
import { DevSignIn } from "./DevSignIn";

type AuthView = "login" | "forgot";

type FieldErrors = {
  email?: string;
  password?: string;
};

type BannerState = {
  tone: "error" | "warning" | "success";
  message: string;
  requestId?: string;
  action?: "reset-password";
};

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const PREVIEW_ITEMS = [
  {
    title: "Fire Safety Certificate",
    meta: "Main Clinic · Overdue 3 days",
    status: "Expired",
    badge: "border-red-200 bg-red-50 text-status-expired",
    Icon: AlertIcon,
  },
  {
    title: "Pharmacy Licence",
    meta: "East Branch · Due in 5 days",
    status: "Expiring in 7 days",
    badge: "border-orange-200 bg-orange-50 text-status-exp7",
    Icon: ClockIcon,
  },
  {
    title: "Public Liability Insurance",
    meta: "All Locations · Due in 148 days",
    status: "Healthy",
    badge: "border-green-200 bg-green-50 text-status-healthy",
    Icon: CheckCircleIcon,
  },
] as const;

const HIGHLIGHTS = [
  {
    Icon: BellIcon,
    title: "Automated reminders",
    detail: "Multi-stage email alerts before deadlines slip.",
  },
  {
    Icon: CalendarIcon,
    title: "One renewal calendar",
    detail: "Licences, permits, insurance and contracts by location.",
  },
  {
    Icon: ShieldIcon,
    title: "Audit-ready vault",
    detail: "Role-based access, history logs and private documents.",
  },
] as const;

function safeRedirectPath(state: unknown): string {
  const from = (state as { from?: { pathname?: string; search?: string } } | null)?.from;
  const pathname = from?.pathname;
  if (pathname && pathname.startsWith("/") && !pathname.startsWith("//") && pathname !== "/login") {
    return `${pathname}${from.search ?? ""}`;
  }
  return "/dashboard";
}

// US-02 (RT-151): Login and forgot-password request flow.
export function LoginPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const routeState = location.state as {
    sessionEnded?: boolean;
    passwordReset?: boolean;
    email?: string;
  } | null;

  const [view, setView] = useState<AuthView>(() =>
    searchParams.get("view") === "forgot" ? "forgot" : "login",
  );
  const [email, setEmail] = useState(() => routeState?.email ?? searchParams.get("email") ?? "");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [banner, setBanner] = useState<BannerState | null>(() => {
    if (routeState?.passwordReset) {
      return {
        tone: "success",
        message: "Your password has been updated. Sign in with your new password.",
      };
    }
    if (routeState?.sessionEnded) {
      return { tone: "warning", message: "Your session has ended. Sign in again to continue." };
    }
    return null;
  });
  const [resetSent, setResetSent] = useState(false);

  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const emailId = useId();
  const emailErrorId = useId();
  const passwordId = useId();
  const passwordErrorId = useId();

  function switchView(next: AuthView) {
    setView(next);
    setFieldErrors({});
    setBanner(null);
    setResetSent(false);
    if (next === "login" && searchParams.has("view")) {
      const nextParams = new URLSearchParams(searchParams);
      nextParams.delete("view");
      setSearchParams(nextParams, { replace: true });
    }
  }

  function validateLogin(): FieldErrors {
    const errors: FieldErrors = {};
    const trimmed = email.trim();
    if (!trimmed) {
      errors.email = "Enter your work email address.";
    } else if (!EMAIL_PATTERN.test(trimmed)) {
      errors.email = "Enter a valid email address (for example, name@company.com).";
    }
    if (!password) {
      errors.password = "Enter your password.";
    }
    return errors;
  }

  function validateEmailOnly(): FieldErrors {
    const trimmed = email.trim();
    if (!trimmed) return { email: "Enter your work email address." };
    if (!EMAIL_PATTERN.test(trimmed)) {
      return { email: "Enter a valid email address (for example, name@company.com)." };
    }
    return {};
  }

  async function handleLoginSubmit(e: FormEvent) {
    e.preventDefault();
    setBanner(null);
    const errors = validateLogin();
    setFieldErrors(errors);
    if (errors.email) {
      emailRef.current?.focus();
      return;
    }
    if (errors.password) {
      passwordRef.current?.focus();
      return;
    }

    setSubmitting(true);
    try {
      const result = await loginUser({ email, password });
      signIn(result.accessToken, result.role);
      navigate(safeRedirectPath(location.state), { replace: true });
    } catch (error) {
      if (error instanceof ApiRequestError && error.code === "AUTH_EMAIL_NOT_VERIFIED") {
        navigate("/verify-email", { state: { email: email.trim() } });
        return;
      }
      const friendly = authErrorMessage(error);
      setBanner({
        tone: friendly.unavailable ? "warning" : "error",
        message: friendly.message,
        requestId: friendly.requestId,
        action: friendly.code === "AUTH_ACCOUNT_LOCKED" ? "reset-password" : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResetSubmit(e: FormEvent) {
    e.preventDefault();
    setBanner(null);
    const errors = validateEmailOnly();
    setFieldErrors(errors);
    if (errors.email) {
      emailRef.current?.focus();
      return;
    }

    setSubmitting(true);
    try {
      await requestPasswordReset(email);
      setResetSent(true);
      setBanner({
        tone: "success",
        message: `If an account exists for ${email.trim()}, we have sent a single-use reset link. It expires in 30 minutes.`,
      });
    } catch (error) {
      const friendly = authErrorMessage(error);
      setBanner({
        tone: friendly.unavailable ? "warning" : "error",
        message: friendly.message,
        requestId: friendly.requestId,
        action: friendly.code === "AUTH_ACCOUNT_LOCKED" ? "reset-password" : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-canvas lg:grid lg:grid-cols-[minmax(0,1.08fr)_minmax(0,1fr)]">
      {/* Brand panel — desktop */}
      <aside
        aria-label="About RenewTrack"
        className="relative hidden flex-col justify-between overflow-hidden bg-brand-900 p-10 text-white lg:flex xl:p-14"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-28 -top-28 h-80 w-80 rounded-full bg-brand-600/25 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-32 -left-20 h-96 w-96 rounded-full bg-brand-700/25 blur-3xl"
        />

        <div className="relative z-10">
          <Logo variant="white" tagline />
        </div>

        <div className="relative z-10 my-10 max-w-lg">
          <p className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-medium text-brand-100">
            <ShieldIcon className="h-3.5 w-3.5" />
            Renewal &amp; Compliance Management
          </p>
          <h2 className="mt-5 text-3xl font-semibold leading-tight tracking-tight xl:text-4xl">
            Stay compliant, never miss a renewal.
          </h2>
          <p className="mt-4 text-base leading-relaxed text-slate-300">
            Track licences, permits, insurance policies, and vendor contracts in one shared
            workspace—with clear status tracking and timely email alerts across every location.
          </p>

          <ul className="mt-8 space-y-4">
            {HIGHLIGHTS.map(({ Icon, title, detail }) => (
              <li key={title} className="flex items-start gap-3.5">
                <span className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-brand-800 text-brand-100 ring-1 ring-white/10">
                  <Icon className="h-4 w-4" />
                </span>
                <div>
                  <p className="text-sm font-semibold text-white">{title}</p>
                  <p className="text-sm text-slate-300">{detail}</p>
                </div>
              </li>
            ))}
          </ul>

          {/* Decorative snapshot illustrating RenewTrack status tracking */}
          <div
            aria-hidden="true"
            className="mt-10 rounded-2xl border border-white/10 bg-brand-800/80 p-4 shadow-2xl backdrop-blur"
          >
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <p className="text-xs font-semibold uppercase tracking-wider text-brand-100">
                Upcoming renewals snapshot
              </p>
              <span className="rounded-full bg-white/10 px-2 py-0.5 text-[0.7rem] font-medium text-slate-200">
                Sample preview
              </span>
            </div>
            <ul className="mt-3 space-y-2.5">
              {PREVIEW_ITEMS.map(({ title, meta, status, badge, Icon }) => (
                <li
                  key={title}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-white px-3.5 py-2.5 text-slate-900 shadow-sm"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-slate-900">{title}</p>
                    <p className="truncate text-xs text-slate-500">{meta}</p>
                  </div>
                  <span
                    className={clsx(
                      "inline-flex shrink-0 items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium",
                      badge,
                    )}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {status}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        <p className="relative z-10 text-xs text-slate-300">
          Sessions are protected with short-lived access tokens and account lockout protection.
        </p>
      </aside>

      {/* Sign-in / Forgot-password panel */}
      <main className="flex min-h-screen flex-col items-center justify-center px-4 py-10 sm:px-6 lg:px-10">
        <div className="w-full max-w-md">
          <div className="mb-7 flex justify-center lg:hidden">
            <Logo tagline />
          </div>

          <section
            aria-labelledby="page-title"
            className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8"
          >
            {view === "login" ? (
              <div className="mb-5 grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-center text-sm font-medium">
                <span
                  aria-current="page"
                  className="rounded-lg bg-white px-3 py-2 font-semibold text-slate-900 shadow-sm"
                >
                  Sign in
                </span>
                <Link
                  to="/register"
                  className="rounded-lg px-3 py-2 text-slate-600 transition hover:text-slate-900"
                >
                  Create account
                </Link>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => switchView("login")}
                className="mb-5 inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
              >
                <ArrowLeftIcon className="h-4 w-4" />
                Back to sign in
              </button>
            )}

            <header>
              <h1 id="page-title" className="text-2xl font-semibold tracking-tight text-slate-900">
                {view === "login" ? "Welcome back" : "Reset your password"}
              </h1>
              <p className="mt-1.5 text-sm text-slate-600">
                {view === "login"
                  ? "Sign in with your work email to manage renewals and compliance items."
                  : "Enter your work email and we will send a single-use link to choose a new password."}
              </p>
            </header>

            {banner && <AlertBanner banner={banner} onResetPassword={() => switchView("forgot")} />}

            {view === "login" ? (
              <form noValidate onSubmit={handleLoginSubmit} className="mt-6 space-y-5">
                <div>
                  <label htmlFor={emailId} className="block text-sm font-medium text-slate-700">
                    Work email
                  </label>
                  <div className="relative mt-1.5">
                    <MailIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      ref={emailRef}
                      id={emailId}
                      name="email"
                      type="email"
                      inputMode="email"
                      autoComplete="email"
                      placeholder="you@company.com"
                      value={email}
                      onBlur={() => setEmail((v) => v.trim())}
                      onChange={(e) => {
                        setEmail(e.target.value);
                        if (fieldErrors.email) {
                          setFieldErrors((prev) => ({ ...prev, email: undefined }));
                        }
                      }}
                      aria-invalid={Boolean(fieldErrors.email)}
                      aria-describedby={fieldErrors.email ? emailErrorId : undefined}
                      className={clsx(
                        "block w-full rounded-lg border bg-white py-2.5 pl-10 pr-3 text-sm text-slate-900 placeholder:text-slate-500 transition",
                        fieldErrors.email
                          ? "border-status-expired focus:border-status-expired"
                          : "border-slate-300 focus:border-brand-600",
                      )}
                    />
                  </div>
                  {fieldErrors.email && (
                    <p
                      id={emailErrorId}
                      className="mt-1.5 flex items-center gap-1 text-xs font-medium text-status-expired"
                    >
                      <AlertIcon className="h-3.5 w-3.5 shrink-0" />
                      {fieldErrors.email}
                    </p>
                  )}
                </div>

                <div>
                  <div className="flex items-center justify-between gap-2">
                    <label
                      htmlFor={passwordId}
                      className="block text-sm font-medium text-slate-700"
                    >
                      Password
                    </label>
                    <button
                      type="button"
                      onClick={() => switchView("forgot")}
                      className="text-sm font-medium text-brand-600 hover:text-brand-700"
                    >
                      Forgot password?
                    </button>
                  </div>
                  <div className="relative mt-1.5">
                    <LockIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      ref={passwordRef}
                      id={passwordId}
                      name="password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="current-password"
                      placeholder="Enter your password"
                      value={password}
                      onChange={(e) => {
                        setPassword(e.target.value);
                        if (fieldErrors.password) {
                          setFieldErrors((prev) => ({ ...prev, password: undefined }));
                        }
                      }}
                      aria-invalid={Boolean(fieldErrors.password)}
                      aria-describedby={fieldErrors.password ? passwordErrorId : undefined}
                      className={clsx(
                        "block w-full rounded-lg border bg-white py-2.5 pl-10 pr-11 text-sm text-slate-900 placeholder:text-slate-500 transition",
                        fieldErrors.password
                          ? "border-status-expired focus:border-status-expired"
                          : "border-slate-300 focus:border-brand-600",
                      )}
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      aria-pressed={showPassword}
                      className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                    >
                      {showPassword ? (
                        <EyeOffIcon className="h-4 w-4" />
                      ) : (
                        <EyeIcon className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                  {fieldErrors.password && (
                    <p
                      id={passwordErrorId}
                      className="mt-1.5 flex items-center gap-1 text-xs font-medium text-status-expired"
                    >
                      <AlertIcon className="h-3.5 w-3.5 shrink-0" />
                      {fieldErrors.password}
                    </p>
                  )}
                </div>

                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {submitting && <Spinner />}
                  {submitting ? "Signing in…" : "Sign in"}
                </button>
              </form>
            ) : (
              <form noValidate onSubmit={handleResetSubmit} className="mt-6 space-y-5">
                <div>
                  <label htmlFor={emailId} className="block text-sm font-medium text-slate-700">
                    Work email
                  </label>
                  <div className="relative mt-1.5">
                    <MailIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      ref={emailRef}
                      id={emailId}
                      name="email"
                      type="email"
                      inputMode="email"
                      autoComplete="email"
                      placeholder="you@company.com"
                      value={email}
                      onBlur={() => setEmail((v) => v.trim())}
                      onChange={(e) => {
                        setEmail(e.target.value);
                        if (fieldErrors.email) {
                          setFieldErrors((prev) => ({ ...prev, email: undefined }));
                        }
                      }}
                      aria-invalid={Boolean(fieldErrors.email)}
                      aria-describedby={fieldErrors.email ? emailErrorId : undefined}
                      className={clsx(
                        "block w-full rounded-lg border bg-white py-2.5 pl-10 pr-3 text-sm text-slate-900 placeholder:text-slate-500 transition",
                        fieldErrors.email
                          ? "border-status-expired focus:border-status-expired"
                          : "border-slate-300 focus:border-brand-600",
                      )}
                    />
                  </div>
                  {fieldErrors.email && (
                    <p
                      id={emailErrorId}
                      className="mt-1.5 flex items-center gap-1 text-xs font-medium text-status-expired"
                    >
                      <AlertIcon className="h-3.5 w-3.5 shrink-0" />
                      {fieldErrors.email}
                    </p>
                  )}
                </div>

                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {submitting && <Spinner />}
                  {submitting
                    ? "Sending link…"
                    : resetSent
                      ? "Resend reset link"
                      : "Send reset link"}
                </button>
              </form>
            )}

            <p className="mt-6 border-t border-slate-100 pt-5 text-center text-sm text-slate-600">
              New to RenewTrack?{" "}
              <Link to="/register" className="font-semibold text-brand-600 hover:text-brand-700">
                Create your organization
              </Link>
            </p>
          </section>

          {import.meta.env.DEV && (
            <details className="mt-5 rounded-xl border border-amber-200 bg-white/80 p-3 shadow-sm">
              <summary className="cursor-pointer select-none px-1 text-xs font-semibold uppercase tracking-wide text-slate-700 hover:text-slate-900">
                Developer sign-in (local sample data)
              </summary>
              <DevSignIn />
            </details>
          )}
        </div>
      </main>
    </div>
  );
}

function AlertBanner({
  banner,
  onResetPassword,
}: {
  banner: BannerState;
  onResetPassword?: () => void;
}) {
  const styles = {
    error: "border-red-200 bg-red-50 text-status-expired",
    warning: "border-amber-200 bg-amber-50 text-status-exp30",
    success: "border-green-200 bg-green-50 text-status-healthy",
  }[banner.tone];

  const Icon = banner.tone === "success" ? CheckCircleIcon : AlertIcon;

  return (
    <div
      role={banner.tone === "success" ? "status" : "alert"}
      className={clsx("mt-5 flex items-start gap-2.5 rounded-lg border p-3.5 text-sm", styles)}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0">
        <p className="font-medium leading-snug">{banner.message}</p>
        {banner.action === "reset-password" && onResetPassword && (
          <p className="mt-2">
            <button
              type="button"
              onClick={onResetPassword}
              className="text-xs font-semibold underline hover:no-underline"
            >
              Reset password now
            </button>
          </p>
        )}
        {banner.requestId && (
          <p className="mt-1 text-xs opacity-90">
            Request ID: <code>{banner.requestId}</code>
          </p>
        )}
      </div>
    </div>
  );
}

function Spinner() {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4 animate-spin" aria-hidden="true" focusable="false">
      <circle
        cx="12"
        cy="12"
        r="10"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        className="opacity-25"
      />
      <path
        d="M22 12a10 10 0 0 0-10-10"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
      />
    </svg>
  );
}
