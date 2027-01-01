import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { ApiError } from "../../errors";
import { FOOTER, IntegrityPanel } from "./IntegrityPanel";
import { checksFor, type Facts } from "./integrity";

const BANK = "ev:AAAAAA:T:p001:r004";
const BANK_PAGE = "ev:AAAAAA:P:p001:r000";
const KYC_FIELD = "ev:BBBBBB:F:p001:r002";

const doc = (doc_id: string, doc_type: string, read_status: string | null) => ({ doc_id, doc_type, read_status, page_count: 1, file: "UPLOADED" as const });
const DONE = ["intake", "credit_risk", "fraud"].map((agent) => ({ agent, state: "DONE" as const }));
const workflow = (documents: ReturnType<typeof doc>[]) => ({ documents, steps: DONE }) as never;
const finding = (code: string, ev: string[], severity = "HIGH", text = `${code} text`) => ({ finding_id: code, code, agent: "intake", severity, text, ev_ids: ev }) as never;
const reused = (statement_ev_id: string | null, over: object = {}) => ({ other_case_id: "C2", other_name: "Ganga", how: "SAME_FILE", doc_type: "BANK_STATEMENT", same_business: false, statement_ev_id, ...over }) as never;
const packet = (findings: never[], metrics: unknown[] = []) => ({ findings, metrics }) as never;
const brief = (reuse: unknown[] = []) => ({ reuse }) as never;
const lookup = vi.fn(async () => ({ case_id: "C1", missing: [], items: [{ ev_id: BANK, doc_id: "D-BANK" }, { ev_id: KYC_FIELD, doc_id: "D-KYC" }] }));

function show(props: Partial<Parameters<typeof IntegrityPanel>[0]> = {}) {
  const onEvidence = vi.fn();
  render(
    <IntegrityPanel
      caseId="C1"
      workflow={workflow([doc("D-BANK", "BANK_STATEMENT", "PARSED"), doc("D-KYC", "KYC", "PARSED")])}
      packet={packet([finding("BALANCE_BREAK", [BANK]), finding("KYC_IDENTITY_MISMATCH", [KYC_FIELD])])}
      brief={brief()}
      client={{ getEvidenceList: lookup } as never}
      onEvidence={onEvidence}
      {...props}
    />,
  );
  return onEvidence;
}

const row = (name: string) => within(screen.getByRole("row", { name: new RegExp(`^${name}`) }));

test("shows one row for each document, one word for each check, and the footer", async () => {
  show();
  expect(await screen.findByRole("row", { name: /^Bank statement/ })).toBeTruthy();
  const bank = row("Bank statement");
  expect(bank.getByRole("button", { name: /^Look at this: Balances add up, Bank statement/ })).toBeTruthy();
  expect(bank.getAllByText("Passed").length).toBeGreaterThan(0);
  expect(row("KYC record").getByRole("button", { name: /^Look at this: Names and numbers match, KYC record/ })).toBeTruthy();
  expect(row("KYC record").getAllByText("Not checked").length).toBeGreaterThan(0); // no running balance, not compared across cases
  expect(screen.getByText(FOOTER)).toBeTruthy();
});

test("bank statements of different holders are told apart, as in the list above", async () => {
  const own = { ...doc("D-BANK", "BANK_STATEMENT", "PARSED"), holder_role: "APPLICANT", holder_label: null };
  const other = { ...doc("D-BANK2", "BANK_STATEMENT", "PARSED"), holder_role: "RELATED_ENTITY", holder_label: "KAVYA AGENCIES" };
  show({ workflow: workflow([own, other] as never) });
  await screen.findByText("Kavya Agencies");
  expect(screen.getAllByRole("rowheader").map((h) => h.textContent)).toEqual(["Bank statement the business's own", "Bank statement Kavya Agencies"]);
});

test("a click on a check opens its evidence with the page's own handler", async () => {
  const onEvidence = show();
  await userEvent.click(await screen.findByRole("button", { name: /^Look at this: Balances add up/ }));
  expect(onEvidence).toHaveBeenCalledWith([BANK]);
});

test("a file that could not be read is something to look at, and nothing else on it passes", async () => {
  show({ workflow: workflow([doc("D-BANK", "BANK_STATEMENT", "FAILED")]), packet: packet([]) });
  const bank = within(await screen.findByRole("row", { name: /^Bank statement/ }));
  expect(bank.getByText("Look at this")).toBeTruthy();
  expect(bank.queryByText("Passed")).toBeNull();
  expect(bank.getAllByText("Could not tell").length).toBe(5);
});

test("with no review yet there is no table and nothing passes", () => {
  show({ packet: null });
  expect(screen.getByText(/once the agents have read the papers/)).toBeTruthy();
  expect(screen.queryByRole("table")).toBeNull();
  expect(screen.queryByText("Passed")).toBeNull();
});

test("a case with no documents says so", () => {
  show({ workflow: workflow([]) });
  expect(screen.getByText(/No document has been added/)).toBeTruthy();
});

