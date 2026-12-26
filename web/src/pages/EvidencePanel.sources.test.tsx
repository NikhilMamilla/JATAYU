// T-UI-160..: readable sources. The panel reads its whole list in one request and says what each id points at in words;
// the id stays small and grey under them. The server's own rules for the list read are tested in
// tests/api/test_evidence_sources.py (T-API-140..150). All data here is synthetic.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { EvidenceBatch, EvidenceView } from "../api/types";
import { ApiError } from "../errors";
import styles from "../styles.css?raw";
import {
  type EvidenceClient,
  EvidencePanel,
  MAX_EVIDENCE_BATCH,
  NOT_IN_CASE,
  fieldText,
  longDate,
  rupees,
  sourceLine,
} from "./EvidencePanel";

const CASE = "CASE-T001";
const OUT = "ev:112660:T:p001:r003";
const BACK = "ev:2DE144:T:p001:r002";
const CASH = "ev:2DE144:T:p001:r003";
const PAN = "ev:3AB001:F:p001:r002";
const GONE = "ev:FFFFFF:T:p001:r001";

function view(ev: string, over: Partial<EvidenceView> = {}): EvidenceView {
  return {
    ev_id: ev,
    case_id: CASE,
    doc_id: `${CASE}-DOC-1`,
    page: 1,
    row: 3,
    kind: "T",
    extraction_source: "pdf_text",
    confidence_pct: null,
    text_excerpt: `SYNTHETIC ROW ${ev}`,
    created_run_no: 1,
    synthetic: true,
    doc_type: "BANK_STATEMENT",
    ...over,
  };
}

const ROWS: Record<string, EvidenceView> = {
  [OUT]: view(OUT, { txn_date: "2025-04-10", party: "Kavya Agencies", amount_paise: 2_50_000_00, direction: "DR" }),
  [BACK]: view(BACK, { txn_date: "2025-04-14", party: "Kavya Agencies", amount_paise: 2_45_000_00, direction: "CR" }),
  [CASH]: view(CASH, { txn_date: "2025-04-15", party: null, amount_paise: 1_00_000_50, direction: "CR" }),
  [PAN]: view(PAN, { kind: "F", doc_type: "KYC", field_name: "pan", row: 2 }),
};

function listClient(rows: Record<string, EvidenceView> = ROWS) {
  const getEvidence = vi.fn<EvidenceClient["getEvidence"]>(() => Promise.reject(new Error("one by one")));
  const getEvidenceList = vi.fn(
    (caseId: string, ids: readonly string[]): Promise<EvidenceBatch> =>
      Promise.resolve({
        case_id: caseId,
        items: ids.flatMap((ev) => (rows[ev] ? [rows[ev]] : [])),
        missing: ids.filter((ev) => !rows[ev]),
      }),
  );
  return { client: { getEvidence, getEvidenceList } as EvidenceClient, getEvidence, getEvidenceList };
}

const lines = (container: HTMLElement) =>
  Array.from(container.querySelectorAll(".evidence-ids .evidence-line")).map((n) => n.textContent);

