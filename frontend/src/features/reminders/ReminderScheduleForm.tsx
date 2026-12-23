import { useId, useState, type FormEvent, type ReactNode } from "react";

import type { ReminderRule } from "@/api/workspace";

const MAX_DAYS = 365;
const MAX_REMINDERS = 10;
type Field = "offsets" | "repeat" | "escalate";

/** "30, 7" → [30, 7]; null if any part is not a usable number of days. */
export function parseDays(text: string): number[] | null {
  const days = text.split(",").map((part) => part.trim());
  if (days.at(-1) === "") days.pop(); // a comma at the end
  const valid = days.every((d) => /^\d+$/.test(d) && Number(d) >= 1 && Number(d) <= MAX_DAYS);
  const unique = [...new Set(days.map(Number))].sort((a, b) => b - a);
  return valid && unique.length >= 1 && unique.length <= MAX_REMINDERS ? unique : null;
}

const within = (text: string, max: number) =>
  /^\d+$/.test(text) && Number(text) >= 1 && Number(text) <= max;

/** US-20: when reminders are sent, for the organization or for one item. */
export function ReminderScheduleForm({
  rule,
  submitLabel,
  busy,
  onSave,
  children,
}: {
  rule: ReminderRule;
  submitLabel: string;
  busy: boolean;
  onSave: (rule: ReminderRule) => void;
  children?: ReactNode;
}) {
  const id = useId();
  const [offsets, setOffsets] = useState(rule.offsets_days.join(", "));
  const [repeat, setRepeat] = useState(String(rule.overdue_repeat_days));
  const [escalate, setEscalate] = useState(String(rule.escalate_owner_after_days));
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});

  function submit(e: FormEvent) {
    e.preventDefault();
    const days = parseDays(offsets);
    const found: typeof errors = {};
    if (!days)
      found.offsets = `Enter 1 to ${MAX_REMINDERS} numbers from 1 to ${MAX_DAYS}, separated by commas.`;
    if (!within(repeat, 30)) found.repeat = "Enter a number from 1 to 30.";
    if (!within(escalate, 60)) found.escalate = "Enter a number from 1 to 60.";
    setErrors(found);
    const first = (["offsets", "repeat", "escalate"] as const).find((f) => found[f]);
    if (first) document.getElementById(`${id}-${first}`)?.focus();
    else if (days) {
      setOffsets(days.join(", "));
      onSave({
        offsets_days: days,
        overdue_repeat_days: Number(repeat),
        escalate_owner_after_days: Number(escalate),
      });
    }
  }

  const input = (field: Field, label: string, value: string, set: (v: string) => void) => (
    <div>
      <label htmlFor={`${id}-${field}`} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      <input
        id={`${id}-${field}`}
        value={value}
        inputMode={field === "offsets" ? "text" : "numeric"}
        onChange={(e) => set(e.target.value)}
        aria-invalid={errors[field] ? true : undefined}
        aria-describedby={errors[field] ? `${id}-${field}-error` : undefined}
        className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm aria-[invalid]:border-status-expired"
      />
      {errors[field] && (
        <p id={`${id}-${field}-error`} className="mt-1 text-sm font-medium text-status-expired">
          {errors[field]}
        </p>
      )}
    </div>
  );

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      {input("offsets", "Days before expiry (comma-separated)", offsets, setOffsets)}
      <div className="grid gap-4 sm:grid-cols-2">
        {input("repeat", "Repeat overdue every (days)", repeat, setRepeat)}
        {input("escalate", "Escalate to owner after (days)", escalate, setEscalate)}
      </div>
      <p className="text-sm text-slate-600">
        The location&apos;s manager is told the day after an item expires. The owners are told after
        the number of days above, counted again from when someone says they are working on it.
      </p>
      <div className="flex flex-wrap gap-2">
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
        >
          {submitLabel}
        </button>
        {children}
      </div>
    </form>
  );
}