test("when the evidence can't be read it says so instead of guessing", async () => {
  show({ client: { getEvidenceList: vi.fn(async () => { throw new ApiError("E-NET-002", 0, false, null); }) } as never });
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(screen.queryByText("Passed")).toBeNull();
});

test("an analyst sees the same panel: it is a read, nothing is hidden or asked", async () => {
  show(); // the panel takes no role: what an analyst opens is what an officer opens
  expect(await screen.findByRole("table", { name: "Each check for each document" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: /approve|reject|send back/i })).toBeNull();
});

// ---- the rules, one word at a time

const facts = (over: Partial<Facts> = {}): Facts => ({ findings: [], reuse: [], docOfFile: new Map([["AAAAAA", "D-BANK"]]), stepsDone: new Set(["credit_risk", "fraud"]), ofType: new Map([["BANK_STATEMENT", 1]]), documents: [bank(), gst()], unsure: new Set(), ...over });
const bank = (status: string | null = "PARSED") => doc("D-BANK", "BANK_STATEMENT", status);

test("Passed: a clean statement that was read, looked through and compared", () => {
  const got = checksFor(bank(), facts());
  expect(Object.values(got).map((c) => c.word)).toEqual(["Passed", "Passed", "Passed", "Passed", "Passed", "Passed"]);
});

test("Look at this: a carry-forward break, hidden text and a statement used in another case", () => {
  const got = checksFor(bank(), facts({
    findings: [finding("BALANCE_BREAK", [BANK]), finding("HIDDEN_TEXT", ["ev:AAAAAA:S:p000:r001"])],
    reuse: [reused(BANK_PAGE)],
  }));
  expect([got.balance.word, got.hidden.word, got.seen.word]).toEqual(["Look at this", "Look at this", "Look at this"]);
  expect(got.seen.why).toBe("Also used in Ganga.");
});

test("Look at this: a statement nearly the same as one in another case, and calm for the same business (H5)", () => {
  const near = { how: "NEARLY_SAME", detail: "13 of 14" };
  const got = checksFor(bank(), facts({ reuse: [reused(BANK_PAGE, near)] }));
  expect([got.seen.word, got.seen.why]).toEqual(["Look at this", "Also used in Ganga."]);
  expect(checksFor(bank(), facts({ reuse: [reused(BANK_PAGE, { ...near, same_business: true })] })).seen.word).toBe("Passed");
});

test("Could not tell: a gap before the statement, no opening balance, or a reused statement that can't be placed", () => {
  expect(checksFor(bank(), facts({ findings: [finding("PERIOD_GAP", [BANK_PAGE], "MEDIUM")] })).balance.word).toBe("Could not tell");
  expect(checksFor(bank(), facts({ findings: [finding("EXTRACTION_FAILED", [BANK_PAGE], "LOW")] })).balance.word).toBe("Could not tell");
  const two = facts({ reuse: [reused(null)], ofType: new Map([["BANK_STATEMENT", 2]]) });
  expect(checksFor(bank(), two).seen.word).toBe("Could not tell"); // two statements: which one is not known
  expect(checksFor(bank(), facts({ reuse: [reused(null)] })).seen.word).toBe("Look at this"); // the only one
  expect(checksFor(bank(), facts({ reuse: [reused(BANK_PAGE, { same_business: true })] })).seen.word).toBe("Passed"); // a calm line, not a warning
});

test("Not checked: never Passed for a check that did not run", () => {
  expect(Object.values(checksFor(bank(null), facts())).every((c) => c.word === "Not checked")).toBe(true);
  expect(Object.values(checksFor(bank(), facts({ findings: null }))).every((c) => c.word === "Not checked")).toBe(true);
  expect(checksFor(bank(), facts({ stepsDone: new Set() })).match.word).toBe("Not checked");
  expect(checksFor(doc("D-B", "BUREAU_REPORT", "PARSED"), facts()).balance.word).toBe("Not checked");
  expect(checksFor(doc("D-B", "BANK_STATEMENT", "NEEDS_PASSWORD"), facts()).hidden.word).toBe("Not checked");
});

test("a part that could not be read stops hidden text and editing from passing", () => {
  const got = checksFor(bank("PARTIAL"), facts({ findings: [finding("EXTRACTION_FAILED", [BANK_PAGE])] }));
  expect([got.read.word, got.hidden.word, got.edited.word, got.balance.word]).toEqual(["Look at this", "Could not tell", "Could not tell", "Could not tell"]);
});

// "Names and numbers match" is Passed only when a paper it is compared with was read in this run (hansika-2).
const gst = (status: string | null = "PARSED") => doc("D-GST", "GST_RETURN_3B", status);
const GST_FIELD = "ev:CCCCCC:F:p001:r005";

test("match: a bank statement with no other paper could not be compared", () => {
  const got = checksFor(bank(), facts({ documents: [bank()] })).match;
  expect(got).toEqual({ word: "Could not tell", why: "There was no other paper to compare it with.", ev: [] });
});

