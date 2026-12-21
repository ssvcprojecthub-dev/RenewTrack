import clsx from "clsx";
import type { ComponentType, SVGProps } from "react";
import { Link } from "react-router-dom";

import {
  CalendarIcon,
  LayersIcon,
  PlusIcon,
  SlidersIcon,
  UploadIcon,
  UsersIcon,
} from "@/components/icons";
import { useAuth } from "@/features/auth/AuthProvider";
import { can, PAGE_NEEDS, type GuardedPath } from "@/features/auth/permissions";

type Action = {
  to: GuardedPath;
  title: string;
  body: string;
  Icon: ComponentType<SVGProps<SVGSVGElement>>;
  tone: string;
};

const ACTIONS: readonly Action[] = [
  {
    to: "/items/new",
    title: "Add a new item",
    body: "Track a licence, permit or certificate",
    Icon: PlusIcon,
    tone: "bg-blue-50 text-brand-600",
  },
  {
    to: "/onboarding",
    title: "Apply a template",
    body: "Add your industry's common compliance items",
    Icon: LayersIcon,
    tone: "bg-violet-50 text-violet-700",
  },
  {
    to: "/import-export",
    title: "Import from CSV",
    body: "Bring in up to 500 items at once",
    Icon: UploadIcon,
    tone: "bg-green-50 text-status-healthy",
  },
  {
    to: "/team",
    title: "Manage your team",
    body: "Invite people and set their roles",
    Icon: UsersIcon,
    tone: "bg-sky-50 text-sky-700",
  },
  {
    to: "/settings",
    title: "Organization settings",
    body: "Name and reminder schedule",
    Icon: SlidersIcon,
    tone: "bg-slate-100 text-slate-700",
  },
  {
    to: "/calendar",
    title: "View calendar",
    body: "See upcoming expiries by month",
    Icon: CalendarIcon,
    tone: "bg-amber-50 text-status-exp30",
  },
];

export function QuickActions() {
  const { role } = useAuth();
  const actions = ACTIONS.filter((a) => can(role, PAGE_NEEDS[a.to]));
  return (
    <section
      aria-labelledby="quick-title"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="quick-title" className="text-lg font-semibold">
        Quick actions
      </h2>
      <p className="text-sm text-slate-500">Common tasks to keep your business compliant</p>
      <ul className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {actions.map(({ to, title, body, Icon, tone }) => (
          <li key={to}>
            <Link
              to={to}
              className="flex h-full items-start gap-3 rounded-lg border border-slate-200 p-3 hover:border-brand-600 hover:bg-brand-50/40"
            >
              <span className={clsx("grid h-9 w-9 shrink-0 place-items-center rounded-lg", tone)}>
                <Icon className="h-5 w-5" />
              </span>
              <span>
                <span className="block font-semibold text-slate-900">{title}</span>
                <span className="block text-sm text-slate-600">{body}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
