import { useId, useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { useAuth, type Role } from "./AuthProvider";
import { DEV_TOKEN, DEV_TOKEN_EMPTY } from "./devSession";

const ROLES: readonly Role[] = ["owner", "admin", "manager", "staff", "viewer"];

/**
 * DEV ONLY: sign in with a fake token and role while US-02 (login) is not built.
 * Screens then read typed fixtures instead of the API. Rendered only when import.meta.env.DEV.
 */
export function DevSignIn() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [role, setRole] = useState<Role>("owner");
  const [empty, setEmpty] = useState(false);
  const roleId = useId();
  const emptyId = useId();

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    signIn(empty ? DEV_TOKEN_EMPTY : DEV_TOKEN, role);
    const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
    navigate(from && from !== "/login" ? from : "/dashboard", { replace: true });
  }

  return (
    <form
      onSubmit={onSubmit}
      aria-labelledby={`${roleId}-title`}
      className="mt-4 rounded-lg border border-dashed border-amber-500 bg-amber-50 p-4"
    >
      <h2 id={`${roleId}-title`} className="font-semibold">
        Developer sign-in
      </h2>
      <p className="mt-1 text-sm text-gray-700">
        Local development only. Uses sample data instead of the API.
      </p>
      <label htmlFor={roleId} className="mt-3 block text-sm font-medium">
        Role
      </label>
      <select
        id={roleId}
        value={role}
        onChange={(e) => setRole(e.target.value as Role)}
        className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
      >
        {ROLES.map((r) => (
          <option key={r} value={r}>
            {r}
          </option>
        ))}
      </select>
      <div className="mt-3 flex items-center gap-2">
        <input
          id={emptyId}
          type="checkbox"
          checked={empty}
          onChange={(e) => setEmpty(e.target.checked)}
        />
        <label htmlFor={emptyId} className="text-sm">
          Empty organization (no items)
        </label>
      </div>
      <button
        type="submit"
        className="mt-4 w-full rounded-lg bg-brand-600 px-4 py-2.5 font-semibold text-white hover:bg-brand-700"
      >
        Sign in as {role}
      </button>
    </form>
  );
}
