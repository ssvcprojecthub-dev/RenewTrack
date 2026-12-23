import clsx from "clsx";
import { useEffect, useRef, useState, type ComponentType, type SVGProps } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";

import {
  BellIcon,
  CalendarIcon,
  CloseIcon,
  HomeIcon,
  ListIcon,
  LogOutIcon,
  MenuIcon,
  PinIcon,
  PlusIcon,
  ShieldIcon,
  SlidersIcon,
  SwapIcon,
  UsersIcon,
} from "@/components/icons";
import { Logo } from "@/components/Logo";
import { useAuth, type Role } from "@/features/auth/AuthProvider";
import { can, PAGE_NEEDS, type GuardedPath } from "@/features/auth/permissions";
import { useMe } from "@/features/auth/useMe";

type NavItem = { to: GuardedPath; label: string; Icon: ComponentType<SVGProps<SVGSVGElement>> };

const NAV: readonly NavItem[] = [
  { to: "/dashboard", label: "Dashboard", Icon: HomeIcon },
  { to: "/items", label: "Items", Icon: ListIcon },
  { to: "/calendar", label: "Calendar", Icon: CalendarIcon },
  { to: "/notifications", label: "Notifications", Icon: BellIcon },
  { to: "/locations", label: "Locations", Icon: PinIcon },
  { to: "/team", label: "Users & Roles", Icon: UsersIcon },
  { to: "/import-export", label: "Import / Export", Icon: SwapIcon },
  { to: "/audit", label: "Audit log", Icon: ShieldIcon },
  { to: "/settings", label: "Settings", Icon: SlidersIcon },
];

const ROLE_LABEL: Record<Role, string> = {
  owner: "Owner",
  admin: "Admin",
  manager: "Manager",
  staff: "Staff",
  viewer: "Viewer",
};

export function AppLayout() {
  const { role, signOut, updateRole } = useAuth();
  const me = useMe().data;
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();

  // The server decides the role; follow it if an admin changed it since sign-in.
  const serverRole = me?.role as Role | undefined;
  useEffect(() => {
    if (serverRole && serverRole !== role) updateRole(serverRole);
  }, [serverRole, role, updateRole]);

  // On every route change: close the mobile menu and start the new page at the top.
  useEffect(() => {
    setMenuOpen(false);
    window.scrollTo(0, 0);
  }, [location.pathname]);

  return (
    <div className="min-h-screen md:flex">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2"
      >
        Skip to content
      </a>

      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col bg-brand-900 text-slate-200 md:sticky md:top-0 md:flex md:h-screen">
        <Brand dark />
        <nav aria-label="Main" className="mt-4 flex-1 overflow-y-auto px-3">
          <NavList />
        </nav>
        <div className="m-3 rounded-xl bg-brand-800 p-4 text-center">
          <CalendarIcon className="mx-auto h-8 w-8 text-brand-100" />
          <p className="mt-2 text-sm font-semibold text-white">
            Stay compliant,
            <br />
            never miss a renewal
          </p>
          <p className="mt-1 text-xs text-slate-300">
            Licences, permits and contracts, tracked in one place.
          </p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur md:px-8">
          <button
            type="button"
            className="-ml-1 rounded-md p-2 text-slate-700 hover:bg-slate-100 md:hidden"
            aria-label="Open menu"
            aria-expanded={menuOpen}
            aria-controls="mobile-menu"
            onClick={() => setMenuOpen(true)}
          >
            <MenuIcon />
          </button>
          <div className="md:hidden">
            <Brand compact />
          </div>
          <div className="ml-auto flex items-center gap-2 sm:gap-4">
            <Link
              to="/notifications"
              className="rounded-full p-2 text-slate-600 hover:bg-slate-100"
              aria-label="Notifications"
            >
              <BellIcon />
            </Link>
            <div className="flex items-center gap-3 border-l border-slate-200 pl-3 sm:pl-4">
              <Link
                to="/account"
                className="flex items-center gap-3 rounded-lg px-2 py-1 hover:bg-slate-100"
                aria-label="Account and password settings"
                title="Account & password"
              >
                <span
                  aria-hidden="true"
                  className="grid h-9 w-9 place-items-center rounded-full bg-brand-600 text-sm font-semibold text-white"
                >
                  {(me?.name ?? (role ? ROLE_LABEL[role] : "?")).slice(0, 2).toUpperCase()}
                </span>
                <div className="hidden text-sm leading-tight sm:block">
                  <p className="max-w-[12rem] truncate font-semibold">{me?.name ?? "Signed in"}</p>
                  <p className="text-slate-500">{role ? ROLE_LABEL[role] : ""}</p>
                </div>
              </Link>
              <button
                type="button"
                onClick={signOut}
                className="rounded-md p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                aria-label="Sign out"
                title="Sign out"
              >
                <LogOutIcon />
              </button>
            </div>
          </div>
        </header>

        <main id="main" className="flex-1 px-4 pb-28 pt-6 md:px-8 md:pb-10">
          <Outlet />
        </main>
      </div>

      <MobileMenu open={menuOpen} onClose={() => setMenuOpen(false)} />
      <BottomBar canWrite={can(role, "items.write")} onMore={() => setMenuOpen(true)} />
    </div>
  );
}

