import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useState, type FormEvent } from "react";

import { apiRequest, type OrgInfo, type ReminderRule } from "@/api/workspace";
import { CheckCircleIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { ChangePasswordCard } from "@/features/auth/ChangePasswordCard";
import { ReminderScheduleForm } from "@/features/reminders/ReminderScheduleForm";

// US-20, US-27
export function SettingsPage() {
  const qc = useQueryClient();
  const [orgName, setOrgName] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const orgNameId = useId();

  const org = useQuery({
    queryKey: ["org"],
    queryFn: () => apiRequest<OrgInfo>("/api/v1/org"),
  });
  const reminders = useQuery({
    queryKey: ["settings-reminders"],
    queryFn: () => apiRequest<ReminderRule>("/api/v1/settings/reminders"),
  });

  useEffect(() => {
    if (org.data) setOrgName(org.data.name);
  }, [org.data]);

  const saveOrg = useMutation({
    mutationFn: () =>
      apiRequest<OrgInfo>("/api/v1/org", {
        method: "PATCH",
        body: JSON.stringify({ name: orgName.trim() }),
      }),
    onSuccess: () => {
      setError(null);
      setNotice("Organization settings saved.");
      void qc.invalidateQueries({ queryKey: ["org"] });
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

  function onOrgSubmit(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    saveOrg.mutate();
  }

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

      <form
        onSubmit={onOrgSubmit}
        className="mt-6 space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <h2 className="text-base font-semibold">Organization</h2>
        <div>
          <label htmlFor={orgNameId} className="block text-sm font-medium text-slate-700">
            Organization name
          </label>
          <input
            id={orgNameId}
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        {org.data && (
          <p className="text-xs text-slate-500">
            Plan: <strong className="capitalize">{org.data.plan}</strong> · Default timezone:{" "}
            <strong>{org.data.default_timezone}</strong>
          </p>
        )}
        <button
          type="submit"
          disabled={saveOrg.isPending}
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
        >
          Save organization
        </button>
      </form>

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
