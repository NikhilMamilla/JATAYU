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
const show = (items: SanctionsView["items"], admin = false) =>
  render(<MemoryRouter><Sanctions admin={admin} client={{ listSanctions: async () => ({ items, total_paise: items.reduce((n, i) => n + (i.fits ? i.amount_paise : 0), 0) }) } as never} /></MemoryRouter>);
const figure = (name: string) => screen.getByText(name, { selector: "dt" }).nextElementSibling?.textContent;
afterEach(cleanup);

describe("the register of approved loans", () => {
  it("says that nothing was approved yet", async () => {
    show([]);
    expect(await screen.findByText("No loan has been approved yet.")).toBeTruthy();
    expect(screen.getByText("When an officer approves one, the entry appears here.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });
  it("counts and adds up, and says that no money moves", async () => {
    show([entry(2), entry(1)]);
    expect(await screen.findByText("The register of approved loans. This is a practice ledger.")).toBeTruthy();
    await screen.findByRole("table");
    expect(["Loans approved", "Approved amount", "Money moved"].map(figure)).toEqual(["2", "₹30,00,000", "₹0"]);
    expect(screen.getByText("Every entry is a draft. No money moves from here.")).toBeTruthy();
    const row = screen.getAllByRole("row")[1] as HTMLElement;
    expect(row.textContent).toContain("<b>Kaveri</b> Plastics");
    for (const text of ["₹20,00,000", "36 months", "11% a year", "₹65,477.44", "A", "officer1"]) expect(within(row).getByText(text)).toBeTruthy();
  });
  it("opens one entry with its numbers, a link to the case and one to the memo, and changes nothing", async () => {
    show([entry(1)]);
    const open = await screen.findByRole("button", { name: "Details of Meruva Textiles" });
    expect(screen.queryByText("The entry")).toBeNull(); // every row starts closed
    await userEvent.click(open);
    expect(open.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByText(/^Tied to memo/).textContent).toBe("Tied to memo 3f9a0000… and proposal 81c20000…: if somebody changes them later, these numbers no longer fit.");
    expect(screen.getByText("Checked just now: both still fit.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Open the case" }).getAttribute("href")).toBe("/cases/CASE-1");
    expect(screen.getByRole("link", { name: "Print the credit memo" }).getAttribute("href")).toBe("/cases/CASE-1/memo");
    expect(screen.getAllByRole("button")).toHaveLength(1);
    await userEvent.click(screen.getByText("officer1")); // the whole row opens and closes
    expect(screen.queryByText("The entry")).toBeNull();
  });
  it("marks a changed entry in the closed list, leaves it out of the amount, and leads to it", async () => {
    show([entry(1), entry(2, { fits: false })]);
    expect((await screen.findByRole("alert")).textContent).toContain("1 entry was changed after a person approved it.");
    expect(screen.getByRole("alert").textContent).toContain("Tell the admin.");
    expect(figure("Approved amount")).toBe("₹10,00,000");
    expect(screen.getByText("The changed entry is not counted.")).toBeTruthy();
    const [, good, bad] = screen.getAllByRole("row") as HTMLElement[];
    expect(within(bad!).getByText("Changed after approval")).toBeTruthy();
    expect(within(good!).queryByText("Changed after approval")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Show me" }));
    const details = screen.getByRole("button", { name: "Details of <b>Kaveri</b> Plastics" });
    expect(details.getAttribute("aria-expanded")).toBe("true");
    expect(document.activeElement).toBe(details);
    expect(screen.getByText("Yes. This entry no longer matches what was approved.")).toBeTruthy();
  });
  it("tells an admin to find out what happened", async () => {
    show([entry(1, { fits: false })], true);
    expect((await screen.findByRole("alert")).textContent).toContain("Open the case and find out what happened.");
  });
  it("puts what was approved beside what the register says, only for the numbers that differ", async () => {
    const approved = { amount_paise: 10_00_000_00, months: 36, rate_bp: 1100, emi_paise: 65_477_44, grade: "A" };
    show([entry(1, { fits: false, amount_paise: 40_00_000_00, approved })]);
    await userEvent.click(await screen.findByRole("button", { name: "Details of Meruva Textiles" }));
    expect(screen.getByText("Amount: officer1 approved").nextElementSibling?.textContent).toBe("₹10,00,000");
    expect(screen.getByText("Amount: the register now says").nextElementSibling?.textContent).toBe("₹40,00,000");
    expect(screen.queryByText(/^EMI: /)).toBeNull();
  });
  it("never guesses what was approved when no copy proves it", async () => {
    show([entry(1, { fits: false, approved: null })]);
    await userEvent.click(await screen.findByRole("button", { name: "Details of Meruva Textiles" }));
    expect(screen.getByText("What was approved cannot be shown, because the stored proposal was changed too.")).toBeTruthy();
    expect(screen.queryByText(/: .* approved$/, { selector: "dt" })).toBeNull();
  });
});