function Brand({ dark = false, compact = false }: { dark?: boolean; compact?: boolean }) {
  return (
    <Link
      to="/dashboard"
      className={clsx("block", !compact && "px-5 pt-6")}
      aria-label="RenewTrack home"
    >
      <Logo variant={dark ? "white" : "color"} tagline={!compact} size={compact ? "sm" : "md"} />
    </Link>
  );
}

function NavList({ light = false }: { light?: boolean }) {
  const { role } = useAuth();
  return (
    <ul className="space-y-1">
      {NAV.filter(({ to }) => can(role, PAGE_NEEDS[to])).map(({ to, label, Icon }) => (
        <li key={to}>
          <NavLink
            to={to}
            className={({ isActive }) =>
              clsx(
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium",
                light
                  ? isActive
                    ? "bg-brand-50 text-brand-700"
                    : "text-slate-700 hover:bg-slate-100"
                  : isActive
                    ? "bg-brand-800 text-white shadow-inner"
                    : "text-slate-300 hover:bg-brand-800/60 hover:text-white",
              )
            }
          >
            <Icon className="h-5 w-5 shrink-0" />
            {label}
          </NavLink>
        </li>
      ))}
    </ul>
  );
}

function MobileMenu({ open, onClose }: { open: boolean; onClose: () => void }) {
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 md:hidden">
      <button
        type="button"
        tabIndex={-1}
        aria-hidden="true"
        className="absolute inset-0 bg-slate-900/40"
        onClick={onClose}
      />
      <div
        id="mobile-menu"
        role="dialog"
        aria-modal="true"
        aria-label="Menu"
        className="absolute inset-y-0 left-0 flex w-72 max-w-[85%] flex-col bg-white p-4 shadow-xl"
      >
        <div className="flex items-center justify-between">
          <Brand compact />
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            className="rounded-md p-2 text-slate-600 hover:bg-slate-100"
            aria-label="Close menu"
          >
            <CloseIcon />
          </button>
        </div>
        <nav aria-label="Main" className="mt-6 overflow-y-auto">
          <NavList light />
        </nav>
      </div>
    </div>
  );
}

function BottomBar({ canWrite, onMore }: { canWrite: boolean; onMore: () => void }) {
  const tab = ({ isActive }: { isActive: boolean }) =>
    clsx(
      "flex flex-col items-center gap-0.5 px-2 py-1 text-xs font-medium",
      isActive ? "text-brand-600" : "text-slate-500",
    );
  return (
    <nav
      aria-label="Quick"
      className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      <ul className="mx-auto flex max-w-md items-center justify-around py-2">
        <li>
          <NavLink to="/dashboard" className={tab}>
            <HomeIcon />
            Dashboard
          </NavLink>
        </li>
        <li>
          <NavLink to="/items" end className={tab}>
            <ListIcon />
            Items
          </NavLink>
        </li>
        {canWrite && (
          <li>
            <Link
              to="/items/new"
              className="grid h-12 w-12 place-items-center rounded-full bg-brand-600 text-white shadow-lg hover:bg-brand-700"
              aria-label="Add item"
            >
              <PlusIcon className="h-6 w-6" />
            </Link>
          </li>
        )}
        <li>
          <NavLink to="/calendar" className={tab}>
            <CalendarIcon />
            Calendar
          </NavLink>
        </li>
        <li>
          <button
            type="button"
            onClick={onMore}
            className="flex flex-col items-center gap-0.5 px-2 py-1 text-xs font-medium text-slate-500"
          >
            <MenuIcon />
            More
          </button>
        </li>
      </ul>
    </nav>
  );
}
