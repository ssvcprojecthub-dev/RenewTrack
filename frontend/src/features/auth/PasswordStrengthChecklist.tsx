import clsx from "clsx";

import { CheckCircleIcon } from "@/components/icons";

import { evaluatePasswordPolicy } from "./passwordPolicy";

type Props = {
  password: string;
  email?: string;
  id?: string;
};

const CLASSES = [
  { key: "hasLower", label: "a-z" },
  { key: "hasUpper", label: "A-Z" },
  { key: "hasDigit", label: "0-9" },
  { key: "hasSymbol", label: "symbol" },
] as const;

/** Live accessible feedback matching the backend's 10-char / 3-of-4-classes rule. */
export function PasswordStrengthChecklist({ password, email, id }: Props) {
  const status = evaluatePasswordPolicy(password, email);
  const started = password.length > 0;
  const score =
    (status.minLength ? 1 : 0) +
    Math.min(status.classCount, 3) +
    (password.length >= 14 && status.meetsPolicy ? 1 : 0);

  const strength = !started
    ? { label: "Password requirements", width: "w-0", bar: "bg-slate-200", text: "text-slate-600" }
    : status.tooLong
      ? {
          label: "Too long",
          width: "w-1/4",
          bar: "bg-status-expired",
          text: "text-status-expired",
        }
      : score >= 5
        ? {
            label: "Strong password",
            width: "w-full",
            bar: "bg-status-healthy",
            text: "text-status-healthy",
          }
        : status.meetsPolicy
          ? { label: "Good password", width: "w-3/4", bar: "bg-brand-600", text: "text-brand-700" }
          : score >= 2
            ? {
                label: "Needs more variety",
                width: "w-2/4",
                bar: "bg-status-exp30",
                text: "text-status-exp30",
              }
            : {
                label: "Too short or weak",
                width: "w-1/4",
                bar: "bg-status-expired",
                text: "text-status-expired",
              };

  return (
    <div id={id} className="mt-2 rounded-lg border border-slate-200 bg-slate-50/80 p-3 text-xs">
      <div className="flex items-center justify-between gap-2">
        <span className={clsx("font-medium", strength.text)}>{strength.label}</span>
        {started && (
          <span className="text-slate-500">
            {status.classCount}/4 character types · {password.length} chars
          </span>
        )}
      </div>
      <div
        aria-hidden="true"
        className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200"
      >
        <div className={clsx("h-full transition-all duration-200", strength.width, strength.bar)} />
      </div>

      <ul className="mt-2.5 space-y-1.5 text-slate-600">
        <li className="flex items-center gap-1.5">
          <RuleBadge met={status.minLength} />
          <span className={clsx(status.minLength && "font-medium text-slate-800")}>
            At least 10 characters
          </span>
        </li>
        <li>
          <div className="flex items-center gap-1.5">
            <RuleBadge met={status.meetsClasses} />
            <span className={clsx(status.meetsClasses && "font-medium text-slate-800")}>
              Use at least 3 of 4 types ({Math.min(status.classCount, 3)}/3):
            </span>
          </div>
          <div className="mt-1.5 flex flex-wrap gap-1.5 pl-5">
            {CLASSES.map(({ key, label }) => {
              const met = status[key];
              return (
                <span
                  key={key}
                  className={clsx(
                    "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[0.7rem] font-medium",
                    met
                      ? "border-green-200 bg-green-50 text-status-healthy"
                      : "border-slate-200 bg-white text-slate-500",
                  )}
                >
                  {met ? "✓" : "○"} {label}
                </span>
              );
            })}
          </div>
        </li>
        {status.tooLong && (
          <li className="flex items-center gap-1.5 text-status-expired">
            <RuleBadge met={false} invalid />
            <span className="font-medium">At most 128 characters</span>
          </li>
        )}
        {email !== undefined && !status.differsFromEmail && (
          <li className="flex items-center gap-1.5 text-status-expired">
            <RuleBadge met={false} invalid />
            <span className="font-medium">Must be different from your email address</span>
          </li>
        )}
      </ul>
    </div>
  );
}

function RuleBadge({ met, invalid = false }: { met: boolean; invalid?: boolean }) {
  if (met) {
    return <CheckCircleIcon className="h-3.5 w-3.5 shrink-0 text-status-healthy" />;
  }
  return (
    <span
      aria-hidden="true"
      className={clsx(
        "inline-block h-3.5 w-3.5 shrink-0 rounded-full border",
        invalid ? "border-status-expired bg-red-50" : "border-slate-300 bg-white",
      )}
    />
  );
}
