import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { ApiError } from "../../errors";
import { StressTest } from "./StressTest";

const LAKH = 1_00_000_00;
const RATE = "The rate change is added to the rate for this grade and applies to the new loan only.";
const COSTS = "Costs are taken as one year of sales seen in the bank, less the yearly free cash.";
const NOTE = "A sum on the side. It does not change the proposal, the decision or any finding.";

// The hand-worked case of tests/assistant/test_stress.py: Rs 20 lakh over 36 months at 11%.
const TODAY = { rate_bps: 1100, free_paise: 40 * LAKH, emi_paise: 6547744, cover_text: "2.24", fits_cover: true, largest_paise: 43 * LAKH };

function view(over: Record<string, unknown> = {}) {
  return {
    amount_paise: 20 * LAKH, months: 36, rate_change_bps: 0, cost_rise_pct: 0,
    today: TODAY, stressed: TODAY, cover_needed: "1.25", costs_paise: 80 * LAKH, extra_cost_paise: 0,
    failing: [], blocked: false, assumptions: [RATE, COSTS], note: NOTE, ev_ids: ["ev:M:CFADS"],
    ...over,
  };
}

function show(getStress: unknown) {
  const onEvidence = vi.fn();
  render(<StressTest caseId="C1" amountPaise={20 * LAKH} months={36} capPaise={50 * LAKH} client={{ getStress } as never} onEvidence={onEvidence} />);
  return onEvidence;
}

test("zero stress shows today twice, says no rule fails, and writes the assumptions out", async () => {
  const get = vi.fn().mockResolvedValue(view());
  const onEvidence = show(get);
  const table = await screen.findByRole("table", { name: "₹20,00,000 over 36 months" });
  expect(get).toHaveBeenCalledWith("C1", 20 * LAKH, 36, 0, 0);
  const rows = within(table).getAllByRole("row").map((r) => r.textContent);
  expect(rows[0]).toBe("FigureTodayUnder stress");
  expect(rows[1]).toBe("Rate on the new loan11% a year11% a year");
  expect(rows[3]).toBe("EMI each month₹65,477.44₹65,477.44");
  expect(rows[4]).toBe("Cash covers the debt2.24 times2.24 times");
  expect(screen.getByText(/No rule that this sum checks would fail/)).toBeTruthy();
  expect(screen.getByText(RATE)).toBeTruthy();
  expect(screen.getByText(COSTS)).toBeTruthy();
  expect(screen.getByText(NOTE, { exact: false })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /1 / }));
  expect(onEvidence).toHaveBeenCalledWith(["ev:M:CFADS"]);
});

test("the sliders ask again with the rate change and the cost rise", async () => {
  const get = vi.fn().mockResolvedValue(view());
  show(get);
  await screen.findByRole("table");
  fireEvent.change(screen.getByRole("slider", { name: "Rate up by, in basis points" }), { target: { value: "300" } });
  fireEvent.change(screen.getByRole("slider", { name: "Costs up by, in percent" }), { target: { value: "10" } });
  await waitFor(() => expect(get).toHaveBeenLastCalledWith("C1", 20 * LAKH, 36, 300, 10));
});

test("names the rule that would fail under stress, and the extra cost", async () => {
  const stressed = { ...TODAY, rate_bps: 1700, free_paise: 20 * LAKH, emi_paise: 7130546, cover_text: "1.07", fits_cover: false, largest_paise: 22 * LAKH };
  const failing = [{ rule_id: "POL-DSCR-001", reason: "Cash must cover the debt.", needed: "GTE 1.25", fails_today: false }];
  show(vi.fn().mockResolvedValue(view({ rate_change_bps: 600, cost_rise_pct: 25, stressed, extra_cost_paise: 20 * LAKH, failing })));
  const rule = await screen.findByText(/Cover after the loan would fail/);
  expect(rule.closest("li")?.textContent).toBe("Cover after the loan would fail: Cash must cover the debt. It needs 1.25 or more.");
  expect(screen.getByText("Costs up by 25%: ₹20,00,000 more a year, on costs of ₹80,00,000 a year.")).toBeTruthy();
  const cover = within(screen.getByRole("table")).getAllByRole("row")[4]!;
  expect(cover.textContent).toBe("Cash covers the debt2.24 times1.07 times");
  expect(within(cover).getByText("1.07 times").className).toBe("tools-no");
});

test("a rule that fails already today says so", async () => {
  const failing = [{ rule_id: "POL-AMT-001", reason: "The loan stays under the cap.", needed: "LTE 500000000", fails_today: true }];
  show(vi.fn().mockResolvedValue(view({ failing, blocked: true })));
  expect(await screen.findByText(/It fails today too, without any stress/)).toBeTruthy();
  expect(screen.getByText("The case stays blocked whatever the stress is.")).toBeTruthy();
});

test("unknown costs: no cost line, and the assumption says no cost rise was applied", async () => {
  const unknown = "The sales of an average month are not known, so the costs are not known and no cost rise was applied.";
  show(vi.fn().mockResolvedValue(view({ cost_rise_pct: 20, costs_paise: null, assumptions: [RATE, unknown] })));
  expect(await screen.findByText(unknown)).toBeTruthy();
  expect(screen.queryByText(/Costs up by 20%:/)).toBeNull();
});

test("shows nothing when the yearly cash is not known, and the error otherwise", async () => {
  const { unmount } = render(<StressTest caseId="C1" amountPaise={20 * LAKH} months={36} capPaise={50 * LAKH} client={{ getStress: vi.fn().mockRejectedValue(new ApiError("E-API-008", 409, false, null, {})) } as never} onEvidence={() => {}} />);
  await waitFor(() => expect(screen.queryByText("What if the rate or the costs go up?")).toBeNull());
  unmount();
  show(vi.fn().mockRejectedValue(new ApiError("E-NET-001", 0, true, null, {})));
  await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
  expect(screen.queryByRole("table")).toBeNull();
});
