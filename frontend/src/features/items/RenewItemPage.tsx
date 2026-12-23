import clsx from "clsx";
import { useId, useRef, useState, type FormEvent, type ReactNode, type Ref } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiRequestError } from "@/api/errors";
import { ArrowRightIcon, CheckCircleIcon, ChevronRightIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { StatusBadge } from "@/components/StatusBadge";
import { useAuth } from "@/features/auth/AuthProvider";
import { canOnItem } from "@/features/auth/permissions";
import { useMe } from "@/features/auth/useMe";
import { DocumentUploader, useUploads } from "@/features/documents/DocumentUploader";
import { describeDaysLeft, formatDate } from "@/lib/dates";
import { CYCLE_LABEL, suggestNextExpiry } from "@/lib/recurrence";

import { useItem, useRenewItem } from "./api";
import type { RenewedState } from "./ItemDetailPage";
import type { CycleType, ItemDetail } from "./types";

const STEPS = ["Details", "Documents", "Review"] as const;
type Period = Exclude<CycleType, "none"> | "manual";
const PERIOD_LABEL: Record<Period, string> = {
  yearly: CYCLE_LABEL.yearly,
  quarterly: CYCLE_LABEL.quarterly,
  monthly: CYCLE_LABEL.monthly,
  custom: CYCLE_LABEL.custom,
  manual: "I'll enter the date myself",
};
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

// US-09 (RT-205): renew an item. Reached in two clicks from the dashboard (row → Renew).
export function RenewItemPage() {
  const { itemId = "" } = useParams();
  const { role } = useAuth();
  const me = useMe();
  const item = useItem(itemId);

  if (item.isPending || (role === "staff" && me.isPending)) {
    return (
      <p aria-busy="true" className="text-slate-600">
        Loading item…
      </p>
    );
  }
  if (!item.data) {
    return <QueryError error={item.error} onRetry={() => void item.refetch()} />;
  }
  if (!canOnItem(role, me.data?.user_id, "items.renew", item.data) || item.data.archived) {
    return (
      <section aria-labelledby="page-title" className="mx-auto max-w-2xl">
        <h1 id="page-title" className="text-2xl font-semibold">
          This item can&apos;t be renewed
        </h1>
        <p className="mt-2 text-slate-600">
          {item.data.archived
            ? "Archived items can't be renewed. Unarchive it first."
            : role === "staff"
              ? "You can only renew items you are responsible for."
              : "Your role doesn't allow renewing items. Ask an owner or admin."}
        </p>
        <Link to={`/items/${itemId}`} className="mt-4 inline-block font-semibold text-brand-600">
          Back to item
        </Link>
      </section>
    );
  }
  return <RenewWizard item={item.data} />;
}

type Errors = { newExpiry?: string; issueDate?: string };

/** A date before the recorded one can only be right if the recorded one was a mistake. */
const isEarlier = (item: ItemDetail, newExpiry: string) =>
  ISO_DATE.test(newExpiry) && newExpiry < item.expiry_date;

function validate(
  item: ItemDetail,
  newExpiry: string,
  issueDate: string,
  earlierConfirmed: boolean,
): Errors {
  const errors: Errors = {};
  if (!ISO_DATE.test(newExpiry)) errors.newExpiry = "Enter the new expiry date.";
  else if (isEarlier(item, newExpiry) && earlierConfirmed) {
    // The user is correcting the recorded date.
  } else if (newExpiry <= item.expiry_date)
    errors.newExpiry = `Must be after the current expiry date (${formatDate(item.expiry_date)}).`;
  if (issueDate && !ISO_DATE.test(issueDate)) errors.issueDate = "Enter a valid date.";
  else if (issueDate && ISO_DATE.test(newExpiry) && issueDate >= newExpiry)
    errors.issueDate = "Must be before the new expiry date.";
  return errors;
}

function RenewWizard({ item: loaded }: { item: ItemDetail }) {
  // Keep the values from before the renewal: the item refetches while documents upload.
  const [item] = useState(loaded);
  const navigate = useNavigate();
  const renew = useRenewItem(item.id);
  const uploads = useUploads(item.id, { autoStart: false });
  const [saving, setSaving] = useState(false);
  const [step, setStep] = useState(0);
  const suggest = (p: Period) =>
    p === "manual" ? null : suggestNextExpiry(item.expiry_date, p, item.cycle_custom_days);
  const periods: Period[] = ["yearly", "quarterly", "monthly"];
  if (item.cycle_custom_days) periods.push("custom");
  periods.push("manual");
  const initialPeriod = periods.find((p) => p === item.cycle_type) ?? "manual";
  const [period, setPeriod] = useState<Period>(initialPeriod);
  const [newExpiry, setNewExpiry] = useState(suggest(initialPeriod) ?? "");
  const [issueDate, setIssueDate] = useState("");
  const [earlierConfirmed, setEarlierConfirmed] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const expiryRef = useRef<HTMLInputElement>(null);
  const issueRef = useRef<HTMLInputElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const ids = { period: useId(), expiry: useId(), issue: useId(), hint: useId() };

  const goTo = (next: number) => {
    setStep(next);
    // Move focus to the step heading so screen-reader users hear the new step.
    requestAnimationFrame(() => headingRef.current?.focus());
  };

  const onExpiry = (date: string) => {
    setNewExpiry(date);
    setEarlierConfirmed(false); // confirmed for one date only
  };

  const onPeriod = (p: Period) => {
    setPeriod(p);
    if (p !== "manual") onExpiry(suggest(p) ?? "");
    setErrors({});
  };

  const onDetailsNext = (e: FormEvent) => {
    e.preventDefault();
    const found = validate(item, newExpiry, issueDate, earlierConfirmed);
    setErrors(found);
    if (found.newExpiry) return expiryRef.current?.focus();
    if (found.issueDate) return issueRef.current?.focus();
    goTo(1);
  };

  // Documents upload after the renewal, so they are filed under the new cycle and cancelling the
  // wizard leaves nothing behind. A failed upload does not undo the renewal.
  const onConfirm = async () => {
    setSaving(true);
    try {
      const renewed = await renew.mutateAsync({
        new_expiry_date: newExpiry,
        issue_date: issueDate || null,
        confirm_earlier_date: earlierConfirmed,
      });
      const failedUploads = await uploads.uploadReady();
      navigate(`/items/${item.id}`, {
        replace: true,
        state: { renewedTo: renewed.expiry_date, failedUploads } satisfies RenewedState,
      });
    } catch {
      setSaving(false); // shown from renew.error
    }
  };

  const toUpload = uploads.uploads.filter((u) => u.status === "ready");
  const suggested = period !== "manual" && newExpiry === suggest(period);

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-2xl">
      <nav aria-label="Breadcrumb" className="text-sm text-slate-500">
        <ol className="flex flex-wrap items-center gap-1">
          <li>
            <Link to="/items" className="hover:text-slate-800 hover:underline">
              Items
            </Link>
          </li>
          <li aria-hidden="true">
            <ChevronRightIcon className="h-4 w-4" />
          </li>
          <li>
            <Link to={`/items/${item.id}`} className="hover:text-slate-800 hover:underline">
              {item.title}
            </Link>
          </li>
          <li aria-hidden="true">
            <ChevronRightIcon className="h-4 w-4" />
          </li>
          <li aria-current="page" className="font-medium text-slate-700">
            Renew
          </li>
        </ol>
      </nav>

      <div className="mt-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-8">
        <Stepper current={step} />

        <h1 id="page-title" className="mt-8 text-2xl font-semibold">
          Renew {item.title}
        </h1>
        <p className="mt-1 flex flex-wrap items-center gap-2 text-slate-600">
          Currently expires {formatDate(item.expiry_date)}
          <span aria-hidden="true">·</span>
          <StatusBadge status={item.status} />
        </p>

        <h2
          ref={headingRef}
          tabIndex={-1}
          className="mt-6 text-lg font-semibold focus:outline-none"
        >
          Step {step + 1} of 3: {STEPS[step]}
        </h2>

        {step === 0 && (
          <form noValidate onSubmit={onDetailsNext} className="mt-4 space-y-5">
            <div>
              <label htmlFor={ids.period} className="block font-medium">
                Renewal period
              </label>
              <select
                id={ids.period}
                value={period}
                onChange={(e) => onPeriod(e.target.value as Period)}
                aria-describedby={ids.hint}
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
              >
                {periods.map((p) => (
                  <option key={p} value={p}>
                    {p === "custom" ? `Every ${item.cycle_custom_days} days` : PERIOD_LABEL[p]}
                  </option>
                ))}
              </select>
              <p id={ids.hint} className="mt-1 text-sm text-slate-500">
                Used to suggest the new expiry date from the current one.
              </p>
            </div>

            <DateField
              id={ids.expiry}
              inputRef={expiryRef}
              label="New expiry date"
              required
              value={newExpiry}
              onChange={onExpiry}
              error={errors.newExpiry}
              hint={
                suggested
                  ? "Suggested from the renewal period. Check it against the new certificate."
                  : "Enter the expiry date printed on the new certificate."
              }
            />
            {isEarlier(item, newExpiry) && (
              <label className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm">
                <input
                  type="checkbox"
                  checked={earlierConfirmed}
                  onChange={(e) => {
                    setEarlierConfirmed(e.target.checked);
                    setErrors({});
                  }}
                  className="mt-0.5 h-4 w-4 rounded border-slate-300"
                />
                The certificate says {formatDate(newExpiry)}. The recorded date,{" "}
                {formatDate(item.expiry_date)}, was wrong.
              </label>
            )}
            <DateField
              id={ids.issue}
              inputRef={issueRef}
              label="Issue date (optional)"
              value={issueDate}
              onChange={setIssueDate}
              error={errors.issueDate}
            />

            <Actions
              back={
                <Link to={`/items/${item.id}`} className={SECONDARY}>
                  Cancel
                </Link>
              }
              next={
                <button type="submit" className={PRIMARY}>
                  Next
                  <ArrowRightIcon className="h-4 w-4" />
                </button>
              }
            />
          </form>
        )}

        {step === 1 && (
          <div className="mt-4">
            <DocumentUploader {...uploads} label="Renewal documents (optional)" />
            <Actions
              back={
                <button type="button" onClick={() => goTo(0)} className={SECONDARY}>
                  Back
                </button>
              }
              next={
                <button type="button" onClick={() => goTo(2)} className={PRIMARY}>
                  {uploads.uploads.length ? "Next" : "Skip"}
                  <ArrowRightIcon className="h-4 w-4" />
                </button>
              }
            />
          </div>
        )}

        {step === 2 && (
          <div className="mt-4">
            <dl className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
              <ReviewRow term="Item" value={item.title} />
              <ReviewRow
                term="Current expiry"
                value={`${formatDate(item.expiry_date)} (${describeDaysLeft(item.days_until_expiry)})`}
              />
              <ReviewRow term="New expiry" value={formatDate(newExpiry)} strong />
              <ReviewRow term="Issue date" value={issueDate ? formatDate(issueDate) : "—"} />
              <ReviewRow
                term="Documents"
                value={toUpload.length ? toUpload.map((u) => u.file.name).join(", ") : "None"}
              />
            </dl>
            <p className="mt-3 text-sm text-slate-600">
              Renewing starts a new cycle: reminders for the old expiry date stop, and new ones are
              scheduled.
            </p>
            {renew.isError && (
              <div className="mt-4">
                <RenewError error={renew.error} onBack={() => goTo(0)} />
              </div>
            )}
            <Actions
              back={
                <button
                  type="button"
                  onClick={() => goTo(1)}
                  disabled={saving}
                  className={SECONDARY}
                >
                  Back
                </button>
              }
              next={
                <button
                  type="button"
                  onClick={() => void onConfirm()}
                  disabled={saving}
                  className={PRIMARY}
                >
                  <CheckCircleIcon className="h-5 w-5" />
                  {!saving
                    ? "Confirm renewal"
                    : renew.isSuccess
                      ? "Uploading documents…"
                      : "Renewing…"}
                </button>
              }
            />
          </div>
        )}
      </div>
    </section>
  );
}