test("match: a bank statement and a GST return, both read, no finding: Passed", () => {
  const both = facts({ documents: [bank(), gst()] });
  expect(checksFor(bank(), both).match.word).toBe("Passed");
  expect(checksFor(gst(), both).match.word).toBe("Passed");
});

test("match: the GST return could not be read, so the statement could not be compared", () => {
  const got = checksFor(bank(), facts({ documents: [bank(), gst("FAILED")] })).match;
  expect(got.word).toBe("Could not tell");
  expect(got.why).toBe("The paper to compare it with could not be read.");
});

test("match: a mismatch finding is still something to look at, with its source", () => {
  const mismatch = finding("GST_BANK_MISMATCH", [BANK, GST_FIELD]);
  const got = checksFor(bank(), facts({ documents: [bank()], findings: [mismatch] })).match;
  expect(got).toEqual({ word: "Look at this", why: "GST_BANK_MISMATCH text", ev: [BANK, GST_FIELD] });
});

test("match: a gap between GST and bank is said in plain words, not in codes", () => {
  const gap = finding("GST_BANK_MISMATCH", [BANK, GST_FIELD], "HIGH", "GST against bank for FY2025-26-Q1: 1863 bp apart, tolerance 1000 bp (BANK_ABOVE_GST).");
  expect(checksFor(bank(), facts({ findings: [gap] })).match.why).toBe(
    "GST against bank for April to June 2025: 18.63% apart, and only 10% is allowed. The bank shows more than the GST return.",
  );
});

test("match: when the agents say a comparison could not be made, Could not tell", () => {
  const kyc = doc("D-KYC", "KYC", "PARSED");
  const papers = [kyc, doc("D-APP", "LOAN_APPLICATION", "PARSED")];
  expect(checksFor(kyc, facts({ documents: papers })).match.word).toBe("Passed");
  const got = checksFor(kyc, facts({ documents: papers, unsure: new Set(["KYC_MATCH"]) })).match;
  expect(got.word).toBe("Could not tell");
  expect(checksFor(doc("D-FS", "FINANCIAL_STATEMENTS", "PARSED"), facts({ documents: papers })).match.word).toBe("Not checked"); // no agent compares it
});

test("the shape of the PAN and of the Udyam number, read from what the credit step cites", async () => {
  const PAN_EV = "ev:CCCCCC:F:p001:r002";
  const UDYAM_EV = "ev:DDDDDD:F:p001:r001";
  const items = [
    { ev_id: PAN_EV, doc_id: "D-KYC", doc_type: "KYC", field_name: "pan", text_excerpt: "SYNPS6770Q" },
    { ev_id: "ev:CCCCCC:F:p001:r001", doc_id: "D-KYC", doc_type: "KYC", field_name: "name", text_excerpt: "GANGA FOODS PRIVATE LIMITED" },
    { ev_id: UDYAM_EV, doc_id: "D-UDYAM", doc_type: "UDYAM", field_name: "registration_number", text_excerpt: "UDYAM-TS-00-6746770" },
  ];
  const getEvidenceList = vi.fn(async (_case: string, ids: readonly string[]) => ({ case_id: "C1", missing: [], items: items.filter((i) => ids.includes(i.ev_id)) }));
  const metrics = [{ code: "KYC_MATCH", ev_ids: [PAN_EV, "ev:CCCCCC:F:p001:r001"] }, { code: "UDYAM_VALID", ev_ids: [UDYAM_EV] }];
  const onEvidence = show({ packet: packet([], metrics), client: { getEvidenceList } as never });
  const pan = await screen.findByRole("button", { name: /^Look at this: Shape of the PAN\. The 4th letter of the PAN is P, the letter of a person\./ });
  expect(screen.getByRole("button", { name: /^Passed: Shape of the Udyam number\./ })).toBeTruthy();
  expect(screen.getByText("Only the shape of each number is looked at here, not any government record.")).toBeTruthy();
  await userEvent.click(pan);
  expect(onEvidence).toHaveBeenCalledWith([PAN_EV, "ev:CCCCCC:F:p001:r001"]);
  expect(getEvidenceList).toHaveBeenCalledWith("C1", [PAN_EV, "ev:CCCCCC:F:p001:r001", UDYAM_EV]);
});

test("when the numbers can't be read the table above stays, and nothing about them passes", async () => {
  const getEvidenceList = vi.fn(async (_case: string, ids: readonly string[]) => {
    if (ids.includes("ev:CCCCCC:F:p001:r002")) throw new ApiError("E-NET-002", 0, false, null);
    return { case_id: "C1", missing: [], items: [] };
  });
  show({ packet: packet([], [{ code: "KYC_MATCH", ev_ids: ["ev:CCCCCC:F:p001:r002"] }]), client: { getEvidenceList } as never });
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(screen.getByRole("table")).toBeTruthy();
  expect(screen.queryByText(/Shape of the PAN/)).toBeNull();
});
