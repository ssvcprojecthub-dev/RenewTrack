import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { apiRequest, type Invite, type Member } from "@/api/workspace";
import { PlusIcon, UsersIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { useAuth } from "@/features/auth/AuthProvider";
import { formatDate } from "@/lib/dates";

import { grantableRoles } from "./grantableRoles";
import { HandOverDialog } from "./HandOverDialog";
import { InviteDialog } from "./InviteDialog";
import { useLocations } from "./LocationChecklist";
import { MemberLocationsDialog } from "./MemberLocationsDialog";

// US-03, US-05
export function TeamPage() {
  const qc = useQueryClient();
  const { role } = useAuth();
  const [inviting, setInviting] = useState(false);
  const [assigning, setAssigning] = useState<Member | null>(null);
  const [handingOver, setHandingOver] = useState<Member | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const refreshInvites = () => void qc.invalidateQueries({ queryKey: ["org-invites"] });
  const reset = () => {
    setError(null);
    setNotice(null);
  };

  const members = useQuery({
    queryKey: ["org-members"],
    queryFn: () => apiRequest<Member[]>("/api/v1/org/members"),
  });
  const locations = useLocations();
  const invites = useQuery({
    queryKey: ["org-invites"],
    queryFn: () => apiRequest<Invite[]>("/api/v1/org/invites"),
    retry: false,
  });

  const revoke = useMutation({
    mutationFn: (id: string) => apiRequest<void>(`/api/v1/org/invites/${id}`, { method: "DELETE" }),
    onError: (err) => setError(err instanceof Error ? err.message : "Could not revoke."),
    onSettled: refreshInvites,
  });

  const resend = useMutation({
    mutationFn: (id: string) =>
      apiRequest<Invite>(`/api/v1/org/invites/${id}/resend`, { method: "POST" }),
    onSuccess: (inv) =>
      setNotice(`New invitation sent to ${inv.email}. The old link no longer works.`),
    onError: (err) => setError(err instanceof Error ? err.message : "Could not resend."),
    onSettled: refreshInvites,
  });

  const reactivate = useMutation({
    mutationFn: (m: Member) =>
      apiRequest<Member>(`/api/v1/org/members/${m.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "active" }),
      }),
    onSuccess: (_, m) => {
      setNotice(`${m.name} was reactivated and can sign in again.`);
      void qc.invalidateQueries({ queryKey: ["org-members"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not reactivate."),
  });

  function whereabouts(m: Member): string {
    if (m.role === "owner" || m.role === "admin") return "All locations";
    const names = (locations.data ?? []).filter((l) => m.location_ids.includes(l.id));
    if (names.length > 0) return names.map((l) => l.name).join(", ");
    return locations.data ? "No location, so they see no items" : "";
  }

  /** The API enforces the same rule. */
  const manages = (m: Member) => grantableRoles(role).some((r) => r === m.role);

  const open = (invites.data ?? []).filter((i) => !i.revoked_at && !i.accepted_at);

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-5xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-500">Workspace</p>
          <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
            Users &amp; Roles
          </h1>
          <p className="mt-1 text-slate-600">
            Manage team access across Owner, Admin, Manager, Staff and Viewer roles.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            reset();
            setInviting(true);
          }}
          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
        >
          <PlusIcon className="h-4 w-4" />
          Invite someone
        </button>
      </div>

      {error && (
        <p
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-status-expired"
        >
          {error}
        </p>
      )}
      {notice && (
        <p
          role="status"
          className="mt-4 rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-sm font-medium text-status-healthy"
        >
          {notice}
        </p>
      )}

      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 px-5 py-3.5">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <UsersIcon className="h-4 w-4 text-slate-500" />
            Members
          </h2>
        </div>
        {members.isPending ? (
          <p className="p-5 text-slate-600">Loading members…</p>
        ) : members.isError ? (
          <div className="p-5">
            <QueryError error={members.error} onRetry={() => void members.refetch()} />
          </div>
        ) : (
          <ul className="divide-y divide-slate-200">
            {members.data.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                <div className="min-w-0">
                  <p className="font-semibold text-slate-900">{m.name}</p>
                  <p className="break-all text-sm text-slate-600">{m.email}</p>
                  <p className="text-sm text-slate-600">{whereabouts(m)}</p>
                </div>
                <div className="flex flex-wrap items-center gap-3">
                  <span className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium capitalize text-slate-700">
                    {m.role}
                  </span>
                  <span
                    className={`rounded-md border px-2.5 py-0.5 text-xs font-medium capitalize ${
                      m.status === "active"
                        ? "border-green-200 bg-green-50 text-status-healthy"
                        : "border-slate-200 bg-slate-100 text-status-archived"
                    }`}
                  >
                    {m.status}
                  </span>
                  {m.role !== "admin" && m.status === "active" && manages(m) && (
                    <button
                      type="button"
                      aria-label={`Change locations for ${m.name}`}
                      onClick={() => {
                        reset();
                        setAssigning(m);
                      }}
                      className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      Locations
                    </button>
                  )}
                  {manages(m) && (
                    <button
                      type="button"
                      aria-label={
                        m.status === "active"
                          ? `Deactivate ${m.name}`
                          : `Reassign ${m.name}'s items`
                      }
                      onClick={() => {
                        reset();
                        setHandingOver(m);
                      }}
                      className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      {m.status === "active" ? "Deactivate" : "Reassign items"}
                    </button>
                  )}
                  {manages(m) && m.status !== "active" && (
                    <button
                      type="button"
                      aria-label={`Reactivate ${m.name}`}
                      disabled={reactivate.isPending}
                      onClick={() => {
                        reset();
                        reactivate.mutate(m);
                      }}
                      className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
                    >
                      Reactivate
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {invites.isError && (
        <div className="mt-6">
          <QueryError error={invites.error} onRetry={() => void invites.refetch()} />
        </div>
      )}
      {open.length > 0 && (
        <section
          aria-labelledby="pending-title"
          className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
        >
          <div className="border-b border-slate-200 px-5 py-3.5">
            <h2 id="pending-title" className="text-base font-semibold">
              Pending invitations
            </h2>
          </div>
          <ul className="divide-y divide-slate-200">
            {open.map((inv) => {
              const expired = new Date(inv.expires_at) <= new Date();
              const busy = resend.isPending || revoke.isPending;
              return (
                <li key={inv.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                  <div className="min-w-0">
                    <p className="break-all font-medium text-slate-900">{inv.email}</p>
                    <p className="text-sm text-slate-600">
                      <span className="capitalize">{inv.role}</span>
                      {" · "}
                      <span className={expired ? "font-medium text-status-expired" : undefined}>
                        {expired ? "Expired" : "Expires"} {formatDate(inv.expires_at)}
                      </span>
                    </p>
                  </div>
                  <div className="flex gap-2">
                    {grantableRoles(role).some((r) => r === inv.role) && (
                      <button
                        type="button"
                        disabled={busy}
                        aria-label={`Resend invitation to ${inv.email}`}
                        onClick={() => {
                          reset();
                          resend.mutate(inv.id);
                        }}
                        className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
                      >
                        Resend
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={busy}
                      aria-label={`Revoke invitation to ${inv.email}`}
                      onClick={() => {
                        reset();
                        revoke.mutate(inv.id);
                      }}
                      className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-red-50 hover:text-status-expired disabled:opacity-60"
                    >
                      Revoke
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {assigning && (
        <MemberLocationsDialog
          member={assigning}
          onClose={() => setAssigning(null)}
          onSaved={() => {
            setNotice(`Locations for ${assigning.name} were saved.`);
            setAssigning(null);
            void qc.invalidateQueries({ queryKey: ["org-members"] });
          }}
        />
      )}
      {handingOver && (
        <HandOverDialog
          member={handingOver}
          members={members.data ?? []}
          onClose={() => setHandingOver(null)}
          onDone={(done) => {
            setNotice(done);
            setHandingOver(null);
            // The responsible person also shows in items and the dashboard.
            void qc.invalidateQueries();
          }}
        />
      )}
      {inviting && (
        <InviteDialog
          roles={grantableRoles(role)}
          onClose={() => setInviting(false)}
          onInvited={(inv) => {
            setInviting(false);
            setNotice(`Invitation sent to ${inv.email}.`);
            refreshInvites();
          }}
        />
      )}
    </section>
  );
}
