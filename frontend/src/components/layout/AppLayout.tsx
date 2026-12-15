import { NavLink, Outlet } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";

const NAV = [
  ["/dashboard", "Dashboard"],
  ["/items", "Items"],
  ["/calendar", "Calendar"],
  ["/notifications", "Notifications"],
  ["/locations", "Locations"],
  ["/team", "Team"],
  ["/import-export", "Import / Export"],
  ["/audit", "Audit log"],
  ["/settings", "Settings"],
] as const;

export function AppLayout() {
  const { role, signOut } = useAuth();
  return (
    <div className="min-h-screen md:flex">
      <a href="#main" className="sr-only focus:not-sr-only">
        Skip to content
      </a>
      <nav aria-label="Main" className="border-b p-4 md:w-56 md:border-b-0 md:border-r">
        <p className="mb-4 text-lg font-semibold">RenewTrack</p>
        <ul className="flex flex-wrap gap-2 md:flex-col">
          {NAV.map(([to, label]) => (
            <li key={to}>
              <NavLink
                to={to}
                className={({ isActive }) => (isActive ? "font-semibold underline" : "")}
              >
                {label}
              </NavLink>
            </li>
          ))}
        </ul>
        <div className="mt-6 text-sm">
          {role && <p className="text-gray-600">Signed in as {role}</p>}
          <button type="button" onClick={signOut} className="mt-1 underline">
            Sign out
          </button>
        </div>
      </nav>
      <main id="main" className="flex-1 p-6">
        <Outlet />
      </main>
    </div>
  );
}
