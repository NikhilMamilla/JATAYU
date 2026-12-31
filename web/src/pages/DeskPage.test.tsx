import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DeskView } from "../api/types";
import { Desk, shortMoney } from "./DeskPage";

afterEach(cleanup);
const desk = (over: Partial<DeskView> = {}): DeskView => {
  const waiting = over.waiting ?? [{ case_id: "C1", name: "Talari Traders", group: "BLOCKED", missing: [], waited: "waiting for 2 days", blocked: true, why: "CIRCLE", amount_paise: 20_00_000_00, grade: "E" }];
  return {
    cases: 3, decided: 1, asked_paise: 1_20_00_000_00, blocked_paise: 20_00_000_00,
    found: [{ code: "CIRCULAR_TRADING", cases: 1 }], agents: [{ code: "fraud", cases: 1 }], measured: null, ...over,
    waiting, waiting_total: over.waiting_total ?? waiting.length,
  };
};
const show = (d: DeskView) => render(<MemoryRouter><Desk client={{ getDesk: async () => d }} /></MemoryRouter>);

describe("the desk", () => {
  it("names what waits, with the reason and a link to the case", async () => {
    show(desk());
    expect(await screen.findByText("1 case waits for you")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Talari Traders/ }).getAttribute("href")).toBe("/cases/C1");
    expect(screen.getByText("₹1.2 crore")).toBeTruthy();
  });
  const line = desk().waiting[0]!;
  const waiting = (n: number, group: DeskView["waiting"][number]["group"], name: string) =>
    Array.from({ length: n }, (_, i) => ({ ...line, case_id: `${name}${i}`, name: `${name} ${i + 1}`, group }));
  const names = () => screen.getAllByRole("link").map((l) => l.querySelector(".desk-name")?.textContent).filter(Boolean);

  it("lists stuck, then ready, then blocked cases, and says what is missing and how long it waits", async () => {
    show(desk({ waiting: [
      line,
      { ...line, case_id: "C3", name: "Meruva", group: "READY", blocked: false, why: "CLEAR" },
      { ...line, case_id: "C2", name: "Palmora", group: "STUCK", blocked: false, why: "MISSING", missing: ["BANK_STATEMENT"], waited: "waiting for 5 minutes", grade: null },
    ] }));
    expect(await screen.findByText("3 cases wait for you")).toBeTruthy();
    expect(names()).toEqual(["Palmora", "Meruva", "Talari Traders"]);
    expect(screen.getByRole("link", { name: /Palmora/ }).textContent).toContain("Missing: Bank statement · waiting for 5 minutes");
    expect(within(screen.getByRole("group", { name: "Show which cases" })).getAllByRole("button").map((b) => b.textContent)).toEqual(["All 3", "Stuck 1", "Ready 1", "Blocked 1"]);
  });
  it.each([[0, "No cases here", "1 of 1"], [1, "Showing 1–1 of 1", "1 of 1"], [3, "Showing 1–3 of 3", "1 of 1"], [4, "Showing 1–3 of 4", "1 of 2"], [20, "Showing 1–3 of 20", "1 of 7"]])("shows three at a time with %i cases waiting", async (n, range, page) => {
    show(desk({ waiting: waiting(n, "READY", "Case") }));
    expect(await screen.findByText(range)).toBeTruthy();
    expect(screen.getByText(page)).toBeTruthy();
    expect(names().length).toBe(Math.min(n, 3));
  });
  it("counts every waiting case in the title and says when only the most urgent are listed", async () => {
    show(desk({ waiting: waiting(200, "READY", "Case"), waiting_total: 201 }));
    expect(await screen.findByText("201 cases wait for you")).toBeTruthy();
    expect(screen.getByText("The 200 most urgent of 201 waiting cases are listed. Every case is on the Cases page.")).toBeTruthy();
  });
  it("says nothing about a cut when every waiting case is listed", async () => {
    show(desk({ waiting: waiting(4, "READY", "Case") }));
    expect(await screen.findByText("4 cases wait for you")).toBeTruthy();
    expect(screen.queryByText(/most urgent of/)).toBeNull();
  });
  it("goes to the next and the last page, and a button above the list starts at its first page", async () => {
    show(desk({ waiting: [...waiting(4, "READY", "Good"), ...waiting(2, "ANSWERS", "Asked")] }));
    const next = await screen.findByRole("button", { name: "Next cases" }) as HTMLButtonElement;
    expect((screen.getByRole("button", { name: "Previous cases" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(next);
    expect(names()).toEqual(["Good 4", "Asked 1", "Asked 2"]);
    expect(next.disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Answer first 2" }));
    expect(names()).toEqual(["Asked 1", "Asked 2"]);
    expect(screen.getByText("Showing 1–2 of 2")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Stuck 0" }));
    expect(screen.getByText("No case of this kind waits.")).toBeTruthy();
  });
  it("keeps the chosen button and page when the desk refreshes, also when that page is gone", async () => {
    vi.useFakeTimers();
    let now = desk({ waiting: [...waiting(7, "READY", "Good"), ...waiting(1, "STUCK", "Late")] });
    render(<MemoryRouter><Desk client={{ getDesk: async () => now }} /></MemoryRouter>);
    await act(async () => { await vi.advanceTimersByTimeAsync(1); });
    fireEvent.click(screen.getByRole("button", { name: "Ready 7" }));
    fireEvent.click(screen.getByRole("button", { name: "Next cases" }));
    fireEvent.click(screen.getByRole("button", { name: "Next cases" }));
    expect(names()).toEqual(["Good 7"]);
    await act(async () => { await vi.advanceTimersByTimeAsync(5001); });
    expect(names()).toEqual(["Good 7"]);
    now = desk({ waiting: waiting(5, "READY", "Good") });
    await act(async () => { await vi.advanceTimersByTimeAsync(5001); });
    expect(screen.getByText("Showing 4–5 of 5")).toBeTruthy();
    vi.useRealTimers();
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
    expect(screen.getByText("Every finished case has a decision.")).toBeTruthy();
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
