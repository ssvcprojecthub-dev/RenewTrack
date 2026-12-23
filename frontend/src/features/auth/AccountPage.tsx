import { ChangePasswordCard } from "./ChangePasswordCard";
import { useMe } from "./useMe";

const ROLE_LABEL: Record<string, string> = {
  owner: "Owner",
  admin: "Admin",
  manager: "Manager",
  staff: "Staff",
  viewer: "Viewer",
};

/** Personal account and password security page accessible to every signed-in role. */
export function AccountPage() {
  const me = useMe().data;

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-3xl space-y-6">
      <div>
        <p className="text-sm font-medium text-slate-500">Security &amp; profile</p>
        <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
          Account &amp; Password
        </h1>
      </div>

      {me && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Your profile</h2>
          <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Name</dt>
              <dd className="mt-1 font-medium text-slate-900">{me.name}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                Organization
              </dt>
              <dd className="mt-1 font-medium text-slate-900">{me.organization_name}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Role</dt>
              <dd className="mt-1 font-medium text-slate-900">{ROLE_LABEL[me.role] ?? me.role}</dd>
            </div>
          </dl>
        </div>
      )}

      <ChangePasswordCard />
    </section>
  );
}
