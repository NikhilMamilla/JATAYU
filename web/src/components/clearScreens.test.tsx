// The parts that make a screen explain itself: the documents of a case with View, the page viewer, the next step, the
// case list's plain answer, delete with a question first, and the words for codes.
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import clearCss from "../styles/clear.css?raw";
import type { AuditEventView, CaseDetail, ReviewPacket, WorkflowView } from "../api/types";
import { ApiError } from "../errors";
import { decidedText } from "../lib/decision";
import { titleName } from "../lib/names";
import { packetOutcome, statusOutcome } from "../lib/outcome";
import { objectionSentence } from "../lib/words";
import { eventWords, shortRef, whoWords } from "../pages/AuditPage";
import { canDelete, DeleteCase, DeleteQuestion } from "../pages/case/DeleteCase";
import { nextWords } from "../pages/case/NextStep";
import { type CaseDocument, DocumentList } from "./DocumentList";
import { PageViewer } from "./PageViewer";

const doc = (doc_type: string, over: Partial<CaseDocument> = {}): CaseDocument =>
  ({ doc_id: `D-${doc_type}-${over.holder_label ?? ""}`, doc_type, page_count: 1, read_status: null, holder_role: null, holder_label: null, file: "UPLOADED", ...over }) as CaseDocument;
const picture = (marked = false) => vi.fn().mockResolvedValue({ blob: new Blob(["png"]), marked });

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => "blob:page");
  URL.revokeObjectURL = vi.fn();
});

describe("the documents of a case", () => {
  it("counts kinds, not files, marks a missing mandatory one, and says whose account a statement is", () => {
    render(
      <DocumentList
        caseId="C1"
        documents={[
          doc("BANK_STATEMENT", { holder_role: "APPLICANT", holder_label: "TALARI TRADERS" }),
          doc("BANK_STATEMENT", { holder_role: "RELATED_ENTITY", holder_label: "KAVYA AGENCIES" }),
          doc("KYC", { read_status: "FAILED" }),
          doc("BUREAU_REPORT"),
        ]}
        client={{ getDocumentPage: picture() }}
      />,
    );
    const mandatory = within(screen.getByRole("region", { name: "Mandatory" }));
    expect(mandatory.getByText("2 of 6")).toBeTruthy();
    expect(mandatory.getByText("· the business's own")).toBeTruthy();
    expect(mandatory.getByText("· Kavya Agencies")).toBeTruthy();
    expect(mandatory.getAllByText("Missing")).toHaveLength(4);
    expect(mandatory.getByText(/Could not be read\. Check that the right file was chosen: this must be the KYC record\./)).toBeTruthy();
    const optional = within(screen.getByRole("region", { name: "Optional" }));
    expect(optional.getByText("1 of 3")).toBeTruthy();
    expect(optional.getAllByText("Not given")).toHaveLength(2);
    expect(screen.getByText("Why 2 bank statements?")).toBeTruthy();
  });

  it("View opens the page, says where the file came from, and Escape closes only that window", async () => {
    const getDocumentPage = picture();
    const outer = vi.fn();
    document.addEventListener("keydown", outer);
    render(<DocumentList caseId="C1" documents={[doc("KYC", { file: "SAMPLE" })]} client={{ getDocumentPage }} />);
    await userEvent.click(screen.getByRole("button", { name: "View KYC record" }));
    expect(await screen.findByRole("img", { name: "KYC record, page 1" })).toBeTruthy();
    expect(getDocumentPage).toHaveBeenCalledWith("C1", "D-KYC-", 1, undefined, expect.any(AbortSignal));
    expect(screen.getByRole("dialog").textContent).toContain("Made by us from the demo data");
    outer.mockClear();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(outer).not.toHaveBeenCalled();
    document.removeEventListener("keydown", outer);
  });

  it("there is no View button when there is no file to show", () => {
    render(<DocumentList caseId="C1" documents={[doc("KYC", { file: null })]} client={{ getDocumentPage: picture() }} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("Here")).toBeTruthy();
  });
});

