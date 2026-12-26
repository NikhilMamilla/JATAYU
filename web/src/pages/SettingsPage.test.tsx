// Settings: who sees which part, and that nothing on the page pretends.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { EngineView, LimitsView } from "../api/types";
import { ApiError } from "../errors";
import { ThemeSwitch } from "../ui";
import { SettingsPage } from "./SettingsPage";

const engine: EngineView = {
  policy_id: "P", policy_version: 7,
  rules: [
    { rule_id: "POL-CON-001", rule_kind: "SOFT", threshold_text: "LTE 0.50", blocks_when_unknown: false, clause_ref: "POL-6.5", reason: "r" },
    { rule_id: "POL-DSCR-001", rule_kind: "HARD", threshold_text: "GTE 1.25", blocks_when_unknown: true, clause_ref: "POL-5.1", reason: "r" },
  ],
  rate_bps_by_grade: { A: 1100 }, tenures_months: [12], min_loan_paise: 1, scorecard_version: "9.9.9", min_scored_weight_pct: 80,
  grades: [{ grade: "A", min_points: 81 }, { grade: "B", min_points: 40 }, { grade: "E", min_points: 0 }],
  caps: [{ cap_code: "CAP_CRITICAL_FRAUD", capped_at: "E", reason: "r" }, { cap_code: "CAP_HIGH_FRAUD", capped_at: "B", reason: "r" }],
  cards: [{ card_id: "standard", best_grade: "A", factors: [{ factor_code: "BUREAU_SCORE_F", max_points: 40, reason: "r", bands: [] }, { factor_code: "BOUNCE_F", max_points: 10, reason: "r", bands: [] }] }],
  synthetic: true,
};
const limits: LimitsView = {
  rules: [
    { rule_id: "POL-DSCR-001", cases: 3, tries: [{ threshold_text: "GTE 1.25", newly_failing: [] }, { threshold_text: "GTE 1.30", newly_failing: [{ case_id: "CASE-1", name: "<b>Asha Mills</b>" }] }] },
    { rule_id: "POL-CON-001", cases: 2, tries: [{ threshold_text: "LTE 0.50", newly_failing: [] }, { threshold_text: "LTE 0.40", newly_failing: [] }] },
  ],
};
const client = {
  getEngine: vi.fn(() => Promise.resolve(engine)), getLimits: vi.fn(() => Promise.resolve(limits)),
  getGuide: vi.fn(() => Promise.resolve({ set_up: false, on: true })), setGuide: vi.fn((on: boolean) => Promise.resolve({ set_up: false, on })),
  getMailStatus: vi.fn(() => Promise.resolve({ set_up: false })),
  health: vi.fn(() => Promise.resolve({ status: "ok" })), ready: vi.fn((): Promise<unknown> => Promise.resolve({ status: "ready" })),
};
const auth = vi.hoisted(() => ({ client: null as unknown, session: null as unknown, logout: vi.fn(() => Promise.resolve()) }));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => auth }));

function show(role: string, part = "") {
  auth.client = client;
  auth.session = { token: crypto.randomUUID(), user: { user_id: "U", username: `${role}1`, role } };
  return render(<MemoryRouter initialEntries={[`/settings${part && `?part=${part}`}`]}><ThemeSwitch /><SettingsPage /></MemoryRouter>);
}
const parts = () => within(screen.getByRole("navigation", { name: "Settings" })).getAllByRole("link").map((a) => a.textContent);
beforeEach(() => { vi.clearAllMocks(); });
afterEach(cleanup);

