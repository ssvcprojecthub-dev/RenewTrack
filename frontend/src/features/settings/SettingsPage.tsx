import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useState, type FormEvent } from "react";

import { apiRequest, type OrgInfo, type ReminderRule } from "@/api/workspace";
import { CheckCircleIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { ChangePasswordCard } from "@/features/auth/ChangePasswordCard";

// US-20, US-27
export function SettingsPage() {
  const qc = useQueryClient();
  const [orgName, setOrgName] = useState("");
  const [offsets, setOffsets] = useState("90, 60, 30, 14, 7, 1");
  const [overdueRepeat, setOverdueRepeat] = useState("3");
  const [escalateAfter, setEscalateAfter] = useState("7");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const orgNameId = useId();
  const offsetsId = useId();
  const repeatId = useId();
  const escalateId = useId();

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

  useEffect(() => {
    if (reminders.data) {
      setOffsets(reminders.data.offsets_days.join(", "));
      setOverdueRepeat(String(reminders.data.overdue_repeat_days));
      setEscalateAfter(String(reminders.data.escalate_owner_after_days));
    }
  }, [reminders.data]);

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
    mutationFn: () => {
      const parsedOffsets = offsets
        .split(",")
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isFinite(n) && n > 0);
      return apiRequest<ReminderRule>("/api/v1/settings/reminders", {
        method: "PATCH",
        body: JSON.stringify({
          offsets_days: parsedOffsets,
          overdue_repeat_days: Number(overdueRepeat),
          escalate_owner_after_days: Number(escalateAfter),
        }),
      });
    },
    onSuccess: () => {
      setError(null);
      setNotice("Reminder schedule saved.");
      void qc.invalidateQueries({ queryKey: ["settings-reminders"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not save reminders."),
  });

  if (org.isError) return <QueryError error={org.error} onRetry={() => void org.refetch()} />;

  function onOrgSubmit(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    saveOrg.mutate();
  }

  function onRemSubmit(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    saveReminders.mutate();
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

      <form
        onSubmit={onRemSubmit}
        className="mt-6 space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <h2 className="text-base font-semibold">Default reminder schedule</h2>
        <div>
          <label htmlFor={offsetsId} className="block text-sm font-medium text-slate-700">
            Days before expiry (comma-separated)
          </label>
          <input
            id={offsetsId}
            value={offsets}
            onChange={(e) => setOffsets(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor={repeatId} className="block text-sm font-medium text-slate-700">
              Repeat overdue every (days)
            </label>
            <input
              id={repeatId}
              type="number"
              min={1}
              max={30}
              value={overdueRepeat}
              onChange={(e) => setOverdueRepeat(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor={escalateId} className="block text-sm font-medium text-slate-700">
              Escalate to owner after (days)
            </label>
            <input
              id={escalateId}
              type="number"
              min={1}
              max={60}
              value={escalateAfter}
              onChange={(e) => setEscalateAfter(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>
        <button
          type="submit"
          disabled={saveReminders.isPending}
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
        >
          Save reminder defaults
        </button>
      </form>

      <div className="mt-6">
        <ChangePasswordCard />
      </div>
    </section>
  );
}
