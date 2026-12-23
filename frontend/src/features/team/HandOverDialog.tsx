import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { apiRequest, type Member, type MemberItems } from "@/api/workspace";
import { FormDialog } from "@/components/FormDialog";
import { QueryError } from "@/components/QueryError";

const items = (n: number) => (n === 1 ? "1 item" : `${n} items`);

/** Who could look after items at this location. The API enforces the same rule. */
function candidates(members: Member[], leaving: Member, locationId: string): Member[] {
  return members.filter(
    (m) =>
      m.id !== leaving.id &&
      m.status === "active" &&
      (m.role === "owner" ||
        m.role === "admin" ||
        (m.role !== "viewer" && m.location_ids.includes(locationId))),
  );
}

/** Deactivate an active member, and hand over their items now or later (US-05, RT-172). */
export function HandOverDialog({
  member,
  members,
  onClose,
  onDone,
}: {
  member: Member;
  members: Member[];
  onClose: () => void;
  onDone: (notice: string) => void;
}) {
  const deactivating = member.status === "active";
  const [chosen, setChosen] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  const load = useQuery({
    queryKey: ["member-items", member.id],
    queryFn: () => apiRequest<MemberItems[]>(`/api/v1/org/members/${member.id}/items`),
    gcTime: 0, // counts must be current each time this opens
  });
  const assignments = Object.entries(chosen)
    .filter(([, memberId]) => memberId)
    .map(([location_id, member_id]) => ({ location_id, member_id }));

  const save = useMutation({
    mutationFn: async () => {
      let moved = 0;
      if (assignments.length > 0) {
        const r = await apiRequest<{ reassigned: number }>(
          `/api/v1/org/members/${member.id}/reassign`,
          { method: "POST", body: JSON.stringify({ assignments }) },
        );
        moved = r.reassigned;
      }
      if (deactivating) {
        await apiRequest<Member>(`/api/v1/org/members/${member.id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: "deactivated" }),
        });
      }
      return moved;
    },
    onSuccess: (moved) => {
      const reassigned = `${items(moved)} reassigned.`;
      if (!deactivating) return onDone(reassigned);
      onDone(`${member.name} was deactivated.${moved > 0 ? ` ${reassigned}` : ""}`);
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not save."),
  });

  const nothingToMove = !deactivating && load.data?.length === 0;
  return (
    <FormDialog
      title={deactivating ? `Deactivate ${member.name}?` : `Reassign ${member.name}'s items`}
      description={
        deactivating &&
        "They are signed out at once and can't sign in until you reactivate them. Their items and history are kept."
      }
      error={error}
      busy={save.isPending || load.isPending || nothingToMove}
      submitLabel={save.isPending ? "Saving…" : deactivating ? "Deactivate" : "Reassign"}
      onClose={onClose}
      onSubmit={() => {
        if (!deactivating && assignments.length === 0) {
          return setError("Choose who takes over the items.");
        }
        setError(null);
        save.mutate();
      }}
    >
      {load.isPending ? (
        <p className="text-sm text-slate-600">Checking their items…</p>
      ) : load.isError ? (
        <QueryError error={load.error} onRetry={() => void load.refetch()} />
      ) : load.data.length === 0 ? (
        <p className="text-sm text-slate-600">They aren&apos;t responsible for any active items.</p>
      ) : (
        <fieldset className="space-y-3">
          <legend className="text-sm font-medium text-slate-900">
            Who takes over their items?
          </legend>
          {load.data.map((row) => (
            <div key={row.location_id}>
              <label
                htmlFor={`${id}-${row.location_id}`}
                className="block break-words text-sm text-slate-700"
              >
                {row.location_name} ({items(row.items)})
              </label>
              <select
                id={`${id}-${row.location_id}`}
                value={chosen[row.location_id] ?? ""}
                onChange={(e) => setChosen({ ...chosen, [row.location_id]: e.target.value })}
                className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand-600"
              >
                <option value="">Leave with {member.name} for now</option>
                {candidates(members, member, row.location_id).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name} ({m.email})
                  </option>
                ))}
              </select>
            </div>
          ))}
        </fieldset>
      )}
    </FormDialog>
  );
}
