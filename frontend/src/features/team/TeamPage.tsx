import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { apiRequest, type Invite, type Member } from "@/api/workspace";
import { PlusIcon, UsersIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";

const ROLES = ["admin", "manager", "staff", "viewer"] as const;

// US-03, US-05
export function TeamPage() {
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<(typeof ROLES)[number]>("staff");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const emailId = useId();
  const roleId = useId();

  const members = useQuery({
    queryKey: ["org-members"],
    queryFn: () => apiRequest<Member[]>("/api/v1/org/members"),
  });
  const invites = useQuery({
    queryKey: ["org-invites"],
    queryFn: () => apiRequest<Invite[]>("/api/v1/org/invites"),
    retry: false,
  });

  const invite = useMutation({
    mutationFn: () =>
      apiRequest<Invite>("/api/v1/org/invites", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), role }),
      }),
    onSuccess: (inv) => {
      setEmail("");
      setError(null);
      setNotice(`Invitation created for ${inv.email} (${inv.role}).`);
      void qc.invalidateQueries({ queryKey: ["org-invites"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not send invite."),
  });

  const revoke = useMutation({
    mutationFn: (id: string) => apiRequest<void>(`/api/v1/org/invites/${id}`, { method: "DELETE" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["org-invites"] }),
  });

  const toggleStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "active" | "deactivated" }) =>
      apiRequest<Member>(`/api/v1/org/members/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["org-members"] }),
    onError: (err) => setError(err instanceof Error ? err.message : "Could not update member."),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    if (!email.trim()) {
      setError("Enter a valid email address.");
      return;
    }
    invite.mutate();
  }

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-5xl">
      <p className="text-sm font-medium text-slate-500">Workspace</p>
      <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
        Users &amp; Roles
      </h1>
      <p className="mt-1 text-slate-600">
        Manage team access across Owner, Admin, Manager, Staff and Viewer roles.
      </p>

      <form
        onSubmit={onSubmit}
        className="mt-6 grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-[1fr_11rem_auto] sm:items-end"
      >
        <div>
          <label htmlFor={emailId} className="block text-sm font-medium text-slate-700">
            Invite email
          </label>
          <input
            id={emailId}
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="teammate@company.com"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-600"
          />
        </div>
        <div>
          <label htmlFor={roleId} className="block text-sm font-medium text-slate-700">
            Role
          </label>
          <select
            id={roleId}
            value={role}
            onChange={(e) => setRole(e.target.value as (typeof ROLES)[number])}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand-600"
          >
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>
        <button
          type="submit"
          disabled={invite.isPending}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
        >
          <PlusIcon className="h-4 w-4" />
          Invite
        </button>
      </form>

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
                <div>
                  <p className="font-semibold text-slate-900">{m.name}</p>
                  <p className="text-sm text-slate-600">{m.email}</p>
                </div>
                <div className="flex items-center gap-3">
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
                  {m.role !== "owner" && (
                    <button
                      type="button"
                      onClick={() =>
                        toggleStatus.mutate({
                          id: m.id,
                          status: m.status === "active" ? "deactivated" : "active",
                        })
                      }
                      className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      {m.status === "active" ? "Deactivate" : "Reactivate"}
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {invites.data && invites.data.filter((i) => !i.revoked_at && !i.accepted_at).length > 0 && (
        <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-200 px-5 py-3.5">
            <h2 className="text-base font-semibold">Pending invitations</h2>
          </div>
          <ul className="divide-y divide-slate-200">
            {invites.data
              .filter((i) => !i.revoked_at && !i.accepted_at)
              .map((inv) => (
                <li key={inv.id} className="flex items-center justify-between gap-3 p-4">
                  <div>
                    <p className="font-medium text-slate-900">{inv.email}</p>
                    <p className="text-xs text-slate-500 capitalize">Role: {inv.role}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => revoke.mutate(inv.id)}
                    className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-red-50 hover:text-status-expired"
                  >
                    Revoke
                  </button>
                </li>
              ))}
          </ul>
        </div>
      )}
    </section>
  );
}
