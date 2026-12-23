import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { apiRequest, type Invite, type LocationItem } from "@/api/workspace";
import { QueryError } from "@/components/QueryError";

import type { InvitableRole } from "./grantableRoles";

const ROLE_HELP: Record<InvitableRole, string> = {
  admin: "Manages the team, locations and every item.",
  manager: "Manages all items at their locations.",
  staff: "Sees items at their locations and updates the ones they are responsible for.",
  viewer: "Can only look at items at their locations.",
};

// US-03 (RT-158)
export function InviteDialog({
  roles,
  onClose,
  onInvited,
}: {
  roles: readonly InvitableRole[];
  onClose: () => void;
  onInvited: (invite: Invite) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<InvitableRole>("staff");
  const [chosen, setChosen] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const id = useId();

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal(); // traps focus, and gives it back when closed
    return () => dialog?.close();
  }, []);

  const locations = useQuery({
    queryKey: ["locations"],
    queryFn: () => apiRequest<LocationItem[]>("/api/v1/locations"),
  });
  // Admins see every location; everyone else sees only the ones they are given.
  const needsLocations = role !== "admin";
  const picked = locations.data?.length === 1 ? locations.data.map((l) => l.id) : chosen;

  const invite = useMutation({
    mutationFn: () =>
      apiRequest<Invite>("/api/v1/org/invites", {
        method: "POST",
        body: JSON.stringify({
          email: email.trim(),
          role,
          location_ids: needsLocations ? picked : [],
        }),
      }),
    onSuccess: onInvited,
    onError: (err) =>
      setError(err instanceof Error ? err.message : "Could not send the invitation."),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      return setError("Enter a valid email address.");
    }
    if (needsLocations && picked.length === 0) {
      return setError("Choose at least one location. Without one, they would see no items.");
    }
    setError(null);
    invite.mutate();
  }

  return (
    <dialog
      ref={ref}
      aria-labelledby={`${id}-title`}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="w-[calc(100%-2rem)] max-w-md rounded-2xl p-0 shadow-xl backdrop:bg-slate-900/50"
    >
      <form noValidate onSubmit={onSubmit} className="space-y-4 p-6">
        <div>
          <h2 id={`${id}-title`} className="text-xl font-semibold text-slate-900">
            Invite someone
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            We&apos;ll email them a link to join. It works for 7 days.
          </p>
        </div>
        {error && (
          <p
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-medium text-status-expired"
          >
            {error}
          </p>
        )}
        <div>
          <label htmlFor={`${id}-email`} className="block text-sm font-medium text-slate-700">
            Email
          </label>
          <input
            id={`${id}-email`}
            type="email"
            autoComplete="off"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="teammate@company.com"
            className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-600"
          />
        </div>
        <div>
          <label htmlFor={`${id}-role`} className="block text-sm font-medium text-slate-700">
            Role
          </label>
          <select
            id={`${id}-role`}
            value={role}
            onChange={(e) => setRole(e.target.value as InvitableRole)}
            aria-describedby={`${id}-help`}
            className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm capitalize focus:border-brand-600"
          >
            {roles.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
          <p id={`${id}-help`} className="mt-1 text-xs text-slate-600">
            {ROLE_HELP[role]}
          </p>
        </div>
        {needsLocations && (
          <fieldset>
            <legend className="text-sm font-medium text-slate-700">Locations</legend>
            {locations.isPending ? (
              <p className="mt-1 text-sm text-slate-600">Loading locations…</p>
            ) : locations.isError ? (
              <QueryError error={locations.error} onRetry={() => void locations.refetch()} />
            ) : locations.data.length === 0 ? (
              <p className="mt-1 text-sm text-slate-600">
                Add a location first, then invite people to it.
              </p>
            ) : (
              <div className="mt-1.5 max-h-40 space-y-1 overflow-y-auto">
                {locations.data.map((l) => (
                  <label key={l.id} className="flex items-center gap-2 py-1 text-sm">
                    <input
                      type="checkbox"
                      checked={picked.includes(l.id)}
                      disabled={locations.data.length === 1}
                      onChange={(e) =>
                        setChosen((prev) =>
                          e.target.checked ? [...prev, l.id] : prev.filter((x) => x !== l.id),
                        )
                      }
                      className="h-4 w-4"
                    />
                    {l.name}
                  </label>
                ))}
              </div>
            )}
          </fieldset>
        )}
        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={invite.isPending}
            className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
          >
            {invite.isPending ? "Sending…" : "Send invitation"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
