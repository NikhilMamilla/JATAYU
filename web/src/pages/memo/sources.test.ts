import { describe, expect, it } from "vitest";

import type { EvidenceView } from "../../api/types";
import { numberSources } from "./sources";

const row = (n: number, over: Partial<EvidenceView> = {}): EvidenceView => ({
  ev_id: `ev:AAAAAA:T:p001:r${String(n).padStart(3, "0")}`, case_id: "C", doc_id: "D1", page: 1, row: n, kind: "T", extraction_source: "pdf_text", text_excerpt: "",
  created_run_no: 1, synthetic: true, doc_type: "BANK_STATEMENT", txn_date: `2025-04-${String(n).padStart(2, "0")}`, party: `Party ${n}`, amount_paise: 1000_00, direction: "CR", ...over,
});
const pan = row(1, { ev_id: "ev:BBBBBB:F:p001:r001", doc_id: "D2", kind: "F", doc_type: "KYC", field_name: "pan", txn_date: null, amount_paise: null, direction: null, party: null });
const views = new Map([pan, ...[1, 2, 3, 4, 5, 6].map((n) => row(n))].map((v) => [v.ev_id, v]));
const T = [1, 2, 3, 4, 5, 6].map((n) => row(n).ev_id);

describe("the numbered list of sources", () => {
  it("numbers each source once, also when it is used again", () => {
    const s = numberSources(views);
    expect(s.numbers([T[0]!, pan.ev_id])).toEqual([1, 2]);
    expect(s.numbers([pan.ev_id])).toEqual([2]);
    expect(s.list()).toEqual(["1 April 2025, Party 1, ₹1,000 in, bank statement", "KYC record, PAN"]);
  });
  it("joins many rows of one paper into one line with the first and the last day", () => {
    const s = numberSources(views);
    expect(s.numbers(T)).toEqual([1]);
    expect(s.numbers([...T].reverse())).toEqual([1]);
    expect(s.list()).toEqual(["Bank statement, 6 rows from 1 April 2025 to 6 April 2025"]);
  });
  it("lists every row for a finding", () => {
    const s = numberSources(views);
    expect(s.numbers(T, true)).toEqual([1, 2, 3, 4, 5, 6]);
  });
  it("says so when a source could not be read", () => {
    const s = numberSources(views);
    expect(s.numbers(["ev:CCCCCC:F:p001:r001"])).toEqual([1]);
    expect(s.list()).toEqual(["A source that could not be read (ev:CCCCCC:F:p001:r001)"]);
  });
});
