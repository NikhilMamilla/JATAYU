// "How it works": the rules and the score come from the server, in plain words, and the limits are said openly.
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EngineView } from "../api/types";
import { AGENT_INFO } from "./engine/agents";
import { bandWords } from "./engine/scoreWords";
import { EnginePage } from "./EnginePage";
import { MemoryRouter } from "react-router-dom";

const open = () => render(<MemoryRouter><EnginePage /></MemoryRouter>);

const engine: EngineView = {
  policy_id: "P",
  policy_version: 1,
  rules: [
    { rule_id: "POL-AMT-001", rule_kind: "HARD", threshold_text: "LTE 700000000", blocks_when_unknown: true, clause_ref: "1", reason: "A <b>cap</b>." },
    { rule_id: "POL-CSH-001", rule_kind: "SOFT", threshold_text: "LTE 0.40", blocks_when_unknown: false, clause_ref: "2", reason: "Cash." },
  ],
  rate_bps_by_grade: { A: 1100, E: 2200 },
  tenures_months: [12, 24],
  min_loan_paise: 10000000,
  scorecard_version: "1.0.0",
  min_scored_weight_pct: 80,
  grades: [{ grade: "A", min_points: 80 }, { grade: "E", min_points: 0 }],
  caps: [{ cap_code: "CAP_CRITICAL_FRAUD", capped_at: "E", reason: "r" }],
  cards: [
    { card_id: "standard", best_grade: "A", factors: [{ factor_code: "ABB_F", max_points: 10, reason: "r", bands: [{ from_text: null, to_text: "10000000", points: 0 }, { from_text: "10000000", to_text: null, points: 10 }] }] },
  ],
  synthetic: true,
};

const client = { getEngine: vi.fn(() => Promise.resolve(engine)) };
vi.mock("../auth/AuthContext", () => ({ useAuth: () => ({ client }) }));
afterEach(cleanup);

describe("EnginePage", () => {
  it("links to the test results page", async () => {
    open();
    const link = await screen.findByRole("link", { name: "Test results: what our checks caught and what they missed" });
    expect(link.getAttribute("href")).toBe("/results");
  });

  it("shows the server's rules in plain words, as plain text", async () => {
    open();
    await userEvent.click(await screen.findByRole("button", { name: /Policy/ }));
    expect(screen.getByText("₹70,00,000 or less")).toBeTruthy();
    expect(screen.getByText("40% or less")).toBeTruthy();
    expect(screen.getByText("A <b>cap</b>.")).toBeTruthy();
  });

  it("shows the server's score bands, grades and caps", async () => {
    open();
    await userEvent.click(await screen.findByRole("button", { name: /Credit risk/ }));
    expect(screen.getByText(/under ₹1,00,000/)).toBeTruthy();
    expect(screen.getByText("22% a year")).toBeTruthy();
    expect(screen.getByText(/With a critical fraud flag, the grade is E at best/)).toBeTruthy();
  });

  it("says that no real bank's file was tried, and names what is not read", async () => {
    open();
    await userEvent.click(await screen.findByRole("tab", { name: /The documents/ }));
    const panel = within(screen.getByRole("tabpanel"));
    expect(panel.getByText(/no real bank's file has been tried yet/)).toBeTruthy();
    expect(within(panel.getByRole("table")).getAllByRole("row")).toHaveLength(10);
    expect(panel.getAllByText("Mandatory")).toHaveLength(6);
    expect(panel.getAllByText("Optional")).toHaveLength(3);
    expect(panel.getAllByText(/not read yet/)).toHaveLength(2);
  });

  it("counts the rules of the server, and says how each case ends", async () => {
    open();
    expect((await screen.findByRole("button", { name: /Policy/ })).textContent).toContain("2 rules");
    await userEvent.click(screen.getByRole("tab", { name: /Every way/ }));
    expect(screen.getByRole("row", { name: /^Someone edits the audit trail .* Caught/ })).toBeTruthy();
    expect(screen.getByRole("row", { name: /^Everything adds up .* Goes ahead/ })).toBeTruthy();
  });

  it("explains all eight agents", () => {
    expect(AGENT_INFO.map((a) => a.id)).toEqual(["intake", "cash_flow", "fraud", "credit_risk", "policy", "structuring", "challenger", "cam_writer"]);
  });
});

describe("bandWords", () => {
  it.each([
    ["DPD30_12M_F", null, "1", "none"],
    ["DPD30_12M_F", "2", "4", "2 to 3"],
    ["TF_BOUNCE_F", "6", null, "6 or more"],
    ["CASH_SHARE_F", "2000", "4000", "20% to under 40%"],
    ["DSCR_F", "1.50", null, "1.50× or more"],
    ["NEW_F", "7", "9", "7 to under 9"],
  ])("%s %s-%s", (factor, from_text, to_text, words) => {
    expect(bandWords(factor, { from_text, to_text, points: 1 })).toBe(words);
  });
});
