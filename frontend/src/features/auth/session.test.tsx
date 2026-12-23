import { useQuery } from "@tanstack/react-query";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getAccessToken, setAccessToken } from "@/api/client";
import { apiRequest } from "@/api/workspace";
import { renderPage } from "@/test/render";

import { changePassword } from "./api";
import { useAuth } from "./AuthProvider";
import { LoginPage } from "./LoginPage";
import { RequireAuth } from "./RequireAuth";

const tokenOf = (member: string, n: number) => `x.${btoa(JSON.stringify({ mid: member, n }))}.x`;
const OLD = tokenOf("sam", 1);
const NEW = tokenOf("sam", 2);

const json = (status: number, body: unknown = {}) =>
  new Response(status === 204 ? null : JSON.stringify(body), { status });
const sessionFor = (token: string) => () => json(200, { access_token: token, role: "staff" });

/** What the server answers; `accepted` is the token it takes. */
let accepted: string;
let refresh: () => Response | Promise<Response>;
const fetchMock = vi.fn((path: string, init?: RequestInit) => {
  if (path.endsWith("/auth/refresh")) return Promise.resolve().then(() => refresh());
  if (path.endsWith("/auth/logout")) return Promise.resolve(json(204));
  const sent = new Headers(init?.headers).get("Authorization");
  return Promise.resolve(sent === `Bearer ${accepted}` ? json(200, { ok: true }) : json(401));
});
const callsTo = (end: string) => fetchMock.mock.calls.filter(([path]) => path.endsWith(end));

beforeEach(() => {
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  accepted = NEW;
  refresh = sessionFor(NEW);
});
afterEach(() => {
  vi.unstubAllGlobals();
  setAccessToken(null);
});

describe("when an access token expires", () => {
  it("gets one new token for all waiting requests and repeats them", async () => {
    setAccessToken(OLD);
    const save = { method: "POST", body: JSON.stringify({ name: "Main" }) };
    const results = await Promise.all([
      apiRequest("/a"),
      apiRequest("/b"),
      apiRequest("/save", save),
    ]);
    expect(results).toEqual([{ ok: true }, { ok: true }, { ok: true }]);
    expect(callsTo("/auth/refresh")).toHaveLength(1);
    expect(callsTo("/save").map(([, init]) => init?.body)).toEqual([save.body, save.body]);
    expect(getAccessToken()).toBe(NEW);
  });

  it("gives up after one try if the new token is refused too", async () => {
    setAccessToken(OLD);
    accepted = "nothing";
    await expect(apiRequest("/a")).rejects.toMatchObject({ status: 401 });
    expect(callsTo("/a")).toHaveLength(2);
  });

  it("never repeats a request as someone who signed in in another tab", async () => {
    setAccessToken(OLD);
    accepted = tokenOf("olivia", 1);
    refresh = sessionFor(accepted);
    await expect(apiRequest("/save", { method: "POST" })).rejects.toMatchObject({ status: 401 });
    expect(callsTo("/save")).toHaveLength(1);
    expect(getAccessToken()).toBe(OLD);
  });

  it("stays signed out when the user signs out meanwhile", async () => {
    setAccessToken(OLD);
    refresh = () => {
      setAccessToken(null);
      return sessionFor(NEW)();
    };
    await expect(apiRequest("/a")).rejects.toMatchObject({ status: 401 });
    expect(getAccessToken()).toBeNull();
  });

  it("reports a server problem as such, so the user is not signed out", async () => {
    setAccessToken(OLD);
    refresh = () => json(503);
    await expect(apiRequest("/a")).rejects.toMatchObject({ status: 503 });
  });
});

describe("changing the password", () => {
  const payload = { current_password: "a", new_password: "b" };
  /** Like navigator.locks: one at a time, in order. */
  let last: Promise<unknown>;
  const request = vi.fn((_name: string, run: () => Promise<unknown>) => {
    const mine = last.then(run);
    last = mine.catch(() => undefined);
    return mine;
  });
  beforeEach(() => {
    last = Promise.resolve();
    request.mockClear();
    Object.defineProperty(navigator, "locks", { value: { request }, configurable: true });
  });
  afterEach(() => {
    Reflect.deleteProperty(navigator, "locks");
  });

  it("waits while another tab replaces the session cookie", async () => {
    setAccessToken(NEW);
    let finish = () => {};
    void request("renewtrack-session", () => new Promise<void>((done) => (finish = done)));
    const change = changePassword(payload).catch(() => undefined);
    await new Promise((done) => setTimeout(done, 10));
    expect(callsTo("/password/change")).toHaveLength(0);
    finish();
    await change;
    expect(callsTo("/password/change")).toHaveLength(1);
  });

  it("still works when the access token has expired", async () => {
    setAccessToken(OLD);
    await changePassword(payload).catch(() => undefined); // the stand-in server sends no session
    expect(callsTo("/auth/refresh")).toHaveLength(1);
    expect(callsTo("/password/change")).toHaveLength(2);
  });
});

describe("opening the app", () => {
  function Page() {
    const { signOut } = useAuth();
    const data = useQuery({ queryKey: ["a"], queryFn: () => apiRequest<{ ok: boolean }>("/a") });
    return <button onClick={signOut}>{data.data?.ok ? "Loaded" : "Empty"}</button>;
  }
  const open = () =>
    renderPage(
      <RequireAuth>
        <Page />
      </RequireAuth>,
      { path: "/items", signedIn: false, routes: [{ path: "/login", element: <LoginPage /> }] },
    );

  it("carries on with the browser's session, until the user signs out", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Loaded" }));
    expect(await screen.findByLabelText("Work email")).toBeInTheDocument();
    expect(callsTo("/auth/logout")).toHaveLength(1);
    expect(callsTo("/auth/refresh")).toHaveLength(1); // signing out must not sign in again
  });

  it("goes to sign-in, without a warning, when there is no session", async () => {
    refresh = () => json(401);
    open();
    expect(await screen.findByLabelText("Work email")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("offers to try again when the server can't be reached", async () => {
    refresh = () => json(503);
    open();
    const retry = await screen.findByRole("button", { name: "Try again" });
    refresh = sessionFor(NEW);
    fireEvent.click(retry);
    await waitFor(() => expect(screen.getByRole("button")).toHaveTextContent("Loaded"));
  });
});