const PRIMARY =
  "inline-flex items-center justify-center gap-2 rounded-lg bg-brand-600 px-5 py-2.5 font-semibold text-white shadow-sm hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60";
const SECONDARY =
  "inline-flex items-center justify-center rounded-lg border border-slate-300 bg-white px-5 py-2.5 font-semibold hover:bg-slate-50 disabled:opacity-60";

function Actions({ back, next }: { back: ReactNode; next: ReactNode }) {
  return (
    <div className="mt-8 flex flex-col-reverse gap-3 border-t border-slate-100 pt-5 sm:flex-row sm:justify-between">
      {back}
      {next}
    </div>
  );
}

function Stepper({ current }: { current: number }) {
  return (
    <ol aria-label="Progress" className="flex items-start">
      {STEPS.map((label, i) => {
        const done = i < current;
        const active = i === current;
        return (
          <li
            key={label}
            aria-current={active ? "step" : undefined}
            className="relative flex flex-1 flex-col items-center text-center"
          >
            {i > 0 && (
              <span
                aria-hidden="true"
                className={clsx(
                  "absolute right-1/2 top-4 h-0.5 w-full -translate-x-4",
                  done || active ? "bg-brand-600" : "bg-slate-200",
                )}
              />
            )}
            <span
              className={clsx(
                "relative z-10 grid h-8 w-8 place-items-center rounded-full border-2 text-sm font-semibold",
                active && "border-brand-600 bg-brand-600 text-white",
                done && "border-brand-600 bg-white text-brand-600",
                !active && !done && "border-slate-300 bg-white text-slate-500",
              )}
            >
              {done ? <CheckCircleIcon className="h-5 w-5" /> : i + 1}
            </span>
            <span
              className={clsx(
                "mt-2 text-xs font-medium sm:text-sm",
                active ? "text-brand-700" : "text-slate-500",
              )}
            >
              {label}
              {done && <span className="sr-only"> (completed)</span>}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function DateField({
  id,
  inputRef,
  label,
  value,
  onChange,
  error,
  hint,
  required = false,
}: {
  id: string;
  inputRef: Ref<HTMLInputElement>;
  label: string;
  value: string;
  onChange: (v: string) => void;
  error?: string;
  hint?: string;
  required?: boolean;
}) {
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ");
  return (
    <div>
      <label htmlFor={id} className="block font-medium">
        {label}
        {required && (
          <span aria-hidden="true" className="text-status-expired">
            {" "}
            *
          </span>
        )}
      </label>
      <input
        ref={inputRef}
        id={id}
        type="date"
        value={value}
        required={required}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={clsx(
          "mt-1 block w-full rounded-lg border bg-white px-3 py-2.5",
          error ? "border-status-expired" : "border-slate-300",
        )}
      />
      {hint && (
        <p id={`${id}-hint`} className="mt-1 text-sm text-slate-500">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="mt-1 text-sm font-medium text-status-expired">
          {error}
        </p>
      )}
    </div>
  );
}

function ReviewRow({
  term,
  value,
  strong = false,
}: {
  term: string;
  value: string;
  strong?: boolean;
}) {
  return (
    <div className="grid grid-cols-[8rem_minmax(0,1fr)] gap-3 px-4 py-3">
      <dt className="text-slate-500">{term}</dt>
      <dd className={clsx("break-words", strong && "font-semibold text-slate-900")}>{value}</dd>
    </div>
  );
}

function RenewError({ error, onBack }: { error: unknown; onBack: () => void }) {
  const validation = error instanceof ApiRequestError && error.status === 422;
  return (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4">
      <p className="font-medium text-status-expired">
        {error instanceof Error ? error.message : "The renewal failed."}
      </p>
      {error instanceof ApiRequestError && error.requestId && (
        <p className="mt-1 text-sm text-slate-700">
          Request ID: <code>{error.requestId}</code>
        </p>
      )}
      {validation && (
        <button type="button" onClick={onBack} className="mt-2 text-sm font-semibold underline">
          Change the dates
        </button>
      )}
    </div>
  );
}
