import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes, type InitialEntry } from "react-router-dom";

import { AuthProvider, type Role } from "@/features/auth/AuthProvider";

type Options = {
  /** Starting URL, or a location with navigation state. */
  path?: InitialEntry;
  role?: Role;
  signedIn?: boolean;
  routePath?: string;
  /** Extra routes, e.g. where the page navigates to. */
  routes?: { path: string; element: ReactElement }[];
};

/** Render a page, signed in by default, with a fresh query cache and a router at `path`. */
export function renderPage(
  ui: ReactElement,
  { path = "/", role = "owner", signedIn = true, routePath = "*", routes = [] }: Options = {},
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider initialState={signedIn ? { token: "test-token", role } : undefined}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            {routes.map((r) => (
              <Route key={r.path} path={r.path} element={r.element} />
            ))}
            <Route path={routePath} element={ui} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}
