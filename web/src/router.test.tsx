import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Link, navigate, useLocation } from "./router";

function Where() {
  const { path, search } = useLocation();
  return <p data-testid="where">{path}|{search.get("run") ?? ""}</p>;
}

afterEach(() => { window.history.replaceState(null, "", "/"); });

describe("router", () => {
  it("navigates without a reload and exposes path and query", () => {
    render(<Where />);
    act(() => navigate("/app/lab?run=run_x"));
    expect(screen.getByTestId("where").textContent).toBe("/app/lab|run_x");
  });

  it("Link navigates on a plain click but leaves modifier clicks to the browser", () => {
    render(<><Where /><Link to="/app">open</Link></>);
    const link = screen.getByRole("link", { name: "open" });
    expect(fireEvent.click(link, { metaKey: true })).toBe(true); // not prevented: new tab
    expect(screen.getByTestId("where").textContent).toBe("/|");
    act(() => { fireEvent.click(link); });
    expect(screen.getByTestId("where").textContent).toBe("/app|");
  });

  it("follows the browser's back button", () => {
    render(<Where />);
    act(() => navigate("/app/overview"));
    act(() => { window.history.replaceState(null, "", "/"); window.dispatchEvent(new PopStateEvent("popstate")); });
    expect(screen.getByTestId("where").textContent).toBe("/|");
  });
});
