// The nine kinds of document, in the order an officer uploads them: which ones an approval needs, what each one tells
// the agents, and what happens without it. The six required ones were found by taking one document at a time out of a
// case that can be approved and running the real agents (tests/orchestrator/test_required_documents.py). If that test
// changes, change this list.
import type { DocType } from "../api/types";

export type CaseDocType = Exclude<DocType, "UNKNOWN">;

export interface DocumentKind {
  type: CaseDocType;
  name: string;
  required: boolean;
  tells: string;
  without: string;
  /** How far reading it from an uploaded file is today. */
  uploads: string;
}

export const DOCUMENT_KINDS: readonly DocumentKind[] = [
  { type: "BANK_STATEMENT", name: "Bank statement", required: true, tells: "What money really came in and went out", without: "The case stops at the first step", uploads: "Read: our layout and six styles Indian banks print. Every row must add up" },
  { type: "FINANCIAL_STATEMENTS", name: "Financial statements", required: true, tells: "How much cash is free to repay a loan", without: "No loan can be worked out", uploads: "Read, in our own layout" },
  { type: "KYC", name: "KYC record", required: true, tells: "Who the business is", without: "No grade, and four hard rules do not pass", uploads: "Read, in our own layout" },
  { type: "UDYAM", name: "Udyam certificate", required: true, tells: "That it is a registered small business, and its type", without: "Two hard rules do not pass", uploads: "Read, in our own layout" },
  { type: "LOAN_APPLICATION", name: "Loan application", required: true, tells: "How much it asks for, and for how long", without: "No loan and no grade", uploads: "Read, in our own layout" },
  { type: "BUREAU_REPORT", name: "Credit bureau report", required: false, tells: "How it repaid earlier loans", without: "Fewer points: a clean case drops from grade A to B", uploads: "Read, in our own layout" },
  { type: "GST_RETURN_3B", name: "GST return (GSTR-3B)", required: true, tells: "The sales it told the tax office", without: "Sales cannot be compared, so the case is blocked", uploads: "Read, in our own layout" },
  { type: "ITR", name: "Income tax return", required: false, tells: "The income it told the tax office", without: "No change today", uploads: "Stored, not read yet" },
  { type: "GST_RETURN_1", name: "GST return (GSTR-1)", required: false, tells: "Its sales, bill by bill", without: "No change today", uploads: "Stored, not read yet" },
];

/** The documents of a demo case that was loaded as data: there are samples to look at, but no file to read, so the agents
 * cannot run on it again. */
export function isLoadedData(documents: readonly { file?: string | null }[]): boolean {
  return documents.some((d) => d.file === "SAMPLE") && !documents.some((d) => d.file === "UPLOADED");
}

export const REQUIRED_KINDS = DOCUMENT_KINDS.filter((k) => k.required);
export const OPTIONAL_KINDS = DOCUMENT_KINDS.filter((k) => !k.required);

export function documentName(type: string): string {
  return DOCUMENT_KINDS.find((k) => k.type === type)?.name ?? "Unknown document";
}

/** Said wherever a run could start: the server starts one without this paper, but nobody could decide such a case (R-RS-04). */
export const NO_APPLICATION = "Upload the loan application first. Without it there is no loan to work out.";

/** The required kinds that are not among `types`. */
export function missingKinds(types: Iterable<string>): DocumentKind[] {
  const here = new Set(types);
  return REQUIRED_KINDS.filter((k) => !here.has(k.type));
}
