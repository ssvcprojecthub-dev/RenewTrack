import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { apiRequest, type ItemReminderRule, type ReminderRule } from "@/api/workspace";
import { QueryError } from "@/components/QueryError";
import { useDataset } from "@/features/items/api";

import { ReminderScheduleForm } from "./ReminderScheduleForm";

const secondary =
  "rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold hover:bg-slate-50 disabled:opacity-60";

/** US-20: this item's reminders, which follow the organization's schedule unless changed here. */
export function ItemReminders({ itemId, canEdit }: { itemId: string; canEdit: boolean }) {
  const sampleData = useDataset() !== null;
  const client = useQueryClient();
  const [editing, setEditing] = useState(false);
  const url = `/api/v1/items/${itemId}/reminder-rule`;
  const queryKey = ["items", "reminders", itemId];
  const rule = useQuery({
    queryKey,
    queryFn: () => apiRequest<ItemReminderRule>(url),
    enabled: !sampleData,
  });
  const save = useMutation({
    mutationFn: (changed: ReminderRule | null) =>
      apiRequest<ItemReminderRule>(
        url,
        changed ? { method: "PATCH", body: JSON.stringify(changed) } : { method: "DELETE" },
      ),
    onSuccess: (saved) => {
      client.setQueryData(queryKey, saved);
      setEditing(false);
      void client.invalidateQueries({ queryKey: ["items", "activity", itemId] });
    },
  });

  if (sampleData) return <p className="text-slate-600">Sample data has no reminders.</p>;
  if (rule.isPending) {
    return (
      <p aria-busy="true" className="text-slate-600">
        Loading reminders…
      </p>
    );
  }
  if (rule.isError) return <QueryError error={rule.error} onRetry={() => void rule.refetch()} />;

  const { custom, offsets_days, overdue_repeat_days, escalate_owner_after_days } = rule.data;
  return (
    <div className="max-w-2xl space-y-4">
      <div role="status">
        <p className="font-medium">
          {custom
            ? "This item has its own reminder schedule."
            : "This item follows the organization's reminder schedule."}
        </p>
        <p className="mt-1 text-sm text-slate-600">
          The responsible person gets an email {offsets_days.join(", ")}{" "}
          {offsets_days.join() === "1" ? "day" : "days"} before the expiry date. If the item
          expires, reminders repeat every{" "}
          {overdue_repeat_days === 1 ? "day" : `${overdue_repeat_days} days`} until it is renewed.
        </p>
        <p className="mt-1 text-sm text-slate-600">
          The location&apos;s manager is told the day after the item expires, and the owners{" "}
          {escalate_owner_after_days === 1 ? "1 day" : `${escalate_owner_after_days} days`} after it
          expires.
        </p>
      </div>
      {save.isError && (
        <p
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-medium text-status-expired"
        >
          {save.error.message}
        </p>
      )}
      {editing ? (
        <ReminderScheduleForm
          rule={rule.data}
          submitLabel="Save schedule"
          busy={save.isPending}
          onSave={(changed) => save.mutate(changed)}
        >
          <button type="button" onClick={() => setEditing(false)} className={secondary}>
            Cancel
          </button>
        </ReminderScheduleForm>
      ) : (
        canEdit && (
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setEditing(true)} className={secondary}>
              Change for this item
            </button>
            {custom && (
              <button
                type="button"
                onClick={() => save.mutate(null)}
                disabled={save.isPending}
                className={secondary}
              >
                Use the organization&apos;s schedule
              </button>
            )}
          </div>
        )
      )}
    </div>
  );
}