describe("readable sources", () => {
  it("T-UI-160: the list is read in one request and the rows read aloud in order", async () => {
    const { client, getEvidence, getEvidenceList } = listClient();
    const ids = [OUT, BACK, CASH, PAN];
    const { container } = render(<EvidencePanel client={client} caseId={CASE} evIds={ids} onClose={() => {}} />);
    expect(await screen.findByRole("button", { name: "10 April 2025, Kavya Agencies, ₹2,50,000 out" })).toBeTruthy();
    expect(getEvidenceList).toHaveBeenCalledTimes(1);
    expect(getEvidenceList).toHaveBeenCalledWith(CASE, ids);
    expect(getEvidence).not.toHaveBeenCalled();
    expect(lines(container)).toEqual([
      "10 April 2025, Kavya Agencies, ₹2,50,000 out",
      "14 April 2025, Kavya Agencies, ₹2,45,000 in",
      "15 April 2025, ₹1,00,000.50 in", // no party read: none is made up
      "KYC record, PAN",
    ]);
    // the ids are technical details: on request, under the words, in their own small grey lines
    expect(container.querySelectorAll(".evidence-ids .evidence-id")).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: "Show technical details" }));
    const idLines = Array.from(container.querySelectorAll(".evidence-ids .evidence-id")).map((n) => n.textContent);
    expect(idLines).toEqual(ids);
  });

  it("T-UI-161: the card says the chosen row in words, and names whose statement it is", async () => {
    const { client } = listClient();
    render(<EvidencePanel client={client} caseId={CASE} evIds={[OUT, PAN]} onClose={() => {}} holders={new Map([[`${CASE}-DOC-1`, "SAMPURNA FOODS"]])} />);
    expect(await screen.findByText(`SYNTHETIC ROW ${OUT}`)).toBeTruthy();
    const panel = screen.getByRole("region", { name: "Evidence viewer" });
    expect(within(panel).getByRole("heading", { name: "Sampurna Foods’s statement" })).toBeTruthy();
    expect(panel.querySelector(".proof-card header p")?.textContent).toBe("₹2,50,000 out to Kavya Agencies on 10 April 2025 · Page 1, row 3 · Read from the PDF text");
    await userEvent.click(within(panel).getByRole("button", { name: "KYC record, PAN" }));
    expect(within(panel).getByRole("heading", { name: "KYC record" })).toBeTruthy();
    expect(panel.querySelector(".proof-card header p")?.textContent).toBe("PAN · Page 1, field line 2 · Read from the PDF text");
  });

  it("T-UI-162: document text in the party stays plain text, never HTML", async () => {
    const hostile = '<img src=x onerror="alert(1)">Kavya';
    const { client } = listClient({ [OUT]: { ...ROWS[OUT]!, party: hostile } });
    const { container } = render(<EvidencePanel client={client} caseId={CASE} evIds={[OUT]} onClose={() => {}} />);
    expect(await screen.findByText(/₹2,50,000 out/)).toBeTruthy();
    expect(container.querySelector(".proof-card header p")?.textContent).toContain(`out to ${hostile} on 10 April 2025`);
    expect(container.querySelector("img")).toBeNull();
  });

  it("T-UI-163: an id the server left out says it is not part of this case", async () => {
    const { client } = listClient();
    render(<EvidencePanel client={client} caseId={CASE} evIds={[GONE, OUT]} onClose={() => {}} />);
    expect(await screen.findByText(NOT_IN_CASE)).toBeTruthy();
    // the missing one is only a number; the read one is in words
    expect(screen.getByRole("button", { name: "Open evidence 1" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /^10 April 2025, Kavya Agencies/ })).toBeTruthy();
  });

  it("T-UI-164: the keyboard moves through the rows and picks one; Escape closes", async () => {
    const onClose = vi.fn();
    const { client } = listClient();
    render(<EvidencePanel client={client} caseId={CASE} evIds={[OUT, BACK, CASH]} onClose={onClose} />);
    await screen.findByText(`SYNTHETIC ROW ${OUT}`);
    await userEvent.tab(); // Show technical details
    await userEvent.tab(); // first row
    await userEvent.tab(); // second row
    expect(document.activeElement?.getAttribute("aria-label")).toBe("14 April 2025, Kavya Agencies, ₹2,45,000 in");
    await userEvent.keyboard("{Enter}");
    expect(await screen.findByText(`SYNTHETIC ROW ${BACK}`)).toBeTruthy();
    expect(document.activeElement?.getAttribute("aria-pressed")).toBe("true");
    await userEvent.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("T-UI-165: more than 50 ids are read 50 at a time, all at once", async () => {
    const ids = Array.from({ length: 60 }, (_, n) => `ev:112660:T:p001:r${String(n).padStart(3, "0")}`);
    const rows = Object.fromEntries(ids.map((ev) => [ev, view(ev)]));
    const { client, getEvidenceList } = listClient(rows);
    render(<EvidencePanel client={client} caseId={CASE} evIds={ids} onClose={() => {}} />);
    expect(await screen.findByText(`SYNTHETIC ROW ${ids[0]}`)).toBeTruthy();
    expect(getEvidenceList).toHaveBeenCalledTimes(2);
    expect(getEvidenceList.mock.calls.map((call) => call[1].length)).toEqual([MAX_EVIDENCE_BATCH, 10]);
  });

  it("T-UI-166: a failed list read can be tried again, and reads the list again", async () => {
    const { client, getEvidenceList } = listClient();
    getEvidenceList.mockRejectedValueOnce(new ApiError("E-API-006", 503, true, "req-1"));
    render(<EvidencePanel client={client} caseId={CASE} evIds={[OUT]} onClose={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: "Try again" }));
    expect(await screen.findByText(`SYNTHETIC ROW ${OUT}`)).toBeTruthy();
    expect(getEvidenceList).toHaveBeenCalledTimes(2);
  });

  it("T-UI-167: dates, amounts and field names in words", () => {
    expect(longDate("2025-04-10")).toBe("10 April 2025");
    expect(longDate("2025-12-01")).toBe("1 December 2025");
    expect(longDate("not a date")).toBe("not a date");
    expect(rupees(2_50_000_00)).toBe("₹2,50,000");
    expect(rupees(1_00_000_50)).toBe("₹1,00,000.50");
    expect(() => rupees(0.5)).toThrow(RangeError); // never a float
    expect(fieldText("pan")).toBe("PAN");
    expect(fieldText("net_profit_paise")).toBe("Net profit");
    expect(sourceLine(view(OUT, { doc_type: null }))).toBeNull(); // nothing more than where: no words made up
    expect(sourceLine(view(PAN, { kind: "F", doc_type: "UDYAM", field_name: null }))).toBe("Udyam certificate, page 1");
  });

  it("T-UI-169: every field the readers cite on the demo cases has plain words, not a code", () => {
    // the field names seen in the evidence of the three live-demo cases (kind F), Fri 25 Dec
    const seen = [
      "account_count", "bureau_score", "dpd30_12m_count", "dpd90_24m_count", "enquiries_6m_count", "history_months", "name",
      "pan", "report_date", "report_kind", "utilisation_bp", "audited", "current_maturities_ltd_paise", "depreciation_paise",
      "entity_name", "finance_cost_paise", "months_in_period", "period", "profit_after_tax_paise",
      "revenue_from_operations_paise", "cgst_paise", "filing_frequency", "filing_status", "igst_paise", "legal_name",
      "sgst_paise", "taxable_outward_paise", "date_of_birth_or_incorporation", "applicant_name", "date_of_commencement",
      "gstin", "purpose", "requested_amount_paise", "tenure_months", "date_of_incorporation", "enterprise_class", "nic_code",
      "registration_number",
    ];
    for (const field of seen) {
      const words = fieldText(field);
      expect(words, field).not.toMatch(/_|\d[a-z]|^[A-Z][a-z]?gst/); // no underscores, no "12m", no "Cgst"
    }
    expect(fieldText("dpd30_12m_count")).toBe("Payments 30+ days late, last 12 months");
    expect(fieldText("cgst_paise")).toBe("CGST");
  });

  it("T-UI-168: the id line is grey and small, by token names only", () => {
    const rule = /\.evidence-id \{([^}]*)\}/.exec(styles)?.[1] ?? "";
    expect(rule).toContain("color: var(--muted)");
    expect(rule).toContain("12px");
    expect(rule).not.toMatch(/#[0-9a-fA-F]{3,6}\b/);
  });
});

