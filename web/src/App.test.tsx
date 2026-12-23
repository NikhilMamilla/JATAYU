// T-UI-59: decision 63 (Mon 21 Dec): the demo runs on seeded documents, and every screen that shows a case says so. The
// note is in the app frame, so a new case screen carries it without anyone remembering to add it.
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";
import { SEEDED_DOCUMENTS_NOTE } from "./components/common";

// Every API call stays pending: the note must be there before any data arrives. No token is written in this file.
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

beforeEach(() => {
  auth.session = null;
});

describe("seeded documents note (T-UI-59)", () => {
  it("says seeded, synthetic and not uploaded, in words", () => {
    expect(SEEDED_DOCUMENTS_NOTE).toMatch(/seeded/);
    expect(SEEDED_DOCUMENTS_NOTE).toMatch(/synthetic/);
    expect(SEEDED_DOCUMENTS_NOTE).toMatch(/not uploaded/);
  });

  it.each(["officer", "analyst", "admin"])("is on every screen that shows a case, for the %s role", (role) => {
    for (const path of ["/cases", "/cases/CASE-A001", "/cases/CASE-A001/upload", "/audit"]) {
      auth.session = { token: crypto.randomUUID(), user: { username: "u1", role } };
      const view = open(path);
      expect(screen.getAllByText(SEEDED_DOCUMENTS_NOTE)).toHaveLength(1);
      view.unmount();
    }
  });

  it("is not on the sign-in page, which shows no case", () => {
    open("/login");
    expect(screen.queryByText(SEEDED_DOCUMENTS_NOTE)).toBeNull();
    expect(screen.getByText(/SYNTHETIC DATA, DECISION SUPPORT ONLY/)).toBeTruthy();
  });
});

describe("new case route (T-UI-93)", () => {
  it("opens the New case screen at /cases/new, not a case called new", () => {
    auth.session = { token: crypto.randomUUID(), user: { username: "u1", role: "officer" } };
    open("/cases/new");
    expect(screen.getByRole("heading", { name: "New case" })).toBeTruthy();
  });
});
