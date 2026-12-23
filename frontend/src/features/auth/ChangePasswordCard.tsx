import clsx from "clsx";
import { useId, useRef, useState, type FormEvent } from "react";

import {
  AlertIcon,
  CheckCircleIcon,
  EyeIcon,
  EyeOffIcon,
  LockIcon,
  ShieldIcon,
} from "@/components/icons";

import { authErrorMessage, changePassword } from "./api";
import { useAuth } from "./AuthProvider";
import { passwordMeetsPolicy } from "./passwordPolicy";
import { PasswordStrengthChecklist } from "./PasswordStrengthChecklist";

type FieldErrors = {
  currentPassword?: string;
  newPassword?: string;
  confirmPassword?: string;
};

/**
 * In-app password correction form backed by POST /api/v1/auth/password/change.
 * Verifies the user's current DB password hash, updates it in PostgreSQL, audits the change,
 * and revokes all other active sessions.
 */
export function ChangePasswordCard() {
  const { signIn } = useAuth();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [errorBanner, setErrorBanner] = useState<{ message: string; requestId?: string } | null>(
    null,
  );
  const [notice, setNotice] = useState<string | null>(null);

  const currentRef = useRef<HTMLInputElement>(null);
  const newRef = useRef<HTMLInputElement>(null);
  const confirmRef = useRef<HTMLInputElement>(null);

  const currentId = useId();
  const currentErrorId = useId();
  const newId = useId();
  const newHintId = useId();
  const newErrorId = useId();
  const confirmId = useId();
  const confirmErrorId = useId();

  function validate(): FieldErrors {
    const errors: FieldErrors = {};
    if (!currentPassword) {
      errors.currentPassword = "Enter your current password.";
    }
    if (newPassword.length < 10) {
      errors.newPassword = "New password must be at least 10 characters.";
    } else if (!passwordMeetsPolicy(newPassword)) {
      errors.newPassword =
        "Use 10 to 128 characters with 3 of: lowercase, uppercase, digit, symbol.";
    } else if (newPassword === currentPassword) {
      errors.newPassword = "New password must differ from your current password.";
    }
    if (!confirmPassword) {
      errors.confirmPassword = "Confirm your new password.";
    } else if (confirmPassword !== newPassword) {
      errors.confirmPassword = "Passwords do not match.";
    }
    return errors;
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorBanner(null);
    setNotice(null);
    const errors = validate();
    setFieldErrors(errors);

    if (errors.currentPassword) {
      currentRef.current?.focus();
      return;
    }
    if (errors.newPassword) {
      newRef.current?.focus();
      return;
    }
    if (errors.confirmPassword) {
      confirmRef.current?.focus();
      return;
    }

    setSubmitting(true);
    try {
      const session = await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      signIn(session.accessToken, session.role);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setShowCurrent(false);
      setShowNew(false);
      setShowConfirm(false);
      setNotice("Your password has been updated. Other devices are signed out within 15 minutes.");
    } catch (err) {
      const friendly = authErrorMessage(err);
      setErrorBanner({ message: friendly.message, requestId: friendly.requestId });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form
      noValidate
      onSubmit={onSubmit}
      className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-brand-50 text-brand-700">
          <ShieldIcon className="h-5 w-5" />
        </span>
        <div>
          <h2 className="text-base font-semibold text-slate-900">Change password</h2>
          <p className="text-sm text-slate-600">
            Verify your current password to save a new one and sign out other active devices.
          </p>
        </div>
      </div>

      {notice && (
        <p
          role="status"
          className="flex items-start gap-2 rounded-lg border border-green-200 bg-green-50 p-3.5 text-sm font-medium text-status-healthy"
        >
          <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0" />
          {notice}
        </p>
      )}
      {errorBanner && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3.5 text-sm text-status-expired"
        >
          <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
          <div className="min-w-0">
            <p className="font-medium leading-snug">{errorBanner.message}</p>
            {errorBanner.requestId && (
              <p className="mt-1 text-xs opacity-90">
                Request ID: <code>{errorBanner.requestId}</code>
              </p>
            )}
          </div>
        </div>
      )}

      <div>
        <label htmlFor={currentId} className="block text-sm font-medium text-slate-700">
          Current password
        </label>
        <div className="relative mt-1.5">
          <LockIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            ref={currentRef}
            id={currentId}
            name="current_password"
            type={showCurrent ? "text" : "password"}
            autoComplete="current-password"
            value={currentPassword}
            onChange={(e) => {
              setCurrentPassword(e.target.value);
              if (fieldErrors.currentPassword) {
                setFieldErrors((prev) => ({ ...prev, currentPassword: undefined }));
              }
            }}
            aria-invalid={Boolean(fieldErrors.currentPassword)}
            aria-describedby={fieldErrors.currentPassword ? currentErrorId : undefined}
            placeholder="Enter your current password"
            className={clsx(
              "block w-full rounded-lg border bg-white py-2.5 pl-10 pr-11 text-sm text-slate-900 placeholder:text-slate-500 transition",
              fieldErrors.currentPassword
                ? "border-status-expired focus:border-status-expired"
                : "border-slate-300 focus:border-brand-600",
            )}
          />
          <button
            type="button"
            onClick={() => setShowCurrent((v) => !v)}
            aria-label={showCurrent ? "Hide current password" : "Show current password"}
            aria-pressed={showCurrent}
            className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          >
            {showCurrent ? <EyeOffIcon className="h-4 w-4" /> : <EyeIcon className="h-4 w-4" />}
          </button>
        </div>
        {fieldErrors.currentPassword && (
          <p
            id={currentErrorId}
            className="mt-1.5 flex items-center gap-1 text-xs font-medium text-status-expired"
          >
            <AlertIcon className="h-3.5 w-3.5 shrink-0" />
            {fieldErrors.currentPassword}
          </p>
        )}
      </div>

      <div>
        <label htmlFor={newId} className="block text-sm font-medium text-slate-700">
          New password
        </label>
        <div className="relative mt-1.5">
          <LockIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            ref={newRef}
            id={newId}
            name="new_password"
            type={showNew ? "text" : "password"}
            autoComplete="new-password"
            value={newPassword}
            onChange={(e) => {
              setNewPassword(e.target.value);
              if (fieldErrors.newPassword) {
                setFieldErrors((prev) => ({ ...prev, newPassword: undefined }));
              }
            }}
            aria-invalid={Boolean(fieldErrors.newPassword)}
            aria-describedby={fieldErrors.newPassword ? `${newHintId} ${newErrorId}` : newHintId}
            placeholder="At least 10 characters"
            className={clsx(
              "block w-full rounded-lg border bg-white py-2.5 pl-10 pr-11 text-sm text-slate-900 placeholder:text-slate-500 transition",
              fieldErrors.newPassword
                ? "border-status-expired focus:border-status-expired"
                : "border-slate-300 focus:border-brand-600",
            )}
          />
          <button
            type="button"
            onClick={() => setShowNew((v) => !v)}
            aria-label={showNew ? "Hide new password" : "Show new password"}
            aria-pressed={showNew}
            className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          >
            {showNew ? <EyeOffIcon className="h-4 w-4" /> : <EyeIcon className="h-4 w-4" />}
          </button>
        </div>
        <PasswordStrengthChecklist password={newPassword} id={newHintId} />
        {fieldErrors.newPassword && (
          <p
            id={newErrorId}
            className="mt-1.5 flex items-center gap-1 text-xs font-medium text-status-expired"
          >
            <AlertIcon className="h-3.5 w-3.5 shrink-0" />
            {fieldErrors.newPassword}
          </p>
        )}
      </div>

      <div>
        <label htmlFor={confirmId} className="block text-sm font-medium text-slate-700">
          Confirm new password
        </label>
        <div className="relative mt-1.5">
          <LockIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            ref={confirmRef}
            id={confirmId}
            name="confirm_password"
            type={showConfirm ? "text" : "password"}
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => {
              setConfirmPassword(e.target.value);
              if (fieldErrors.confirmPassword) {
                setFieldErrors((prev) => ({ ...prev, confirmPassword: undefined }));
              }
            }}
            aria-invalid={Boolean(fieldErrors.confirmPassword)}
            aria-describedby={fieldErrors.confirmPassword ? confirmErrorId : undefined}
            placeholder="Re-enter your new password"
            className={clsx(
              "block w-full rounded-lg border bg-white py-2.5 pl-10 pr-11 text-sm text-slate-900 placeholder:text-slate-500 transition",
              fieldErrors.confirmPassword
                ? "border-status-expired focus:border-status-expired"
                : "border-slate-300 focus:border-brand-600",
            )}
          />
          <button
            type="button"
            onClick={() => setShowConfirm((v) => !v)}
            aria-label={showConfirm ? "Hide confirm password" : "Show confirm password"}
            aria-pressed={showConfirm}
            className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          >
            {showConfirm ? <EyeOffIcon className="h-4 w-4" /> : <EyeIcon className="h-4 w-4" />}
          </button>
        </div>
        {fieldErrors.confirmPassword && (
          <p
            id={confirmErrorId}
            className="mt-1.5 flex items-center gap-1 text-xs font-medium text-status-expired"
          >
            <AlertIcon className="h-3.5 w-3.5 shrink-0" />
            {fieldErrors.confirmPassword}
          </p>
        )}
      </div>

      <button
        type="submit"
        disabled={submitting}
        className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
      >
        {submitting ? "Updating password…" : "Update password"}
      </button>
    </form>
  );
}
