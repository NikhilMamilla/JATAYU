import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { ApiError } from "../../errors";
import { monthText, NOTE, TradeContext } from "./TradeContext";

const pay = (amount: number, date: string, ev: string) => ({ amount_paise: amount, date, ev_id: ev });
const EV = (n: number) => `ev:AAAAAA:T:p001:r${String(n).padStart(3, "0")}`;

// An honest two-way buyer and a party seen once, as the server sends them.
const VIEW = {
  case_id: "C1",
  run_no: 1,
  note: NOTE,
  circles: [
    {
      finding_id: "F-1",
      parties: [
        {
          label: "KAVERI TRADERS",
          paid_out: { count: 2, total_paise: 42000000, ev_ids: [EV(1), EV(3)] },
          paid_in: { count: 1, total_paise: 25000000, ev_ids: [EV(2)] },
          first: pay(30000000, "2025-04-06", EV(1)),
          last: pay(12000000, "2025-05-05", EV(3)),
          months_any: { months: ["2025-04", "2025-05"], ev_ids: [EV(1), EV(2), EV(3)] },
          months_both: { months: ["2025-04"], ev_ids: [EV(1), EV(2)] },
          smallest: pay(12000000, "2025-05-05", EV(3)),
          middle: pay(25000000, "2025-04-21", EV(2)),
          largest: pay(30000000, "2025-04-06", EV(1)),
        },
        {
          label: "SYN-PARTY-X",
          paid_out: { count: 0, total_paise: 0, ev_ids: [] },
          paid_in: { count: 0, total_paise: 0, ev_ids: [] },
          first: null,
          last: null,
          months_any: { months: [], ev_ids: [] },
          months_both: { months: [], ev_ids: [] },
          smallest: null,
          middle: null,
          largest: null,
        },
      ],
    },
  ],
};

const CIRCLE = [{ money_circle: { parties: [] } }];

function show(getTradeContext: unknown, findings: { money_circle?: unknown }[] = CIRCLE) {
  const onEvidence = vi.fn();
  render(<TradeContext caseId="C1" findings={findings} client={{ getTradeContext } as never} onEvidence={onEvidence} />);
  return onEvidence;
}

test("shows one table per party with the rows behind every figure, and says it changes nothing", async () => {
  const onEvidence = show(vi.fn().mockResolvedValue(VIEW));
  expect(await screen.findByRole("heading", { name: /other parties of the circle/ })).toBeTruthy();
  expect(screen.getByText(NOTE)).toBeTruthy();
  const table = screen.getByRole("table", { name: "Kaveri Traders" });
  const rows = within(table).getAllByRole("row").map((r) => r.textContent);
  expect(rows[0]).toBe("Sent by the applicant2 payments, ₹4,20,000 in all2 transactions");
  expect(rows[1]).toBe("Received by the applicant1 payment, ₹2,50,000 in all1 transaction");
  expect(rows[2]).toBe("Months with any payment2 months: Apr 2025, May 20253 transactions");
  expect(rows[3]).toBe("Months with payments both ways1 month: Apr 20252 transactions");
  expect(rows[4]).toBe("First payment₹3,00,000 on 6 April 20251 transaction");
  expect(rows[7]).toBe("Middle payment₹2,50,000 on 21 April 20251 transaction");
  fireEvent.click(within(table).getAllByRole("button", { name: "1 transaction" })[0]!);
  expect(onEvidence).toHaveBeenCalledWith([EV(2)]);
  // A party with no row says so in words instead of an empty table.
  expect(screen.getByText(/No payment with this party is in the applicant's bank statement/)).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Syn-Party-X" })).toBeTruthy(); // titleName, as the circle drawing writes it
});

test("is not asked for and shows nothing when no finding has a money circle", () => {
  const get = vi.fn();
  const { container } = render(<TradeContext caseId="C1" findings={[{}]} client={{ getTradeContext: get } as never} onEvidence={() => {}} />);
  expect(get).not.toHaveBeenCalled();
  expect(container.textContent).toBe("");
});

test("says so in one sentence when the circle has no other party", async () => {
  show(vi.fn().mockResolvedValue({ ...VIEW, circles: [{ finding_id: "F-1", parties: [] }] }));
  expect(await screen.findByText("The circle has no other party to show.")).toBeTruthy();
});

test("shows the error and keeps the rest of the page", async () => {
  show(vi.fn().mockRejectedValue(new ApiError("E-NET-001", 0, true, null, {})));
  await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
  expect(screen.queryByRole("table")).toBeNull();
});

test("months are written from the digits", () => {
  expect(monthText("2025-04")).toBe("Apr 2025");
  expect(monthText("2026-12")).toBe("Dec 2026");
  expect(monthText("bad")).toBe("bad");
});
