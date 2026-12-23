// Sign in has no top bar (UI guide v2 page 14); the synthetic strip stays on every screen.
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { App } from "./App";

const auth = vi.hoisted(() => ({
  session: null as null | { token: string; user: { username: string; role: string } },
  client: new Proxy({}, { get: () => () => new Promise(() => undefined) }),
  logout: () => Promise.resolve(),
}));
vi.mock("./auth/AuthContext", () => ({ useAuth: () => auth }));

function open(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe("top bar", () => {
  it("is not on the sign-in page, but the synthetic strip is", () => {
    auth.session = null;
    const { container } = open("/login");
    expect(container.querySelector("header")).toBeNull();
    expect(screen.getByText(/SYNTHETIC DATA, DECISION SUPPORT ONLY/)).toBeTruthy();
  });

  it("is on the signed-in screens", () => {
    auth.session = { token: crypto.randomUUID(), user: { username: "u1", role: "officer" } };
    const { container } = open("/cases");
    expect(container.querySelector("header")).not.toBeNull();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeTruthy();
  });
});
