// Test results (/results): every number is the server's, each set has its own column, misses are listed in words.
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import type { ResultsView } from "../api/types";
import { ApiError } from "../errors";
import { NOT_REAL, percentText, Results } from "./ResultsPage";

const lab: ResultsView["sets"][number] = {
  id: "synthetic_lab_280", title: "Made-up cases from our own generator", made_by: "our generator", cases: 280, tricks: 240, caught: 236, missed: 4,
  honest: 40, false_alarms: 0, precision_bp: 10_000, recall_bp: 9_833, notes: ["The four misses were files not read in time."], generated_on: "2026-12-25", commit: "dfe750a",
};
const hand: ResultsView["sets"][number] = {
  id: "team_handmade", title: "<b>Hand</b> made", made_by: "a team member", cases: 3, tricks: 0, caught: 0, missed: 0,
  honest: 3, false_alarms: 0, precision_bp: null, recall_bp: null, notes: [], generated_on: "2026-12-28", commit: "6dc8318",
};
const measured = (over: Partial<ResultsView> = {}): ResultsView => ({
  available: true, problem: null, generated_on: "2026-12-25", commit: "dfe750a", sets: [lab, hand],
  misses: [{ set_id: lab.id, set_title: lab.title, what: "Bank statement not read in 120 seconds", count: 4 }], ...over,
});
const show = (load: () => Promise<ResultsView>) =>
  render(<MemoryRouter><Results client={{ getResults: load }} /></MemoryRouter>);
const column = (table: HTMLElement, row: string) =>
  [...within(table).getByText(row, { selector: "th" }).parentElement!.querySelectorAll("td")].map((td) => td.textContent);
afterEach(cleanup);

describe("the test results page", () => {
  it("shows each set in its own column with the server's numbers, and never a total", async () => {
    show(async () => measured());
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("columnheader").map((th) => th.textContent)).toEqual(["Made-up cases from our own generator", "<b>Hand</b> made"]);
    expect(column(table, "Cases")).toEqual(["280", "3"]);
    expect(column(table, "Tricks caught")).toEqual(["236 of 240", "0 of 0"]);
    expect(column(table, "Tricks missed")).toEqual(["4", "0"]);
    expect(column(table, "Honest cases")).toEqual(["40", "3"]);
    expect(column(table, "False alarms")).toEqual(["0 of 40", "0 of 3"]);
    expect(column(table, "Precision")).toEqual(["100%", "—"]); // nothing to divide: a dash, never 0% or 100%
    expect(column(table, "Recall")).toEqual(["98.33%", "—"]);
    expect(column(table, "Measured")).toEqual(["25 December 2026, commit dfe750a", "28 December 2026, commit 6dc8318"]); // each set its own day
    expect(table.textContent).not.toContain("283"); // 280 + 3 is never written
    expect(table.querySelector("b")).toBeNull(); // text from the file stays plain text
  });
  it("lists the misses in plain words and says these are made-up documents", async () => {
    show(async () => measured());
    await screen.findByRole("table");
    const misses = screen.getByRole("heading", { name: "What we missed" }).nextElementSibling as HTMLElement;
    expect(misses.textContent).toBe("Bank statement not read in 120 seconds: 4 times, in “Made-up cases from our own generator”.");
    expect(screen.getAllByText(NOT_REAL)).toHaveLength(2);
    expect(NOT_REAL).toBe("These are made-up documents. They are not real-world accuracy.");
    expect(screen.getByText(/The four misses were files not read in time\./)).toBeTruthy();
  });
  it("takes every number from the server: other numbers give another page", async () => {
    show(async () => measured({ sets: [{ ...lab, cases: 12, caught: 7, tricks: 9, missed: 2, recall_bp: 7_777 }], misses: [] }));
    const table = await screen.findByRole("table");
    expect(column(table, "Cases")).toEqual(["12"]);
    expect(column(table, "Tricks caught")).toEqual(["7 of 9"]);
    expect(column(table, "Recall")).toEqual(["77.77%"]);
    expect(screen.getByText("The measurement lists no miss.")).toBeTruthy();
  });
  it("says no results yet in one sentence when there are none", async () => {
    show(async () => ({ available: false, problem: "No results yet: the measurement has not been written down.", generated_on: null, commit: null, sets: [], misses: [] }));
    expect(await screen.findByText("No results yet: the measurement has not been written down.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });
  it("shows the error when the server cannot answer", async () => {
    show(async () => { throw new ApiError("E-SYS-002", 503, true, "r1"); });
    expect((await screen.findByRole("alert")).textContent).toContain("Code E-SYS-002");
    expect(screen.queryByRole("table")).toBeNull();
  });
  it("is linked from How it works and leads back there", async () => {
    show(async () => measured());
    expect(screen.getByRole("link", { name: "How it works" }).getAttribute("href")).toBe("/engine");
  });
});

describe("percentText", () => {
  it("writes basis points without rounding up", () => {
    expect(percentText(9_833)).toBe("98.33%");
    expect(percentText(10_000)).toBe("100%");
    expect(percentText(805)).toBe("8.05%");
    expect(percentText(0)).toBe("0%");
    expect(percentText(null)).toBe("—");
  });
});
