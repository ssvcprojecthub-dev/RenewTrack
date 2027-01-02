import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useMemo, useState, type FormEvent } from "react";

import { apiRequest, type OrgInfo, type ReminderRule } from "@/api/workspace";
import { CheckCircleIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { ChangePasswordCard } from "@/features/auth/ChangePasswordCard";
import { ReminderScheduleForm } from "@/features/reminders/ReminderScheduleForm";
import { browserTimezone, timezoneGroups } from "@/lib/timezones";

type OrgField = "name" | "t7" | "t30" | "t90";

type OrgPatch = {
  name: string;
  default_timezone: string;
  status_thresholds: {
    expiring_7: number;
    expiring_30: number;
    expiring_90: number;
  };
};

const INPUT =
  "mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand-600 aria-[invalid]:border-status-expired";

function parseWholeInt(text: string): number | null {
  const trimmed = text.trim();
  if (!/^\d+$/.test(trimmed)) return null;
  return Number(trimmed);
}

// US-20, US-27 (RT-326)
export function SettingsPage() {
  const qc = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const org = useQuery({
    queryKey: ["org"],
    queryFn: () => apiRequest<OrgInfo>("/api/v1/org"),
  });
  const reminders = useQuery({
    queryKey: ["settings-reminders"],
    queryFn: () => apiRequest<ReminderRule>("/api/v1/settings/reminders"),
  });

  const saveOrg = useMutation({
    mutationFn: (payload: OrgPatch) =>
      apiRequest<OrgInfo>("/api/v1/org", {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      setError(null);
      setNotice("Organization settings saved.");
      void qc.invalidateQueries({ queryKey: ["org"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["items"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not save settings."),
  });

  const saveReminders = useMutation({
    mutationFn: (rule: ReminderRule) =>
      apiRequest<ReminderRule>("/api/v1/settings/reminders", {
        method: "PATCH",
        body: JSON.stringify(rule),
      }),
    onSuccess: () => {
      setError(null);
      setNotice("Reminder schedule saved.");
      void qc.invalidateQueries({ queryKey: ["settings-reminders"] });
      void qc.invalidateQueries({ queryKey: ["items", "reminders"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not save reminders."),
  });

  if (org.isError) return <QueryError error={org.error} onRetry={() => void org.refetch()} />;

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-3xl">
      <p className="text-sm font-medium text-slate-500">Workspace</p>
      <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
        Settings
      </h1>

      {notice && (
        <p
          role="status"
          className="mt-4 flex items-center gap-2 rounded-lg border border-green-200 bg-green-50 p-3.5 text-sm font-medium text-status-healthy"
        >
          <CheckCircleIcon className="h-4 w-4" />
          {notice}
        </p>
      )}
      {error && (
        <p
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3.5 text-sm font-medium text-status-expired"
        >
          {error}
        </p>
      )}

      <section
        aria-labelledby="org-settings-heading"
        className="mt-6 space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="org-settings-heading" className="text-base font-semibold">
            Organization
          </h2>
          {org.data && (
            <p className="text-xs text-slate-500">
              Plan: <strong className="capitalize">{org.data.plan}</strong>
            </p>
          )}
        </div>

        {org.isPending ? (
          <p aria-busy="true" className="text-slate-600">
            Loading organization settings…
          </p>
        ) : (
          <OrgSettingsForm
            org={org.data}
            busy={saveOrg.isPending}
            onSave={(payload) => {
              setNotice(null);
              setError(null);
              saveOrg.mutate(payload);
            }}
          />
        )}
      </section>

      <section
        aria-labelledby="reminder-schedule"
        className="mt-6 space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <h2 id="reminder-schedule" className="text-base font-semibold">
          Default reminder schedule
        </h2>
        <p className="text-sm text-slate-600">
          Reminders are emailed to the responsible person at 09:00 at the item&apos;s location. You
          can change the schedule of a single item on its Reminders tab.
        </p>
        {reminders.isError ? (
          <QueryError error={reminders.error} onRetry={() => void reminders.refetch()} />
        ) : reminders.isPending ? (
          <p aria-busy="true" className="text-slate-600">
            Loading schedule…
          </p>
        ) : (
          <ReminderScheduleForm
            rule={reminders.data}
            submitLabel="Save reminder defaults"
            busy={saveReminders.isPending}
            onSave={(rule) => {
              setNotice(null);
              setError(null);
              saveReminders.mutate(rule);
            }}
          />
        )}
      </section>

      <div className="mt-6">
        <ChangePasswordCard />
      </div>
    </section>
  );
}

function OrgSettingsForm({
  org,
  busy,
  onSave,
}: {
  org: OrgInfo;
  busy: boolean;
  onSave: (payload: OrgPatch) => void;
}) {
  const id = useId();
  const initialTz = org.default_timezone || browserTimezone();
  const [orgName, setOrgName] = useState(org.name ?? "");
  const [timezone, setTimezone] = useState(initialTz);
  const [t7, setT7] = useState(String(org.status_thresholds?.expiring_7 ?? 7));
  const [t30, setT30] = useState(String(org.status_thresholds?.expiring_30 ?? 30));
  const [t90, setT90] = useState(String(org.status_thresholds?.expiring_90 ?? 90));
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<OrgField, string>>>({});

  useEffect(() => {
    setOrgName(org.name ?? "");
    setTimezone(org.default_timezone || browserTimezone());
    setT7(String(org.status_thresholds?.expiring_7 ?? 7));
    setT30(String(org.status_thresholds?.expiring_30 ?? 30));
    setT90(String(org.status_thresholds?.expiring_90 ?? 90));
  }, [org]);

  const groups = useMemo(() => timezoneGroups(initialTz), [initialTz]);

  function onSubmit(e: FormEvent) {
    e.preventDefault();

    const trimmedName = orgName.trim();
    const n7 = parseWholeInt(t7);
    const n30 = parseWholeInt(t30);
    const n90 = parseWholeInt(t90);

    const found: Partial<Record<OrgField, string>> = {};
    if (trimmedName.length < 2 || trimmedName.length > 200) {
      found.name = "Enter an organization name (2 to 200 characters).";
    }
    if (n7 === null || n7 < 0 || n7 > 365) {
      found.t7 = "Enter a whole number from 0 to 365.";
    }
    if (n30 === null || n30 < 1 || n30 > 730) {
      found.t30 = "Enter a whole number from 1 to 730.";
    } else if (n7 !== null && n7 >= 0 && n7 <= 365 && n30 <= n7) {
      found.t30 = "Must be greater than the urgent window.";
    }
    if (n90 === null || n90 < 2 || n90 > 1095) {
      found.t90 = "Enter a whole number from 2 to 1095.";
    } else if (n30 !== null && n30 >= 1 && n30 <= 730 && n90 <= n30) {
      found.t90 = "Must be greater than the soon window.";
    }

    setFieldErrors(found);
    const first = (["name", "t7", "t30", "t90"] as const).find((f) => found[f]);
    if (first) {
      document.getElementById(`${id}-${first}`)?.focus();
      return;
    }

    if (n7 === null || n30 === null || n90 === null) return;
    setOrgName(trimmedName);
    onSave({
      name: trimmedName,
      default_timezone: timezone,
      status_thresholds: {
        expiring_7: n7,
        expiring_30: n30,
        expiring_90: n90,
      },
    });
  }

  const thresholdInput = (
    field: "t7" | "t30" | "t90",
    label: string,
    value: string,
    set: (v: string) => void,
  ) => (
    <div>
      <label htmlFor={`${id}-${field}`} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      <input
        id={`${id}-${field}`}
        value={value}
        inputMode="numeric"
        onChange={(e) => set(e.target.value)}
        aria-invalid={fieldErrors[field] ? true : undefined}
        aria-describedby={fieldErrors[field] ? `${id}-${field}-error` : `${id}-thresholds-hint`}
        className={INPUT}
      />
      {fieldErrors[field] && (
        <p id={`${id}-${field}-error`} className="mt-1 text-sm font-medium text-status-expired">
          {fieldErrors[field]}
        </p>
      )}
    </div>
  );

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <div>
        <label htmlFor={`${id}-name`} className="block text-sm font-medium text-slate-700">
          Organization name
        </label>
        <input
          id={`${id}-name`}
          value={orgName}
          maxLength={200}
          onChange={(e) => setOrgName(e.target.value)}
          aria-invalid={fieldErrors.name ? true : undefined}
          aria-describedby={fieldErrors.name ? `${id}-name-error` : undefined}
          className={INPUT}
        />
        {fieldErrors.name && (
          <p id={`${id}-name-error`} className="mt-1 text-sm font-medium text-status-expired">
            {fieldErrors.name}
          </p>
        )}
      </div>

      <div>
        <label htmlFor={`${id}-tz`} className="block text-sm font-medium text-slate-700">
          Default time zone
        </label>
        <select
          id={`${id}-tz`}
          value={timezone}
          onChange={(e) => setTimezone(e.target.value)}
          aria-describedby={`${id}-tz-hint`}
          className={INPUT}
        >
          {groups.map(({ region, zones }) => (
            <optgroup key={region} label={region}>
              {zones.map((z) => (
                <option key={z.value} value={z.value}>
                  {z.label}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
        <p id={`${id}-tz-hint`} className="mt-1 text-xs text-slate-600">
          Used for organization reports and fallback expiry calculations.
        </p>
      </div>

      <fieldset className="space-y-3 border-t border-slate-100 pt-4">
        <legend className="text-sm font-semibold text-slate-800">
          Expiry warning thresholds (days)
        </legend>
        <p id={`${id}-thresholds-hint`} className="text-xs text-slate-600">
          Days remaining when items move into critical, soon, and early expiring buckets (0 ≤ urgent
          &lt; soon &lt; early).
        </p>
        <div className="grid gap-4 sm:grid-cols-3">
          {thresholdInput("t7", "Urgent window (days)", t7, setT7)}
          {thresholdInput("t30", "Soon window (days)", t30, setT30)}
          {thresholdInput("t90", "Early window (days)", t90, setT90)}
        </div>
      </fieldset>

      <button
        type="submit"
        disabled={busy}
        className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
      >
        {busy ? "Saving…" : "Save organization"}
      </button>
    </form>
  );
}
