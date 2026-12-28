// A decided case: what was decided, by whom, and what can be done next. Nothing on it can change the decision.
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";

import type { CaseDetail, ReviewPacket } from "../../api/types";
import { DecidedCard, isDecided } from "./DecidedCard";

const decision = { kind: "APPROVE", reason_text: "It fits.", decided_by_name: "officer1", decided_by_role: "officer", decided_at: "2026-12-26T05:50:00Z", run_no: 2 };
const detail = (status: string, over: object = {}) => ({ case_id: "CASE-1", status, last_decision: { ...decision, ...over } }) as unknown as CaseDetail;
const packet = { proposal: { amount_paise: 200000000, tenure_months: 36, rate_bp: 1100 } } as unknown as ReviewPacket;
const items = [{ case_id: "CASE-9", entry_id: "SD-OTHER" }, { case_id: "CASE-1", entry_id: "SD-1A2B" }];

function show(status: string, over: object = {}, tell: { label: string; open: () => void } | null = { label: "Tell the customer", open: vi.fn() }) {
  const listSanctions = vi.fn().mockResolvedValue({ items, total_paise: 0 });
  render(<MemoryRouter><DecidedCard detail={detail(status, over)} packet={packet} client={{ listSanctions } as never} tell={tell} /></MemoryRouter>);
  return { listSanctions, tell };
}

it("an approval has the loan, the entry of this case in the ledger, and the way to it", async () => {
  const { tell } = show("APPROVED");
  expect(await screen.findByText("SD-1A2B")).toBeTruthy();
  expect(screen.getByText("₹20,00,000 · 36 months")).toBeTruthy();
  expect(screen.getByText("CASE-1, run 2")).toBeTruthy();
  expect(screen.getByText(/This is a draft sanction. No money has moved./)).toBeTruthy();
  expect(screen.getByRole("link", { name: "See it in Sanctions" }).getAttribute("href")).toBe("/sanctions");
  await userEvent.click(screen.getByRole("button", { name: "Tell the customer" }));
  expect(tell?.open).toHaveBeenCalledTimes(1);
});

it.each([["REJECTED", "Rejected"], ["SENT_BACK", "Sent back"]])("%s: no loan, no ledger and no sanction", async (status, word) => {
  const { listSanctions } = show(status);
  expect(screen.getByText(word)).toBeTruthy();
  expect(screen.queryByText("Loan")).toBeNull();
  expect(screen.queryByRole("link", { name: "See it in Sanctions" })).toBeNull();
  await waitFor(() => expect(listSanctions).not.toHaveBeenCalled());
});

it("nothing on the card can approve, reject or delete", () => {
  show("REJECTED");
  expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["Tell the customer"]);
  expect(screen.getByRole("link", { name: "Print the credit memo" }).getAttribute("href")).toMatch(/^\/cases\/[^/]+\/memo$/);
});

it("an open case is not a decided one, not even with an old decision", () => {
  expect(isDecided(detail("AWAITING_APPROVAL"))).toBe(false);
  expect(isDecided(detail("SENT_BACK"))).toBe(true);
});

it("names who opened the case and who approved it, and leaves the first out for a ready-made case", () => {
  const { unmount } = render(<MemoryRouter><DecidedCard detail={{ ...detail("APPROVED", { decided_by_name: "officer2" }), created_by_name: "officer1" }} packet={packet} client={{}} tell={null} /></MemoryRouter>);
  expect(screen.getByText("Opened by").nextElementSibling?.textContent).toBe("officer1");
  expect(screen.getByText("Approved by").nextElementSibling?.textContent).toBe("officer2 (credit officer)");
  unmount();
  show("REJECTED");
  expect(screen.queryByText("Opened by")).toBeNull();
  expect(screen.getByText("By").nextElementSibling?.textContent).toBe("officer1 (credit officer)");
});
