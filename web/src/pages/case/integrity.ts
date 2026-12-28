// The "Document checks" panel, worked out from what the case already sends: the documents of the run, the findings of
// the review and the brief's "used in another case". It decides nothing and checks nothing itself. A check that did not
// run is "Not checked", and one that ran on part of a file is "Could not tell": neither is ever shown as "Passed".
import type { BriefView, FindingView, WorkflowView } from "../../api/types";
import { findingSentence } from "../../lib/words";

export type Word = "Passed" | "Look at this" | "Could not tell" | "Not checked";

export interface Cell {
  word: Word;
  why: string;
  ev: string[];
}

export const CHECKS = [
  { id: "read", name: "Read fully" },
  { id: "balance", name: "Balances add up" },
  { id: "hidden", name: "Hidden text" },
  { id: "edited", name: "Signs of editing" },
  { id: "seen", name: "Same file seen before" },
  { id: "match", name: "Names and numbers match" },
] as const;

export type CheckId = (typeof CHECKS)[number]["id"];
type Doc = WorkflowView["documents"][number];
type Reuse = BriefView["reuse"][number];

const HIDDEN = new Set(["HIDDEN_TEXT", "INJECTION_PHRASE", "ACTIVE_CONTENT"]);
const EDITED = new Set(["TAMPER_METADATA"]);
const MATCH = new Set(["KYC_IDENTITY_MISMATCH", "KYC_IDENTITY_POSSIBLE", "UDYAM_INVALID", "GST_BANK_MISMATCH", "FS_MISMATCH", "ITR_MISMATCH", "GST_1_3B_MISMATCH"]);
/** Which papers each paper is compared with, as the agents do it today:
 * - KYC record: name and PAN against the loan application (credit step, `KYC_MATCH`; the bureau report and the
 *   application's GSTIN are optional extras of the same check).
 * - Udyam certificate: name and PAN against the applicant's KYC record (credit step, `UDYAM_VALID`).
 * - GST return (GSTR-3B): sales against the credits of the business's own bank statements (fraud step, GST against
 *   bank), and so a bank statement of the business against the GST return.
 * Financial statements are compared with nothing (no agent raises `FS_MISMATCH`), so they are not in this list. */
const COMPARED_WITH: Readonly<Record<string, readonly string[]>> = {
  KYC: ["LOAN_APPLICATION"],
  UDYAM: ["KYC"],
  GST_RETURN_3B: ["BANK_STATEMENT"],
  BANK_STATEMENT: ["GST_RETURN_3B"],
};
/** The metric in which the agents say whether the comparison of a paper could be made. */
const METRIC_OF: Readonly<Record<string, string>> = { KYC: "KYC_MATCH", UDYAM: "UDYAM_VALID", GST_RETURN_3B: "BANK_TO_GST_RATIO", BANK_STATEMENT: "BANK_TO_GST_RATIO" };
const UNREAD: Record<string, string> = {
  FAILED: "The file could not be read.",
  REJECTED: "The file was refused by the safety check.",
  NEEDS_PASSWORD: "The file needs a password.",
};

/** "ev:AB12CD:T:p001:r002" -> "AB12CD": the first six characters of the file's hash, the same in every id of a file. */
export function fileOf(evId: string): string | null {
  return /^ev:([0-9A-F]{6}):/.exec(evId)?.[1] ?? null;
}

/** One evidence id per file that a finding or a reused statement points at: enough to learn which document it is. */
export function idsToLookUp(findings: readonly FindingView[], reuse: readonly Reuse[]): string[] {
  const one = new Map<string, string>();
  for (const ev of [...findings.flatMap((f) => f.ev_ids), ...reuse.flatMap((r) => (r.statement_ev_id ? [r.statement_ev_id] : []))]) {
    const file = fileOf(ev);
    if (file && !one.has(file)) one.set(file, ev);
  }
  return [...one.values()];
}

export interface Facts {
  /** The review's findings; null while there is no review yet. */
  findings: readonly FindingView[] | null;
  /** The brief's "used in another case"; null when the brief could not be read. */
  reuse: readonly Reuse[] | null;
  /** File (the first six characters of its hash) -> doc id, from the evidence rows. */
  docOfFile: ReadonlyMap<string, string>;
  /** The agents whose step is DONE in this run. */
  stepsDone: ReadonlySet<string>;
  /** How many documents of each type the case has: a reused paper with no evidence id is placed by its type only when
   * the case has one paper of that type. */
  ofType: ReadonlyMap<string, number>;
  /** Every document of the run: a paper is compared only with others that are here and were read. */
  documents: readonly Doc[];
  /** Metrics the agents could not work out in full (status not OK): a comparison they could not make. */
  unsure: ReadonlySet<string>;
}

/** A bank statement of the business itself (not of an owner or another party): only those are set against GST. */
const ownBank = (d: Doc) => d.doc_type === "BANK_STATEMENT" && (!d.holder_role || d.holder_role === "APPLICANT");

function mine(doc: Doc, facts: Facts, codes: (code: string) => boolean): FindingView[] {
  return (facts.findings ?? []).filter(
    (f) => f.agent !== "policy" && codes(f.code) && f.ev_ids.some((ev) => facts.docOfFile.get(fileOf(ev) ?? "") === doc.doc_id),
  );
}

const cell = (word: Word, why: string, ev: string[] = []): Cell => ({ word, why, ev });
const said = (found: FindingView[], otherwise: string) => (found[0] ? findingSentence(found[0].text) : otherwise);
const evOf = (found: FindingView[]) => [...new Set(found.flatMap((f) => f.ev_ids))];

