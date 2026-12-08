import { render, screen } from "@testing-library/react";

import { StatusBadge } from "./StatusBadge";

it("always renders a text label, not colour alone", () => {
  render(<StatusBadge status="expired" />);
  expect(screen.getByText("Expired")).toBeInTheDocument();
});
