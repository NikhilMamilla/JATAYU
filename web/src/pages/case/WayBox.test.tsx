import { render, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { ToolsTab } from "./ToolsTab";
import { MemoryRouter } from "react-router-dom";

const WAY = {
  verdict: "PAPERS",
  headline: "Something must be settled first.",
  steps: [
    { kind: "PAPER", text: "Row 41 on page 1 of the bank statement does not add up.", todo: "Ask for a fresh statement straight from the bank. Then run the analysis again.", who: "customer", ev_ids: ["ev:AAAAAA:T:p001:r041"] },
    { kind: "ANSWER", text: "One buyer brings 46% of the money.", todo: "Ask what happens if this buyer stops.", who: "you", ev_ids: [] },
  ],
  then: "Then, if the new papers show the same figures: the grade is A and the full ₹20,00,000 fits.",
  moved: ["A critical fraud finding caps the grade at E. Without it: A, 95 of 100 points."],
};

function show(showWay: boolean, getWay: unknown) {
  render(<MemoryRouter><ToolsTab caseId="C1" packet={null} brief={null} showWay={showWay} client={{ getWay, listCases: async () => ({ items: [] }) } as never} onEvidence={() => {}} /></MemoryRouter>);
}

test("says what to settle, who has to act, and what moved the grade", async () => {
  show(true, vi.fn().mockResolvedValue(WAY));
  expect(await screen.findByRole("heading", { name: "What would make this a yes?" })).toBeTruthy();
  const steps = screen.getAllByRole("listitem").map((x) => x.textContent);
  expect(steps[0]).toContain("Must be settled: Row 41 on page 1");
  expect(steps[0]).toContain("Who: the customer");
  expect(steps[1]).toContain("Needs your answer: One buyer");
  expect(steps[1]).toContain("Who: you");
  expect(screen.getByText(/the full ₹20,00,000 fits/)).toBeTruthy();
  expect(screen.getByRole("heading", { name: "What moved the grade" })).toBeTruthy();
  expect(screen.getByText(/This is a calculation, not a promise\./)).toBeTruthy();
});

test("is neither shown nor asked for when the person can't decide", async () => {
  const getWay = vi.fn();
  show(false, getWay);
  await waitFor(() => expect(screen.getByText(/questions could not be read/)).toBeTruthy());
  expect(getWay).not.toHaveBeenCalled();
  expect(screen.queryByText("What would make this a yes?")).toBeNull();
});
