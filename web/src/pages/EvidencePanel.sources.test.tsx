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
    expect(await screen.findByRole("button", { name: `10 April 2025, Kavya Agencies, ₹2,50,000 out (evidence ${OUT})` })).toBeTruthy();
    expect(getEvidenceList).toHaveBeenCalledTimes(1);
    expect(getEvidenceList).toHaveBeenCalledWith(CASE, ids);
    expect(getEvidence).not.toHaveBeenCalled();
    expect(lines(container)).toEqual([
      "10 April 2025, Kavya Agencies, ₹2,50,000 out",
      "14 April 2025, Kavya Agencies, ₹2,45,000 in",
      "15 April 2025, ₹1,00,000.50 in", // no party read: none is made up
      "KYC record, PAN",
    ]);
    // the id is still there, under the words, in its own small grey line
    const idLines = Array.from(container.querySelectorAll(".evidence-ids .evidence-id")).map((n) => n.textContent);
    expect(idLines).toEqual(ids);
  });

  it("T-UI-161: the chosen row says it in words, and its id sits small at the bottom", async () => {
    const { client } = listClient();
    const { container } = render(<EvidencePanel client={client} caseId={CASE} evIds={[OUT, PAN]} onClose={() => {}} />);
    expect(await screen.findByText(`SYNTHETIC ROW ${OUT}`)).toBeTruthy();
    const panel = screen.getByRole("complementary", { name: "Evidence viewer" });
    expect(panel.querySelector(".evidence-says")?.textContent).toBe("10 April 2025, Kavya Agencies, ₹2,50,000 out");
    const last = panel.lastElementChild;
    expect(last?.className).toBe("evidence-id");
    expect(last?.textContent).toBe(OUT);

    await userEvent.click(within(panel).getByRole("button", { name: `KYC record, PAN (evidence ${PAN})` }));
    expect(panel.querySelector(".evidence-says")?.textContent).toBe("KYC record, PAN");
    expect(container.querySelectorAll("aside.card")).toHaveLength(1);
  });

  it("T-UI-162: document text in the party stays plain text, never HTML", async () => {
    const hostile = '<img src=x onerror="alert(1)">Kavya';
    const { client } = listClient({ [OUT]: { ...ROWS[OUT]!, party: hostile } });
    const { container } = render(<EvidencePanel client={client} caseId={CASE} evIds={[OUT]} onClose={() => {}} />);
    expect(await screen.findByText(`10 April 2025, ${hostile}, ₹2,50,000 out`, { selector: ".evidence-line" })).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
  });

  it("T-UI-163: an id the server left out says it is not part of this case", async () => {
    const { client } = listClient();
    render(<EvidencePanel client={client} caseId={CASE} evIds={[GONE, OUT]} onClose={() => {}} />);
    expect(await screen.findByText(NOT_IN_CASE)).toBeTruthy();
    // the missing id keeps its plain id line; the read one is in words
    expect(screen.getByRole("button", { name: `Open evidence ${GONE}` })).toBeTruthy();
    expect(screen.getByRole("button", { name: /^10 April 2025, Kavya Agencies/ })).toBeTruthy();
  });

  it("T-UI-164: the keyboard moves through the rows and picks one; Escape closes", async () => {
    const onClose = vi.fn();
    const { client } = listClient();
    render(<EvidencePanel client={client} caseId={CASE} evIds={[OUT, BACK, CASH]} onClose={onClose} />);
    await screen.findByText(`SYNTHETIC ROW ${OUT}`);
    await userEvent.tab(); // Close
    await userEvent.tab(); // first row
    await userEvent.tab(); // second row
    expect(document.activeElement?.getAttribute("aria-label")).toBe(`14 April 2025, Kavya Agencies, ₹2,45,000 in (evidence ${BACK})`);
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
