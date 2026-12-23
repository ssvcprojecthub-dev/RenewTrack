import clsx from "clsx";
import { useId, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { AlertIcon, EyeIcon, EyeOffIcon, LockIcon, MailIcon } from "@/components/icons";
import { Logo } from "@/components/Logo";

import { authErrorMessage, registerUser } from "./api";
import { passwordMeetsPolicy } from "./passwordPolicy";
import { PasswordStrengthChecklist } from "./PasswordStrengthChecklist";

type FieldErrors = {
  organizationName?: string;
  name?: string;
  email?: string;
  password?: string;
};

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// US-01: Organization + owner registration form.
export function RegisterPage() {
  const navigate = useNavigate();

  const [organizationName, setOrganizationName] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [errorBanner, setErrorBanner] = useState<{
    message: string;
    code?: string;
    requestId?: string;
  } | null>(null);

  const orgRef = useRef<HTMLInputElement>(null);
  const nameRef = useRef<HTMLInputElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);

  const orgId = useId();
  const orgErrorId = useId();
  const nameId = useId();
  const nameErrorId = useId();
  const emailId = useId();
  const emailErrorId = useId();
  const passwordId = useId();
  const passwordHintId = useId();
  const passwordErrorId = useId();

  function validate(): FieldErrors {
    const errors: FieldErrors = {};
    if (organizationName.trim().length < 2) {
      errors.organizationName = "Enter your organization name (at least 2 characters).";
    }
    if (!name.trim()) {
      errors.name = "Enter your full name.";
    }
    const trimmedEmail = email.trim();
    if (!trimmedEmail) {
      errors.email = "Enter your work email address.";
    } else if (!EMAIL_PATTERN.test(trimmedEmail)) {
      errors.email = "Enter a valid email address (for example, name@company.com).";
    }
    if (!passwordMeetsPolicy(password)) {
      errors.password =
        "Use at least 10 characters with 3 of: lowercase, uppercase, digit, symbol.";
    } else if (trimmedEmail && password.toLowerCase() === trimmedEmail.toLowerCase()) {
      errors.password = "Password cannot match your email address.";
    }
    return errors;
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorBanner(null);
    const errors = validate();
    setFieldErrors(errors);
    if (errors.organizationName) {
      orgRef.current?.focus();
      return;
    }
    if (errors.name) {
      nameRef.current?.focus();
      return;
    }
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
      const result = await registerUser({
        organization_name: organizationName,
        name,
        email,
        password,
      });
      navigate("/verify-email", { replace: true, state: { email: result.email } });
    } catch (error) {
      const friendly = authErrorMessage(error);
      setErrorBanner({
        message: friendly.message,
        code: friendly.code,
        requestId: friendly.requestId,
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-canvas px-4 py-10 sm:px-6">
      <div className="w-full max-w-md">
        <div className="mb-7 flex justify-center">
          <Logo tagline />
        </div>

        <section
          aria-labelledby="page-title"
          className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8"
        >
          <div className="mb-5 grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-center text-sm font-medium">
            <Link
              to="/login"
              className="rounded-lg px-3 py-2 text-slate-600 transition hover:text-slate-900"
            >
              Sign in
            </Link>
            <span
              aria-current="page"
              className="rounded-lg bg-white px-3 py-2 font-semibold text-slate-900 shadow-sm"
            >
              Create account
            </span>
          </div>

          <header>
            <h1 id="page-title" className="text-2xl font-semibold tracking-tight text-slate-900">
              Create your organization
            </h1>
            <p className="mt-1.5 text-sm text-slate-600">
              Set up your RenewTrack workspace and start tracking renewals in minutes.
            </p>
          </header>

          {errorBanner && (
            <div
              role="alert"
              className="mt-5 flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 p-3.5 text-sm text-status-expired"
            >
              <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
              <div className="min-w-0">
                <p className="font-medium leading-snug">{errorBanner.message}</p>
                {errorBanner.code === "CONFLICT_DUPLICATE_EMAIL" && (
                  <p className="mt-2">
                    <Link
                      to="/login"
                      state={{ email: email.trim() }}
                      className="text-xs font-semibold underline hover:no-underline"
                    >
                      Sign in with this email
                    </Link>
                  </p>
                )}
                {errorBanner.requestId && (
                  <p className="mt-1 text-xs opacity-90">
                    Request ID: <code>{errorBanner.requestId}</code>
                  </p>
                )}
              </div>
            </div>
          )}

          <form noValidate onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label htmlFor={orgId} className="block text-sm font-medium text-slate-700">
                Organization name
              </label>
              <input
                ref={orgRef}
                id={orgId}
                name="organization_name"
                type="text"
                autoComplete="organization"
                placeholder="Acme Clinic"
                value={organizationName}
                onChange={(e) => {
                  setOrganizationName(e.target.value);
                  if (fieldErrors.organizationName) {
                    setFieldErrors((prev) => ({ ...prev, organizationName: undefined }));
                  }
                }}
                aria-invalid={Boolean(fieldErrors.organizationName)}
                aria-describedby={fieldErrors.organizationName ? orgErrorId : undefined}
                className={clsx(
                  "mt-1.5 block w-full rounded-lg border bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-500 transition",
                  fieldErrors.organizationName
                    ? "border-status-expired focus:border-status-expired"
                    : "border-slate-300 focus:border-brand-600",
                )}
              />
              {fieldErrors.organizationName && (
                <p
                  id={orgErrorId}
                  className="mt-1.5 flex items-center gap-1 text-xs font-medium text-status-expired"
                >
                  <AlertIcon className="h-3.5 w-3.5 shrink-0" />
                  {fieldErrors.organizationName}
                </p>
              )}
            </div>

            <div>
              <label htmlFor={nameId} className="block text-sm font-medium text-slate-700">
                Your name
              </label>
              <input
                ref={nameRef}
                id={nameId}
                name="name"
                type="text"
                autoComplete="name"
                placeholder="Asha Rao"
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  if (fieldErrors.name) {
                    setFieldErrors((prev) => ({ ...prev, name: undefined }));
                  }
                }}
                aria-invalid={Boolean(fieldErrors.name)}
                aria-describedby={fieldErrors.name ? nameErrorId : undefined}
                className={clsx(
                  "mt-1.5 block w-full rounded-lg border bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-500 transition",
                  fieldErrors.name
                    ? "border-status-expired focus:border-status-expired"
                    : "border-slate-300 focus:border-brand-600",
                )}
              />
              {fieldErrors.name && (
                <p
                  id={nameErrorId}
                  className="mt-1.5 flex items-center gap-1 text-xs font-medium text-status-expired"
                >
                  <AlertIcon className="h-3.5 w-3.5 shrink-0" />
                  {fieldErrors.name}
                </p>
              )}
            </div>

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
              <label htmlFor={passwordId} className="block text-sm font-medium text-slate-700">
                Password
              </label>
              <div className="relative mt-1.5">
                <LockIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  ref={passwordRef}
                  id={passwordId}
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  placeholder="Create a strong password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (fieldErrors.password) {
                      setFieldErrors((prev) => ({ ...prev, password: undefined }));
                    }
                  }}
                  aria-invalid={Boolean(fieldErrors.password)}
                  aria-describedby={
                    fieldErrors.password ? `${passwordHintId} ${passwordErrorId}` : passwordHintId
                  }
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
              <PasswordStrengthChecklist password={password} email={email} id={passwordHintId} />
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
              className="mt-2 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting ? "Creating account…" : "Create account"}
            </button>
          </form>

          <p className="mt-6 border-t border-slate-100 pt-5 text-center text-sm text-slate-600">
            Already have an account?{" "}
            <Link to="/login" className="font-semibold text-brand-600 hover:text-brand-700">
              Sign in
            </Link>
          </p>
        </section>
      </div>
    </main>
  );
}