describe("the page viewer", () => {
  it("says that the row is marked only when the server marked it, and only on the cited page", async () => {
    const getDocumentPage = picture(true);
    render(<PageViewer client={{ getDocumentPage }} caseId="C1" doc={{ docId: "D1", title: "The page", page: 1, pages: 2, evId: "ev:1" }} onClose={() => {}} />);
    expect(await screen.findByText(/The row behind this figure is marked\./)).toBeTruthy();
    getDocumentPage.mockResolvedValue({ blob: new Blob(["png"]), marked: false });
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    await waitFor(() => expect(getDocumentPage).toHaveBeenLastCalledWith("C1", "D1", 2, undefined, expect.any(AbortSignal)));
    expect(screen.queryByText(/is marked/)).toBeNull();
  });

  it("T-UI-179: while the page is awaited the loader is big, and centred in the page area", async () => {
    render(<PageViewer client={{ getDocumentPage: () => new Promise(() => {}) }} caseId="C1" doc={{ docId: "D1", title: "The page" }} onClose={() => {}} />);
    await screen.findByText("Opening the page…");
    const loader = document.querySelector(".viewer-page > .loader");
    expect(loader?.querySelector("svg")?.getAttribute("width")).toBe("96");
    expect(clearCss).toMatch(/\.viewer-page:has\(> \.loader\) \{ display: flex; \}/);
    expect(clearCss).toMatch(/\.viewer-page > \.loader \{ flex: 1; \}/);
  });

  it("says so when there is no page", async () => {
    const getDocumentPage = vi.fn().mockRejectedValue(new ApiError("E-API-005", 404, false, null));
    render(<PageViewer client={{ getDocumentPage }} caseId="C1" doc={{ docId: "D1", title: "The page" }} onClose={() => {}} />);
    expect(await screen.findByText("There is no page to show for this document.")).toBeTruthy();
  });
});

describe("the next step of an unfinished case", () => {
  const words = (status: CaseDetail["status"], ...types: string[]) => nextWords(status, { documents: types.map((t) => doc(t)) } as unknown as WorkflowView);
  const five = ["BANK_STATEMENT", "FINANCIAL_STATEMENTS", "KYC", "UDYAM", "LOAN_APPLICATION"];
  it("names what is missing, and says when the agents can start", () => {
    expect(words("DRAFT").text).toMatch(/^Nothing is uploaded yet\. 6 documents are mandatory/);
    expect(words("NEEDS_DOCS", "KYC").title).toBe("Next: add what is missing");
    expect(words("NEEDS_DOCS", ...five).title).toBe("Next: start the analysis again");
    expect(words("NEEDS_DOCS", ...five).text).toContain("Still missing: GST return (GSTR-3B)");
    expect(words("NEEDS_DOCS", ...five.filter((t) => t !== "LOAN_APPLICATION"))).toMatchObject({ title: "Next: add what is missing", text: expect.stringContaining("Upload the loan application first.") });
    expect(words("INTERRUPTED", ...five, "GST_RETURN_3B")).toEqual({ title: "The documents of this case", text: "All mandatory documents are here.", button: "Add a document" }); // "Run the analysis again" is the next thing to do
    expect(words("DRAFT", ...five, "GST_RETURN_3B").title).toBe("Next: start the analysis");
  });
});

