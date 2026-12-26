import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import type { DeskView } from "../api/types";
import { Desk, shortMoney } from "./DeskPage";

afterEach(cleanup);
const desk = (over: Partial<DeskView> = {}): DeskView => ({
  waiting: [{ case_id: "C1", name: "Talari Traders", group: "BLOCKED", missing: [], waited: "waiting for 2 days", blocked: true, why: "CIRCLE", amount_paise: 20_00_000_00, grade: "E" }],
  cases: 3, decided: 1, asked_paise: 1_20_00_000_00, blocked_paise: 20_00_000_00,
  found: [{ code: "CIRCULAR_TRADING", cases: 1 }], agents: [{ code: "fraud", cases: 1 }], measured: null, ...over,
});
const show = (d: DeskView) => render(<MemoryRouter><Desk client={{ getDesk: async () => d }} /></MemoryRouter>);

describe("the desk", () => {
  it("names what waits, with the reason and a link to the case", async () => {
    show(desk());
    expect(await screen.findByText("1 case waits for you")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Talari Traders/ }).getAttribute("href")).toBe("/cases/C1");
    expect(screen.getByText("₹1.2 crore")).toBeTruthy();
  });
  it("puts the groups under their own headings and says what is missing and how long it waits", async () => {
    const line = desk().waiting[0]!;
    show(desk({ waiting: [
      { ...line, case_id: "C2", name: "Palmora", group: "STUCK", blocked: false, why: "MISSING", missing: ["BANK_STATEMENT"], waited: "waiting for 5 minutes", grade: null },
      { ...line, case_id: "C3", name: "Meruva", group: "READY", blocked: false, why: "CLEAR" },
      line,
    ] }));
    expect(await screen.findByText("3 cases wait for you")).toBeTruthy();
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Something is stuck", "Ready for a quick yes or no", "Blocked: reject or send back"]);
    expect(screen.getByRole("link", { name: /Palmora/ }).textContent).toContain("Missing: Bank statement · waiting for 5 minutes");
  });
  it("names what was found in words, never with a code", async () => {
    show(desk({ found: [{ code: "EXTRACTION_FAILED", cases: 2 }, { code: "SOMETHING_NEW", cases: 1 }] }));
    expect(await screen.findByText("A part of a file was not used")).toBeTruthy();
    expect(screen.getByText("something new")).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/[A-Z]{3,}_[A-Z]/);
  });
  it("shows no test result when nothing was measured", async () => {
    show(desk({ waiting: [] }));
    expect(await screen.findByText("Nothing waits for you")).toBeTruthy();
    expect(screen.queryByText("How well does it catch?")).toBeNull();
  });
  it("shows the misses of a measurement too", async () => {
    show(desk({ measured: { measured_on: "24 December 2026", note: "Made-up papers.", tricks: [{ trick: "circle", tried: 10, right: 9 }, { trick: "none", tried: 5, right: 5 }] } }));
    expect(await screen.findByText("9 of 10", { selector: "strong" })).toBeTruthy();
    expect(screen.getByText("5 of 5", { selector: "strong" })).toBeTruthy();
  });
  it("writes amounts the way people say them", () => {
    expect([shortMoney(20_00_000_00), shortMoney(12_50_000_00), shortMoney(1_00_00_000_00), shortMoney(50_000_00)]).toEqual(["₹20 lakh", "₹12.5 lakh", "₹1 crore", "₹50,000"]);
  });
});
