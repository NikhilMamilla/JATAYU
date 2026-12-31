// K4: a link, a URL, an entity and a tag in text that comes from a paper or from the person who opens a case are shown
// as the text they are. No element, no link and no script is made from them, on the list, the memo tab, the printed
// memo and the case report. An honest name with "&", dots and brackets is shown exactly as it is. (The tag case alone is
// T-UI-12, in untrustedText.test.tsx.)
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CamSentenceView, CaseDetail, CaseReportView, CaseSummary, ReviewPacket, WorkflowView } from "../api/types";
import { MemoTab } from "./case/MemoTab";
import { CaseRow } from "./CaseListPage";
import { CaseReport } from "./memo/CaseReport";
import { PrintedMemo } from "./memo/PrintMemo";

const HOSTILE = "<img src=x onerror=alert(1)> [pay now](http://evil.example/pay) https://evil.example/x &lt;b&gt;";
const HONEST = "A. K. Traders & Co (Unit 2)";
const EV = "ev:AAAAAA:F:p001:r001";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

/** Nothing in `root` is a link to somewhere else, an image, a script or a bold tag. Links the app makes itself go to /cases/. */
function nothingMade(root: HTMLElement) {
  expect(root.querySelector("img, script, b")).toBeNull();
  const outside = [...root.querySelectorAll("a")].filter((a) => !(a.getAttribute("href") ?? "").startsWith("/"));
  expect(outside).toEqual([]);
}

describe.each([HOSTILE, HONEST])("the name %s", (name) => {
  it("is plain text on the case list", () => {
    const row = { case_id: "CASE-K4", applicant_label: name, status: "DRAFT", case_version: 1, current_run_no: null, requested_amount_paise: null, updated_at: "2026-12-30T10:00:00Z", synthetic: true } as unknown as CaseSummary;
    const { container } = render(<MemoryRouter><table><tbody><CaseRow item={row} /></tbody></table></MemoryRouter>);
    nothingMade(container);
    expect(container.querySelector(".business-name")?.textContent).toBe(name);
  });

  it("is plain text in the case report", async () => {
    const report = {
      made_at: "2026-12-28T06:00:00Z",
      case: { case_id: "C1", applicant_label: name, status: "APPROVED", case_version: 4, created_at: "2026-12-27T06:00:00Z", created_by_name: "officer1", synthetic: true, status_history: [], last_decision: null },
      run: null, papers: [], objections: [], decided_on_this: null,
      audit: { ok: true, events_checked: 1, first_broken_seq: null },
      checkpoint: { format: "saakshya-audit-checkpoint-1", seq: 1, hash: "e".repeat(64), count: 1, taken_at: "2026-12-28T06:00:00Z" },
      not_proved: [],
    } as unknown as CaseReportView;
    render(<MemoryRouter><CaseReport caseId="C1" client={{ getCaseReport: async () => report }} /></MemoryRouter>);
    const paper = await screen.findByRole("article");
    nothingMade(paper);
    expect(paper.textContent).toContain(name);
  });
});

describe.each([HOSTILE, HONEST])("the sentence %s", (text) => {
  it("is plain text on the memo tab", () => {
    const sentences = [{ sentence_id: "S1", section: "applicant", text, ev_ids: [EV], claim_ids: [], status: "OK" } as CamSentenceView];
    const packet = { cam: { sentences, limitations: [], deleted_count: 0 } } as unknown as ReviewPacket;
    const { container } = render(<MemoTab packet={packet} detail={{} as CaseDetail} onEvidence={() => undefined} />);
    nothingMade(container);
    expect(container.textContent).toContain(text);
  });

  it("is plain text in the printed memo, name and sentence", async () => {
    const packet = {
      case_id: "C1", status: "AWAITING_APPROVAL", case_version: 3, run_no: 1, proposal_hash: "a".repeat(64), cam_hash: "b".repeat(64),
      proposal: { proposal_id: "P", proposal_hash: "a".repeat(64), amount_paise: 20_00_000_00, tenure_months: 36, emi_paise: 65_477_44, rate_bp: 1100, risk_grade: "A", binding_constraint: "REQUESTED", scenarios: [] },
      cam: { cam_version_no: 1, cam_hash: "b".repeat(64), deleted_count: 0, limitations: [], sentences: [{ sentence_id: "1", section: "applicant", text, claim_ids: [], ev_ids: [EV], status: "OK" }] },
      objections: [], policy_results: [], metrics: [], findings: [], blocking: { blocked: false, open_hard: 0, open_overridable: 0 }, synthetic: true,
    } as unknown as ReviewPacket;
    const detail = { case_id: "C1", applicant_label: text, status: "AWAITING_APPROVAL", requested_amount_paise: 20_00_000_00, last_decision: null } as unknown as CaseDetail;
    const workflow = { risk: { grade: "A", score_points: 95, max_points: 100, factors: [], caps: [] } } as unknown as WorkflowView;
    const view = { ev_id: EV, case_id: "C1", doc_id: "D", page: 1, row: 1, kind: "F", extraction_source: "pdf_text", text_excerpt: "", created_run_no: 1, synthetic: true, doc_type: "KYC", field_name: "name" };
    const client = { getCase: async () => detail, getReview: async () => packet, getWorkflow: async () => workflow, getEvidenceList: async () => ({ case_id: "C1", items: [view], missing: [] }) };
    render(<MemoryRouter><PrintedMemo caseId="C1" client={client as never} /></MemoryRouter>);
    const paper = await screen.findByRole("article");
    nothingMade(paper);
    expect(paper.querySelector(".printout-name")?.textContent).toBe(text);
    expect(paper.textContent).toContain(text);
  });
});