describe("Settings", () => {
  it("shows the admin every part, and the others only their own three", () => {
    show("admin");
    expect(parts()).toEqual(["My account", "Appearance", "Lending rules", "Risk score", "Agents", "Sarathi and AI", "Email to customers", "Documents", "System health", "Change history"]);
    cleanup();
    for (const role of ["officer", "analyst"]) { show(role); expect(parts()).toEqual(["My account", "Appearance", "Lending rules"]); cleanup(); }
  });

  it("opens my account for a part that is not yours, and asks the server nothing", () => {
    for (const part of ["mail", "ai", "health", "nothing"]) {
      show("officer", part);
      expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("My account");
      cleanup();
    }
    for (const call of Object.values(client)) expect(call).not.toHaveBeenCalled();
  });

  it("shows who you are, and signs out", () => {
    show("officer");
    expect(screen.getByText("officer1")).toBeTruthy();
    expect(screen.getByText("Officer")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(auth.logout).toHaveBeenCalledTimes(1);
  });

  it("changes the theme here and in the bar together", () => {
    show("analyst", "look");
    fireEvent.click(screen.getByRole("button", { name: "Dark" }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(screen.getByRole("button", { name: "Dark" }).getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(screen.getByRole("button", { name: "Switch to light" }));
    expect(screen.getByRole("button", { name: "Light" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("shows the server's rules, hard ones first, and no trial to an officer", async () => {
    show("officer", "rules");
    const rows = within(await screen.findByRole("region", { name: "All 2 rules" })).getAllByRole("row").slice(1).map((r) => r.textContent);
    expect(rows).toEqual(["Cover after the loan1.25 or moreHardPOL-5.1", "Largest single payer50% or lessSoftPOL-6.5"]);
    expect(screen.getByText("Policy version 7 · made-up values")).toBeTruthy();
    expect(screen.queryByText(/Try a new limit/)).toBeNull();
    expect(client.getLimits).not.toHaveBeenCalled();
  });

  it("lets the admin try a limit: the server's answer in words, names as plain text, and nothing is written", async () => {
    show("admin", "rules");
    fireEvent.click(await screen.findByRole("button", { name: "1.30" }));
    expect(screen.getByText("1 of 3 cases would newly fail this rule.")).toBeTruthy();
    expect(screen.getByText("<b>Asha Mills</b> (CASE-1)")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Largest single payer" }));
    expect(screen.getByRole("button", { name: "50%" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText("No case here would newly fail this rule.")).toBeTruthy();
    expect(client.getLimits).toHaveBeenCalledTimes(1);
    expect(client.setGuide).not.toHaveBeenCalled();
  });

  it("shows the points, the grades and the caps the server sent", async () => {
    show("admin", "score");
    expect(await screen.findByText("How the 50 points are shared. View only.")).toBeTruthy();
    expect(within(screen.getByRole("region", { name: "Grades" })).getAllByRole("definition").map((d) => d.textContent)).toEqual(["81 and above", "40 to 80", "below 40"]);
    expect(screen.getByText("Grade is held at E.")).toBeTruthy();
    expect(screen.getByText("Grade can be B at best.")).toBeTruthy();
  });

  it("changes the wider answers only with Save, and says when it did not work", async () => {
    show("admin", "ai");
    const save = await screen.findByRole("button", { name: "Save changes" });
    const wider = screen.getByRole("switch", { name: "Wider answers for everybody" });
    expect(wider.getAttribute("aria-checked")).toBe("true");
    expect((save as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(wider);
    expect(client.setGuide).not.toHaveBeenCalled();
    expect(screen.getByText("You have a change that is not saved.")).toBeTruthy();
    client.setGuide.mockRejectedValueOnce(new Error("x"));
    fireEvent.click(save);
    expect(await screen.findByText("That did not work. Try again.")).toBeTruthy();
    fireEvent.click(save);
    expect(await screen.findByText("Saved.")).toBeTruthy();
    expect(client.setGuide).toHaveBeenLastCalledWith(false);
  });

  it("says if mail is set up, with no address", async () => {
    show("admin", "mail");
    expect(await screen.findByText("Off")).toBeTruthy();
    expect(document.body.textContent).not.toContain("@");
  });

  it("says which part of the system does not answer, and checks again", async () => {
    client.ready.mockRejectedValueOnce(new ApiError("E-SYS-002", 503, true, null));
    show("admin", "health");
    expect(await screen.findByText("Not answering")).toBeTruthy();
    expect(screen.getByText("Answering")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    expect(await screen.findByText("Working")).toBeTruthy();
  });

  it("has no switch for what nobody may turn off", async () => {
    for (const part of ["rules", "docs", "agents"]) {
      show("admin", part);
      await screen.findAllByText(/Locked|Always on/);
      expect(screen.queryByRole("switch")).toBeNull();
      cleanup();
    }
  });
});
