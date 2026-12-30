// "Idea and code" and "Behind the screen" are for the admin. Nobody else sees a button, and a typed address is friendly.
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "../App";
import { ApiError } from "../errors";

const auth = vi.hoisted(() => ({
  session: null as null | { token: string; user: { username: string; role: string } },
  asked: [] as string[],
  client: null as unknown,
  logout: () => Promise.resolve(),
}));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => auth }));

const STEP = { state: "DONE", started_at: null, finished_at: null };
const workflow = {
  case_id: "C1", run_no: 1, status: "AWAITING_APPROVAL", documents: [], metrics: [], findings: [], messages: [], risk: null, policy: [], proposal: null, objections: [], cam: null,
  steps: ["intake", "cash_flow", "fraud", "credit_risk", "policy", "structuring", "challenger", "cam_writer"].map((agent) => ({ agent, ...STEP })),
};
const ANSWERS: Record<string, unknown> = {
  getWorkflow: workflow,
  getCase: { case_id: "C1", applicant_label: "Meruva Textiles", status: "NEEDS_DOCS", documents: [], case_version: 1 },
  getCode: { agents: [{ agent: "intake", ideas: [] }] },
};
const open = (role: string, path: string) => {
  auth.asked = [];
  auth.session = { token: crypto.randomUUID(), user: { username: "u1", role } };
  auth.client = new Proxy({}, {
    get: (_t, name: string) => () => {
      auth.asked.push(name);
      if (name === "getReview") return Promise.reject(new ApiError("E-API-008", 409, false, null, { missing: "RUN" }));
      return name in ANSWERS ? Promise.resolve(ANSWERS[name]) : new Promise(() => undefined);
    },
  });
  return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
};
afterEach(cleanup);

describe("technical pages", () => {
  it.each(["officer", "analyst"])("the %s sees the steps without a switch and without a link", async (role) => {
    open(role, "/cases/C1/steps");
    expect(await screen.findByRole("heading", { name: /Meruva Textiles/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Idea and code" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Result" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Behind the screen" })).toBeNull();
    expect(auth.asked).not.toContain("getCode");
  });
  it("the admin sees both, marked as for the admin", async () => {
    open("admin", "/cases/C1/steps");
    expect(await screen.findByRole("button", { name: "Idea and code" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Behind the screen" })).toBeTruthy();
    expect(screen.getByText("For the admin")).toBeTruthy();
  });
  it.each(["officer", "analyst"])("the %s who types the address gets a friendly page and no request", (role) => {
    open(role, "/cases/C1/log");
    expect(screen.getByRole("heading", { name: "This page is for the admin" })).toBeTruthy();
    const main = screen.getByRole("main");
    expect([...main.querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href")])).toEqual([["Your cases are here", "/cases"]]);
    expect(auth.asked).not.toContain("getActivity");
  });
  it("the admin who opens the log gets the log", () => {
    open("admin", "/cases/C1/log");
    expect(auth.asked).toContain("getActivity");
  });
});
