import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import type { SanctionsView } from "../api/types";
import { Sanctions } from "./SanctionsPage";

const entry = (n: number, over = {}): SanctionsView["items"][number] => ({
  entry_id: `LEDGER-${n}`, case_id: `CASE-${n}`, run_no: 1, business: n === 1 ? "Meruva Textiles" : "<b>Kaveri</b> Plastics", amount_paise: n * 10_00_000_00, months: 36, rate_bp: 1100, emi_paise: 65_477_44, grade: "A",
  approved_by: "officer1", approved_at: "2026-12-26T05:50:00Z", reason: "All papers fit.", memo_hash: "3f9a".padEnd(64, "0"), proposal_hash: "81c2".padEnd(64, "0"), fits: true, ...over,
});
const show = (items: SanctionsView["items"]) =>
  render(<MemoryRouter><Sanctions client={{ listSanctions: async () => ({ items, total_paise: items.reduce((n, i) => n + (i.fits ? i.amount_paise : 0), 0) }) } as never} /></MemoryRouter>);
afterEach(cleanup);

describe("the register of approved loans", () => {
  it("says that nothing was approved yet", async () => {
    show([]);
    expect(await screen.findByText("No loan has been approved yet. When an officer approves one, the entry appears here.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });
  it("counts and adds up, and says that no money moves", async () => {
    show([entry(2), entry(1)]);
    expect(await screen.findByText("2 loans approved, ₹30,00,000 in all")).toBeTruthy();
    expect(screen.getByText("This is a practice ledger. Each entry is a draft. No money moves from here.")).toBeTruthy();
    const row = screen.getAllByRole("row")[1] as HTMLElement;
    expect(row.textContent).toContain("<b>Kaveri</b> Plastics");
    for (const text of ["₹20,00,000", "36 months", "11% a year", "₹65,477.44", "A", "officer1"]) expect(within(row).getByText(text)).toBeTruthy();
  });
  it("opens one entry with its numbers and a link to the case, and changes nothing", async () => {
    show([entry(1)]);
    const open = await screen.findByRole("button", { name: "Meruva Textiles" });
    await userEvent.click(open);
    expect(open.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByText(/Tied to memo 3f9a0000… and proposal 81c20000…: if somebody changes them later, these numbers no longer fit\./)).toBeTruthy();
    expect(screen.getByText("Checked just now: both still fit.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Open the case" }).getAttribute("href")).toBe("/cases/CASE-1");
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["Meruva Textiles", "Print the credit memo"]);
  });
  it("marks a changed entry in the closed list and says that the sum leaves it out", async () => {
    show([entry(2, { fits: false }), entry(1)]);
    expect(await screen.findByText("2 loans approved, ₹10,00,000 in all")).toBeTruthy();
    expect(screen.getByText("1 loan was changed after the approval and is not in this sum.")).toBeTruthy();
    const [, bad, good] = screen.getAllByRole("row") as HTMLElement[];
    expect(within(bad!).getByText("Changed after approval")).toBeTruthy();
    expect(within(good!).queryByText("Changed after approval")).toBeNull();
  });
  it("warns when a memo or a proposal was changed afterwards", async () => {
    show([entry(1, { fits: false })]);
    await userEvent.click(await screen.findByRole("button", { name: "Meruva Textiles" }));
    expect(screen.getByRole("alert").textContent).toContain("They no longer fit");
  });
});
