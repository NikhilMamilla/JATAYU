import { render, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { ChangesBox } from "./ChangesBox";

const CHANGES = {
  compared: [1, 2],
  result: "GONE",
  headline: "The problem is gone.",
  detail: "The bank statement was replaced, and the row that did not add up is no longer there.",
  decision: "Sent back by officer1 on 26 December: please send a fresh statement.",
  note: null,
  rows: [
    { state: "DIFFERS", name: "Bank statement", before: "The earlier file", now: "A new file" },
    { state: "GONE", name: "A row does not add up", before: "Row 41", now: "Not found" },
    { state: "UNCHECKED", name: "One buyer brings most of the money", before: "46%", now: "Could not be checked" },
  ],
};

function show(value: unknown, runNo = 2) {
  const getChanges = vi.fn().mockResolvedValue(value);
  render(<ChangesBox caseId="C1" runNo={runNo} client={{ getChanges } as never} />);
  return getChanges;
}

test("says first what became of the problem, then why the case ran again, then the table", async () => {
  show(CHANGES);
  expect(await screen.findByRole("heading", { name: "What changed since run 1" })).toBeTruthy();
  expect(screen.getByText("The problem is gone.")).toBeTruthy();
  expect(screen.getByText(/no longer there/)).toBeTruthy();
  expect(screen.getByText(/Sent back by officer1 on 26 December/)).toBeTruthy();
  const rows = within(screen.getByRole("table")).getAllByRole("row").map((r) => r.textContent);
  expect(rows[0]).toBe("WhatBefore (run 1)Now (run 2)Change");
  expect(rows[1]).toBe("Bank statementThe earlier fileA new fileChanged");
  expect(rows[2]).toBe("A row does not add upRow 41Not foundGone");
  expect(rows[3]).toContain("Not checked");
});

test("says which run was left out, and draws no empty table", async () => {
  show({ ...CHANGES, compared: [1, 3], note: "Run 2 has no result, so it is left out.", rows: [] }, 3);
  expect(await screen.findByText("Run 2 has no result, so it is left out.")).toBeTruthy();
  expect(screen.queryByRole("table")).toBeNull();
});

test("shows nothing when there is nothing to compare", async () => {
  const getChanges = show({ ...CHANGES, compared: null, rows: [] });
  await waitFor(() => expect(getChanges).toHaveBeenCalledWith("C1"));
  expect(screen.queryByRole("heading")).toBeNull();
});
