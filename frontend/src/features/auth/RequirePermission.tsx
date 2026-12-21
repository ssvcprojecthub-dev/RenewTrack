import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { LockIcon } from "@/components/icons";

import { useAuth } from "./AuthProvider";
import { can, PAGE_NEEDS, type GuardedPath } from "./permissions";

/** Shows a page only to roles that may use it. The API checks again on every request. */
export function RequirePermission({ page, children }: { page: GuardedPath; children: ReactNode }) {
  const { role } = useAuth();
  return can(role, PAGE_NEEDS[page]) ? <>{children}</> : <NoAccess />;
}

export function NoAccess() {
  return (
    <section
      aria-labelledby="page-title"
      className="mx-auto max-w-lg rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm"
    >
      <LockIcon className="mx-auto h-10 w-10 text-slate-400" />
      <h1 id="page-title" className="mt-3 text-xl font-semibold">
        You don&apos;t have access to this page
      </h1>
      <p className="mt-1 text-slate-600">
        Your role doesn&apos;t include it. Ask your organization&apos;s owner if you need it.
      </p>
      <Link
        to="/dashboard"
        className="mt-5 inline-block rounded-lg bg-brand-600 px-4 py-2.5 font-semibold text-white hover:bg-brand-700"
      >
        Go to dashboard
      </Link>
    </section>
  );
}
