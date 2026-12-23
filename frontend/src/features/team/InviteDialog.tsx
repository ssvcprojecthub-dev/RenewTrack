import { useMutation } from "@tanstack/react-query";
import { useId, useState } from "react";

import { apiRequest, type Invite } from "@/api/workspace";
import { FormDialog } from "@/components/FormDialog";

import type { InvitableRole } from "./grantableRoles";
import { LocationChecklist, NO_LOCATION, useLocations } from "./LocationChecklist";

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
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<InvitableRole>("staff");
  const [chosen, setChosen] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  const locations = useLocations();

  // Admins see every location; everyone else sees only the ones they are given.
  const needsLocations = role !== "admin";
  const only = locations.data?.length === 1 ? locations.data[0] : undefined;
  const picked = only ? [only.id] : chosen;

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

  function onSubmit() {
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      return setError("Enter a valid email address.");
    }
    if (needsLocations && picked.length === 0) return setError(NO_LOCATION);
    setError(null);
    invite.mutate();
  }

  return (
    <FormDialog
      title="Invite someone"
      description={<>We&apos;ll email them a link to join. It works for 7 days.</>}
      error={error}
      busy={invite.isPending}
      submitLabel={invite.isPending ? "Sending…" : "Send invitation"}
      onClose={onClose}
      onSubmit={onSubmit}
    >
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
        <LocationChecklist chosen={picked} onChange={setChosen} disabled={only !== undefined} />
      )}
    </FormDialog>
  );
}