describe("delete a case", () => {
  const detail = (over: Partial<CaseDetail> = {}) => ({ case_id: "C1", applicant_label: "Vemora Prints", status: "DRAFT", last_decision: null, ...over }) as CaseDetail;
  it("is offered only when nothing was decided and nothing runs", () => {
    expect(canDelete(detail())).toBe(true);
    expect(canDelete(detail({ status: "AWAITING_APPROVAL" }))).toBe(true);
    for (const status of ["QUEUED", "RUNNING", "APPROVED", "REJECTED", "SENT_BACK"] as const) expect(canDelete(detail({ status }))).toBe(false);
    expect(canDelete(detail({ status: "NEEDS_DOCS", last_decision: { kind: "SEND_BACK" } as CaseDetail["last_decision"] }))).toBe(false);
  });

  it("asks first, and a refusal stays on the page", async () => {
    const removeCase = vi.fn().mockRejectedValueOnce(new ApiError("E-API-008", 409, false, null)).mockResolvedValueOnce(undefined);
    const onDeleted = vi.fn();
    const Host = () => {
      const [asking, setAsking] = useState(false);
      return (
        <>
          <DeleteCase detail={detail()} asking={asking} onAsk={() => setAsking(true)} />
          {asking && <DeleteQuestion detail={detail()} client={{ removeCase }} onDeleted={onDeleted} onNo={() => setAsking(false)} />}
        </>
      );
    };
    render(<Host />);
    await userEvent.click(screen.getByRole("button", { name: "Delete case" }));
    expect(removeCase).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Keep it" }));
    expect(removeCase).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Yes, delete it" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Delete case" }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, delete it" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(onDeleted).not.toHaveBeenCalled();
    await act(async () => userEvent.click(screen.getByRole("button", { name: "Yes, delete it" })));
    await waitFor(() => expect(onDeleted).toHaveBeenCalledTimes(1));
  });
});

describe("plain answers and words", () => {
  const packet = (over: object) => ({ policy_results: [], findings: [], proposal: { risk_grade: "A" }, blocking: { blocked: false }, ...over }) as unknown as ReviewPacket;
  it("the case list says what happened and why", () => {
    expect(statusOutcome("NEEDS_DOCS")?.why).toContain("bank statement");
    expect(statusOutcome("AWAITING_APPROVAL")).toBeNull();
    expect(packetOutcome(packet({ policy_results: [{ rule_id: "POL-AMT-001", rule_kind: "HARD", outcome: "PASS" }] })).why).toBe("1 of 1 rules passed, grade A. An officer decides.");
    const fraud = packet({ blocking: { blocked: true }, findings: [{ code: "CIRCULAR_TRADING", money_circle: { amount_paise: 25000000 } }] });
    expect(packetOutcome(fraud)).toMatchObject({ word: "Blocked", why: "Fraud found: ₹2,50,000 went in a circle." });
  });

  it("an objection has words instead of codes, and an unknown sentence is untouched", () => {
    expect(objectionSentence("HARD policy rule POL-FRD-001 (POL-3.6) did not pass.")).toBe("The hard rule “Critical fraud flags” did not pass.");
    expect(objectionSentence("Metric TOTAL_INFLOW was computed on part of the period only.")).toBe("Only part of the year is known for the total money in.");
    expect(objectionSentence("<b>x</b> POL-FRD-001")).toBe("<b>x</b> POL-FRD-001");
  });

  it("names in capitals read as names; ids and mixed case stay", () => {
    expect(titleName("KAVYA AGENCIES")).toBe("Kavya Agencies");
    expect(titleName("SYN-PARTY-0001")).toBe("SYN-PARTY-0001");
    expect(titleName("M/s Quillon")).toBe("M/s Quillon");
  });

  it("the audit trail says who and what", () => {
    const event = (over: Partial<AuditEventView>) => ({ action: "DECISION_ACCEPTED", decision: null, actor_name: null, actor_user_id: null, subject_ref: null, ...over }) as AuditEventView;
    expect(eventWords(event({ decision: "REJECT" }))).toBe("Rejected the loan");
    expect(eventWords(event({ action: "CASE_STATUS_CHANGED", subject_ref: "REMOVED" }))).toBe("Deleted the case from the list");
    expect(whoWords(event({ actor_name: "officer1", actor_user_id: "USER-1" }))).toBe("officer1");
    expect(whoWords(event({}))).toBe("The system");
    expect(shortRef(`findings:FND-${"a".repeat(64)}`)).toBe("findings:FND-aaaaaaaa…aaaa");
  });

  it("a decision is one sentence with its reason", () => {
    const text = decidedText({ kind: "REJECT", reason_text: "Money went in a circle", decided_by_name: "officer1", decided_by_role: "officer", decided_at: "2026-12-24T06:00:00Z", run_no: 1 });
    expect(text).toMatch(/^officer1 \(credit officer\) rejected this case on 24 Dec 2026, .*\. Reason: “Money went in a circle”$/);
  });
});
