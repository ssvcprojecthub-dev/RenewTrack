import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest } from "@/api/workspace";

type Preference = { email_opt_out_noncritical: boolean };
const queryKey = ["email-preference"];

/** US-21: opt out of the early reminders. Later and overdue ones are always sent. */
export function EmailPreference() {
  const client = useQueryClient();
  const preference = useQuery({
    queryKey,
    queryFn: () => apiRequest<Preference>("/api/v1/org/me"),
  });
  const save = useMutation({
    mutationFn: (optOut: boolean) =>
      apiRequest<Preference>("/api/v1/org/me", {
        method: "PATCH",
        body: JSON.stringify({ email_opt_out_noncritical: optOut }),
      }),
    onSuccess: (saved) => client.setQueryData(queryKey, saved),
  });
  if (!preference.data) return null; // the notifications themselves matter more
  const optOut = save.isPending ? save.variables : preference.data.email_opt_out_noncritical;
  return (
    <section
      aria-labelledby="email-reminders"
      className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="email-reminders" className="font-semibold">
        Email reminders
      </h2>
      <label className="mt-3 flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={!optOut}
          disabled={save.isPending}
          onChange={(e) => save.mutate(!e.target.checked)}
          className="mt-0.5 h-4 w-4 rounded border-slate-300"
        />
        Email me about items that expire in more than 30 days
      </label>
      <p className="mt-2 text-sm text-slate-600">
        You always get reminders in the last 30 days and when an item has expired.
      </p>
      {save.isError && (
        <p role="alert" className="mt-2 text-sm font-medium text-status-expired">
          Not saved. {save.error.message}
        </p>
      )}
    </section>
  );
}
