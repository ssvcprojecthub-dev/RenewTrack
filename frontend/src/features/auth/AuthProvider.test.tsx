import { useMutation, useQuery } from "@tanstack/react-query";
import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { getAccessToken } from "@/api/client";
import { ApiRequestError } from "@/api/errors";
import { renderPage } from "@/test/render";

import { LoginPage } from "./LoginPage";
import { RequireAuth } from "./RequireAuth";

const fail = (status: number) => () =>
  Promise.reject(new ApiRequestError("Refused", status, "TEST"));

function Page({ load = 200, save = 200 }: { load?: number; save?: number }) {
  const query = useQuery({
    queryKey: ["page"],
    queryFn: load === 200 ? () => Promise.resolve("ok") : fail(load),
  });
  const mutation = useMutation({ mutationFn: fail(save) });
  return (
    <>
      <p>{query.isError ? "Could not load" : "The page"}</p>
      <button onClick={() => mutation.mutate()}>Save</button>
    </>
  );
}

const show = (page: JSX.Element) =>
  renderPage(<RequireAuth>{page}</RequireAuth>, {
    path: "/items",
    routes: [{ path: "/login", element: <LoginPage /> }],
  });

describe("an ended session", () => {
  it("goes to sign-in and says why when loading data is refused", async () => {
    show(<Page load={401} />);
    expect(await screen.findByLabelText("Work email")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Your session has ended");
    expect(getAccessToken()).toBeNull();
  });

  it("does the same when saving is refused", async () => {
    show(<Page save={401} />);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByLabelText("Work email")).toBeInTheDocument();
  });

  it("keeps people signed in after any other error", async () => {
    show(<Page load={403} />);
    expect(await screen.findByText("Could not load")).toBeInTheDocument();
    expect(screen.queryByLabelText("Work email")).not.toBeInTheDocument();
    expect(getAccessToken()).toBe("test-token");
  });
});