describe("money that went in a circle", () => {
  const leg = (n: number, doc: string, day: string, party: string, direction: "DR" | "CR") =>
    view(`ev:00000${n}:T:p001:r00${n}`, { doc_id: doc, txn_date: day, party, amount_paise: 3_00_000_00, direction, row: n });
  const rows = [
    leg(1, "D1", "2025-05-11", "Kavya Agencies", "DR"),
    leg(2, "D2", "2025-05-11", "Sampurna Foods Private Limited", "CR"),
    leg(3, "D2", "2025-05-15", "Evershine Impex", "DR"),
    leg(4, "D3", "2025-05-15", "Kavya Agencies", "CR"),
    leg(5, "D3", "2025-05-22", "Sampurna Foods", "DR"),
    leg(6, "D1", "2025-05-22", "Evershine Impex", "CR"),
  ];
  const ids = rows.map((r) => r.ev_id);
  const names = ["SAMPURNA FOODS", "KAVYA AGENCIES", "EVERSHINE IMPEX"];
  const holders = new Map(names.map((name, i) => [`D${i + 1}`, name]));
  const circle = { parties: names.map((label, i) => ({ label, is_applicant: i === 0 })), amount_paise: 3_00_000_00, elapsed_days: 11, trips: 1 };
  const shown = (evIds: string[]) => {
    const { client } = listClient(Object.fromEntries(rows.map((r) => [r.ev_id, r])));
    return render(<EvidencePanel client={client} caseId={CASE} evIds={evIds} onClose={() => {}} findings={[{ ev_ids: ids, money_circle: circle }]} holders={holders} />);
  };
  const cards = (container: HTMLElement) => Array.from(container.querySelectorAll(".proof-card")).map((c) => [c.querySelector(".proof-badge")?.textContent, c.querySelector("h2")?.textContent]);

  it("puts what left and what arrived on the right step, each on its own statement", async () => {
    const { container } = shown(ids);
    expect(await screen.findByRole("heading", { name: "Money that went in a circle" })).toBeTruthy();
    expect(container.querySelector(".proof-lead")?.textContent).toBe("₹3,00,000 left the business and came back to it in 11 days. Six rows in three bank statements prove it. Choose a step to see its rows.");
    const steps = screen.getAllByRole("button", { name: /^Step/ });
    expect(steps.map((b) => b.getAttribute("aria-pressed"))).toEqual(["true", "false", "false"]);
    expect(steps[1]?.textContent).toBe("Step 2 · 15 May₹3,00,000");
    expect(cards(container)).toEqual([["1. Money left", "Sampurna Foods’s statement"], ["2. Money arrived", "Kavya Agencies’s statement"]]);
    await userEvent.click(steps[2]!);
    expect(cards(container)).toEqual([["1. Money left", "Evershine Impex’s statement"], ["2. Money arrived", "Sampurna Foods’s statement"]]);
  });

  it("stays a plain list when the rows do not cover every step", async () => {
    const { container } = shown(ids.slice(0, 2));
    expect(await screen.findByRole("heading", { name: "2 transactions" })).toBeTruthy();
    expect(container.querySelector(".proof-circle")).toBeNull();
  });
});
