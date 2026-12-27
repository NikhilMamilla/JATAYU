import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { Header } from "./Header";

const auth = vi.hoisted(() => ({ session: null as unknown, logout: vi.fn(() => Promise.resolve()) }));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => auth }));

function show(role: string, path = "/desk") {
  auth.session = { token: crypto.randomUUID(), user: { user_id: "U", username: `${role}1`, role } };
  return render(<MemoryRouter initialEntries={[path]}><Header /></MemoryRouter>);
}
const links = () => screen.getAllByRole("link").slice(1).map((a) => a.textContent);
beforeEach(() => { auth.logout.mockClear(); });

describe("the bar at the top", () => {
  it("shows each role the same links as before", () => {
    const all = ["Desk", "Cases", "Sanctions", "Try to fool us", "How it works", "Audit trail"];
    for (const role of ["admin", "officer"]) { const view = show(role); expect(links()).toEqual(all); view.unmount(); }
    show("analyst");
    expect(links()).toEqual(["Desk", "Cases", "Sanctions", "How it works"]);
  });
  it("marks the open page, also inside a case", () => {
    show("officer", "/cases/CASE-1/steps");
    expect(screen.getByRole("link", { name: "Cases" }).getAttribute("aria-current")).toBe("page");
  });
  it("marks Cases when two cases stand side by side", () => {
    show("officer", "/compare/CASE-1/CASE-2");
    expect(screen.getAllByRole("link").filter((a) => a.getAttribute("aria-current") === "page").map((a) => a.textContent)).toEqual(["Cases"]);
  });
  it("has Settings in the account menu, not in the bar, and closes the menu when it opens", () => {
    show("analyst");
    fireEvent.click(screen.getByRole("button", { name: "Your account" }));
    const link = screen.getByRole("link", { name: "Settings" });
    expect(link.getAttribute("href")).toBe("/settings");
    fireEvent.click(link);
    expect(links()).toEqual(["Desk", "Cases", "Sanctions", "How it works"]);
  });
  it("opens the account menu; Escape closes it and gives the focus back; it signs out", () => {
    show("officer");
    const me = screen.getByRole("button", { name: "Your account" });
    expect(me.textContent).toBe("O");
    expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
    fireEvent.click(me);
    expect(me.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByText("officer1")).toBeTruthy();
    expect(screen.getByText("Officer")).toBeTruthy();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
    expect(document.activeElement).toBe(me);
    fireEvent.click(me);
    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
    fireEvent.click(me);
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(auth.logout).toHaveBeenCalledTimes(1);
  });
});
