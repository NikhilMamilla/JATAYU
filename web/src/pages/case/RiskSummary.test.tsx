// K3: where the new parts sit: the count at the top of the Memo tab, the red flags at the top of the Summary tab,
// and the count in the printed memo.
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CaseDetail, ReviewPacket, WorkflowView } from "../../api/types";
import { PrintedMemo } from "../memo/PrintMemo";
import { objection } from "./objectionFixtures";
import { MemoTab } from "./MemoTab";
import { SummaryTab } from "./SummaryTab";

afterEach(cleanup);

const detail = { case_id: "C1", applicant_label: "Meruva Textiles", status: "AWAITING_APPROVAL", requested_amount_paise: 20_00_000_00, last_decision: null } as unknown as CaseDetail;

const sentences = [{ sentence_id: "S1", section: "applicant", text: "The applicant asked for ₹20,00,000.", ev_ids: [], claim_ids: [], status: "OK" }];

function packet(objections = [objection()]): ReviewPacket {
  return {
    case_version: 1,
    run_no: 1,
    status: "AWAITING_APPROVAL",
    cam_hash: "a".repeat(64),
    cam: { sentences: sentences, limitations: [], deleted_count: 0 },
    objections,
    findings: [],
    policy_results: [],
    metrics: [],
    proposal: { binding_constraint: "REQUESTED", risk_grade: "A", amount_paise: 200_000_000, tenure_months: 36, rate_bp: 1100, emi_paise: 6_547_744 },
    blocking: { open_hard: objections.filter((o) => o.blocker_class === "HARD" && o.status === "OPEN").length, blocked: true },
  } as unknown as ReviewPacket;
}

const papers = { documents: [] } as unknown as WorkflowView;

describe("the Memo tab", () => {
  it("starts with the count, above the sections of the memo", () => {
    const { container } = render(<MemoTab packet={packet()} detail={detail} onEvidence={vi.fn()} />);
    const count = container.querySelector(".rs-count") as HTMLElement;
    expect(count).toBeTruthy();
    const section = container.querySelector(".memo-section") as HTMLElement;
    expect(section).toBeTruthy();
    expect(count.compareDocumentPosition(section) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy(); // the count comes first
    expect(screen.getByText("All objections")).toBeTruthy();
  });

  it("counts the objections it is given, which are the ones on this screen when an answer was just typed", () => {
    render(<MemoTab packet={packet()} detail={detail} onEvidence={vi.fn()} objections={[objection({ status: "CLEARED", answer_text: "Yes." })]} />);
    const row = (name: string) => screen.getByText(name).closest("div")?.querySelector("dd")?.textContent;
    expect(row("Open, blocking the loan")).toBe("0");
    expect(row("Answered or cleared")).toBe("1");
  });

  it("does not break a packet without objections in it", () => {
    const bare = { cam: { sentences: [], limitations: [], deleted_count: 0 } } as unknown as ReviewPacket;
    render(<MemoTab packet={bare} detail={detail} onEvidence={vi.fn()} />);
    expect(screen.getByText("No open objection blocks the loan.")).toBeTruthy();
  });
});

describe("the Summary tab", () => {
  it("starts with the red flags, above the key box", () => {
    const { container } = render(<SummaryTab packet={packet([objection({ code: "CHK_CONTRADICTION", text: "Row 3 of the bank statement does not add up." })])} detail={detail} onEvidence={vi.fn()} workflow={papers} onTab={vi.fn()} />);
    const flags = container.querySelector(".rs-flags") as HTMLElement;
    expect(flags).toBeTruthy();
    expect(container.querySelector(".summary")?.firstElementChild).toBe(flags);
    expect(flags.textContent).toContain("Row 3 of the bank statement does not add up.");
  });
});

describe("the printed memo", () => {
  it("prints the count and every blocking objection above the memo", async () => {
    const list = Array.from({ length: 14 }, () => objection({ code: "CHK_CONTRADICTION", text: "Row 3 of the bank statement does not add up." }));
    const client = {
      getCase: async () => detail,
      getReview: async () => packet(list),
      getWorkflow: async () => ({ risk: null }) as unknown as WorkflowView,
      getEvidenceList: async () => ({ case_id: "C1", items: [], missing: [] }),
    };
    render(
      <MemoryRouter>
        <PrintedMemo caseId="C1" client={client as never} />
      </MemoryRouter>,
    );
    await waitFor(() => expect(document.querySelector(".printout-blocking"), document.body.textContent ?? "").toBeTruthy());
    expect(document.querySelectorAll(".printout-blocking li")).toHaveLength(14);
    expect(document.body.textContent).toContain("14 objections: 14 open and blocking the loan");
  });
});

describe("the Memo tab and the evidence it points to", () => {
  it("shows the coverage under the objection count and above the sections", () => {
    const { container } = render(<MemoTab packet={packet()} detail={detail} onEvidence={vi.fn()} />);
    const count = container.querySelector(".rs-count") as HTMLElement;
    const coverage = container.querySelector(".rs-coverage") as HTMLElement;
    const section = container.querySelector(".memo-section") as HTMLElement;
    expect(coverage).toBeTruthy();
    expect(count.compareDocumentPosition(coverage) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(coverage.compareDocumentPosition(section) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(coverage.textContent).toContain("0 of 1 factual sentence points to a source in the documents."); // its one sentence cites nothing
  });
});