export function checksFor(doc: Doc, facts: Facts): Record<CheckId, Cell> {
  if (facts.findings === null) {
    const wait = cell("Not checked", "The agents have not finished this run.");
    return { read: wait, balance: wait, hidden: wait, edited: wait, seen: wait, match: wait };
  }
  const status = doc.read_status ?? null;
  const read = status === "PARSED" || status === "PARTIAL";
  const bank = doc.doc_type === "BANK_STATEMENT";
  const notRead = status === null ? cell("Not checked", "The file was not read in this run.") : null;
  const failedParts = mine(doc, facts, (c) => c === "EXTRACTION_FAILED");
  const partsMissing = failedParts.filter((f) => f.severity !== "LOW" && f.severity !== "INFO");

  const readCell = notRead ?? (status === "PARSED" ? cell("Passed", "Every page was read.") : status === "PARTIAL" ? cell("Look at this", "Part of the file could not be read and was not used.", evOf(failedParts)) : cell("Look at this", UNREAD[status ?? ""] ?? "The file was not read.", evOf(failedParts)));

  const scanned = (codes: Set<string>, none: string): Cell => {
    if (notRead) return notRead;
    if (status === "REJECTED" || status === "NEEDS_PASSWORD") return cell("Not checked", "The file was not opened, so it was not looked through.");
    const found = mine(doc, facts, (c) => codes.has(c));
    if (found.length > 0) return cell("Look at this", said(found, "Found in this file."), evOf(found));
    if (!read || partsMissing.length > 0) return cell("Could not tell", "Part of the file could not be looked through.", evOf(partsMissing));
    return cell("Passed", none);
  };

  const balance = (): Cell => {
    if (!bank) return cell("Not checked", "Only a bank statement has a running balance.");
    if (notRead) return notRead;
    if (!read) return cell("Could not tell", "The statement was not read.");
    const breaks = mine(doc, facts, (c) => c === "BALANCE_BREAK");
    if (breaks.length > 0) return cell("Look at this", said(breaks, "A balance does not add up."), evOf(breaks));
    const gaps = mine(doc, facts, (c) => c === "PERIOD_GAP");
    if (gaps.length > 0) return cell("Could not tell", said(gaps, "Days are missing before this statement."), evOf(gaps));
    if (status === "PARTIAL") return cell("Could not tell", "Some rows could not be read, so not every balance could be checked.", evOf(failedParts));
    if (failedParts.length > 0) return cell("Could not tell", "No opening balance is printed, so the first row could not be checked.", evOf(failedParts));
    return cell("Passed", "Every row and every printed total adds up, and it follows the statement before it when there is one.");
  };

  const seen = (): Cell => {
    if (facts.reuse === null) return notRead ?? cell("Could not tell", "The comparison with other cases could not be read.");
    const warnings = facts.reuse.filter((r) => !r.same_business); // the same business with a second case is not a warning
    const placed = (r: Reuse) =>
      r.statement_ev_id ? facts.docOfFile.get(fileOf(r.statement_ev_id) ?? "") === doc.doc_id : r.doc_type === doc.doc_type && facts.ofType.get(doc.doc_type) === 1;
    const hits = warnings.filter(placed);
    if (hits.length > 0) return cell("Look at this", `Also used in ${[...new Set(hits.map((r) => r.other_name))].join(", ")}.`, [...new Set(hits.flatMap((r) => (r.statement_ev_id ? [r.statement_ev_id] : [])))]);
    if (notRead) return notRead;
    if (warnings.some((r) => !r.statement_ev_id && r.doc_type === doc.doc_type)) return cell("Could not tell", "A paper of this kind was used in another case, and it is not known which one.");
    if (!read) return cell("Could not tell", "Only the file itself was compared: the paper inside could not be read.");
    return cell("Passed", "Not seen in another case.");
  };

  const match = (): Cell => {
    const found = mine(doc, facts, (c) => MATCH.has(c));
    if (found.length > 0) return cell("Look at this", said(found, "It does not agree with another paper."), evOf(found));
    const partners = COMPARED_WITH[doc.doc_type];
    if (!partners) return cell("Not checked", "This paper is not compared with the others.");
    if (notRead) return notRead;
    if (!read) return cell("Could not tell", "The file was not read, so it could not be compared.");
    if (bank && !ownBank(doc)) return cell("Not checked", "Only the business's own bank statements are compared with the GST return.");
    if (!facts.stepsDone.has("credit_risk") || !facts.stepsDone.has("fraud")) return cell("Not checked", "The comparison has not run yet.");
    const others = facts.documents.filter((d) => d.doc_id !== doc.doc_id && partners.includes(d.doc_type) && (d.doc_type !== "BANK_STATEMENT" || ownBank(d)));
    if (others.length === 0) return cell("Could not tell", "There was no other paper to compare it with.");
    if (!others.some((d) => d.read_status === "PARSED" || d.read_status === "PARTIAL")) return cell("Could not tell", "The paper to compare it with could not be read.");
    if (facts.unsure.has(METRIC_OF[doc.doc_type] ?? "")) return cell("Could not tell", "The agents could not make every comparison for this paper.");
    return cell("Passed", "The names and numbers agree with the other papers.");
  };

  return {
    read: readCell,
    balance: balance(),
    hidden: scanned(HIDDEN, "No hidden text was found."),
    edited: scanned(EDITED, "No signs of editing were found."),
    seen: seen(),
    match: match(),
  };
}
