import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import type { DeskView } from "../api/types";
import { Desk, shortMoney } from "./DeskPage";

afterEach(cleanup);
const desk = (over: Partial<DeskView> = {}): DeskView => ({
  waiting: [{ case_id: "C1", name: "Talari Traders", blocked: true, why: "CIRCLE", amount_paise: 20_00_000_00, grade: "E" }],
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
