// The printed memo: a clean paper beside the app, printed only after every source has arrived.
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CaseDetail, ReviewPacket, WorkflowView } from "../../api/types";
import { PrintedMemo } from "./PrintMemo";

const EV = "ev:AAAAAA:F:p001:r001";
const packet = (over: Partial<ReviewPacket> = {}): ReviewPacket => ({
  case_id: "C1", status: "AWAITING_APPROVAL", case_version: 3, run_no: 1, proposal_hash: "a".repeat(64), cam_hash: "b".repeat(64),
  proposal: { proposal_id: "P", proposal_hash: "a".repeat(64), amount_paise: 20_00_000_00, tenure_months: 36, emi_paise: 65_477_44, rate_bp: 1100, risk_grade: "A", binding_constraint: "REQUESTED", scenarios: [] },
  cam: { cam_version_no: 1, cam_hash: "b".repeat(64), deleted_count: 1, limitations: [], sentences: [
    { sentence_id: "1", section: "applicant", text: "The applicant is <b>Meruva</b>.", claim_ids: [], ev_ids: [EV], status: "OK" },
    { sentence_id: "2", section: "applicant", text: "An unproved claim.", claim_ids: [], ev_ids: [], status: "DELETED_INSUFFICIENT_EVIDENCE" },
  ] },
  objections: [{ objection_id: "O", code: "X", severity: "MEDIUM", blocker_class: "OVERRIDABLE", status: "CLEARED", owner_agent: "fraud", text: "One buyer brings most of the money.", ev_ids: [], answer_text: "A contract for five years was shown." }],
  policy_results: [{ rule_id: "POL-DSCR-001", rule_kind: "HARD", outcome: "PASS", observed_text: "1.4431", threshold_text: ">= 1.25", ev_ids: [] }],
  metrics: [{ code: "DSCR_PROFORMA", value_text: "1.4431", unit: "RATIO", status: "OK", ev_ids: [] }], findings: [], blocking: { blocked: false, open_hard: 0, open_overridable: 0 }, synthetic: true, ...over,
} as unknown as ReviewPacket);
const detail = (over: Partial<CaseDetail> = {}) => ({ case_id: "C1", applicant_label: "Meruva Textiles", status: "AWAITING_APPROVAL", requested_amount_paise: 20_00_000_00, last_decision: null, ...over }) as unknown as CaseDetail;
const workflow = { risk: { grade: "A", score_points: 95, max_points: 100, factors: [], caps: [] } } as unknown as WorkflowView;
const view = { ev_id: EV, case_id: "C1", doc_id: "D", page: 1, row: 1, kind: "F", extraction_source: "pdf_text", text_excerpt: "", created_run_no: 1, synthetic: true, doc_type: "KYC", field_name: "name" };

function show(p = packet(), d = detail(), sources: () => Promise<unknown> = async () => ({ case_id: "C1", items: [view], missing: [] })) {
  const client = { getCase: async () => d, getReview: async () => p, getWorkflow: async () => workflow, getEvidenceList: vi.fn(sources) };
  render(<MemoryRouter><PrintedMemo caseId="C1" client={client as never} /></MemoryRouter>);
  return client;
}
const paper = () => document.querySelector(".printout") as HTMLElement;
const print = vi.fn();
/** The button waits until every source is on the paper. */
const press = async () => { await screen.findByRole("article"); await userEvent.click(screen.getByRole("button", { name: "Print or save as PDF" })); };
beforeEach(() => { print.mockClear(); vi.stubGlobal("print", print); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("the printed memo", () => {
  it("shares no class name with another page: a rule of the paper must never hide something else", () => {
    const styles = import.meta.glob("../../styles/*.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
    const others = Object.entries(styles).filter(([name]) => !name.endsWith("/print.css"));
    expect(others.filter(([, css]) => css.includes("{")).length).toBeGreaterThan(5);
    expect(others.filter(([, css]) => css.includes(".printout"))).toEqual([]);
  });
  it("prints a paper with every part, in this order, with numbered sources", async () => {
    show();
    await press();
    await waitFor(() => expect(print).toHaveBeenCalledTimes(1));
    const text = paper().textContent ?? "";
    const order = ["Credit appraisal memo", "Meruva Textiles", "Made-up data, for a demonstration", "95 of 100 points", "Can be approved. An officer decides.", "The applicant is <b>Meruva</b>.", "The rules", "The objections", "A contract for five years was shown.", "The decision", "No decision yet", "The sources", "KYC record, Name"];
    let at = -1;
    for (const part of order) { const next = text.indexOf(part, at + 1); expect(next, part).toBeGreaterThan(at); at = next; }
    expect(paper().querySelector("b")).toBeNull(); // text of a document stays plain text
    expect(within(paper()).getByText("[1]", { selector: "sup" })).toBeTruthy();
    expect(text).toContain("1 sentence was left out, because no paper proves it.");
    expect(text).not.toContain("An unproved claim.");
  });
  it("writes a cover with two digits, rounded down, and money without empty paise", async () => {
    const base = packet();
    show({
      ...base,
      policy_results: [{ ...base.policy_results[0]!, observed_text: "1.4499" }],
      metrics: [{ ...base.metrics[0]!, value_text: "1.4499" }],
      cam: { ...base.cam, limitations: ["Cash of ₹5,000.00 was not explained."], sentences: [{ ...base.cam.sentences[0]!, text: "The loan is ₹20,00,000.00 and the EMI is ₹65,477.44, not ₹1.005." }] },
      objections: [{ ...base.objections[0]!, text: "₹3,00,000.00 came back." }],
    });
    await press();
    await waitFor(() => expect(print).toHaveBeenCalled());
    const text = paper().textContent ?? "";
    expect(text).toContain("The loan is ₹20,00,000 and the EMI is ₹65,477.44, not ₹1.005.");
    expect(text).toContain("Cash of ₹5,000 was not explained.");
    expect(text).toContain("₹3,00,000 came back.");
    expect(within(within(paper()).getByRole("table", { hidden: true })).getByText("1.44")).toBeTruthy();
    expect(text).toContain("1.44×, needs 1.25");
    expect(text).not.toContain("1.449");
  });
  it("keeps the sources tight, and no text smaller than 8 pt", () => {
    const css = Object.values(import.meta.glob("../../styles/print.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>)[0] ?? "";
    expect(/\.printout-sources \{[^}]*columns: 3;/.test(css)).toBe(true);
    const sizes = [...css.matchAll(/(?:font: \d+ |font: |font-size: )([\d.]+)pt/g)].map((m) => Number(m[1]));
    expect(sizes.length).toBeGreaterThan(10);
    expect(Math.min(...sizes)).toBeGreaterThanOrEqual(8);
  });
  it("does not say 'opened here' on paper", async () => {
    const base = packet();
    show({ ...base, cam: { ...base.cam, sentences: [{ ...base.cam.sentences[0]!, section: "fraud", text: "The fraud checks found money that went in a circle. It rests on 6 rows, which can be opened here." }] } });
    await press();
    await waitFor(() => expect(print).toHaveBeenCalled());
    expect(paper().textContent).toContain("It rests on 6 rows. [1]");
    expect(paper().textContent).toContain("[1] KYC record, Name");
  });
  it("an approved paper never says that an objection is still open", async () => {
    const base = packet();
    const line = { ...base.cam.sentences[0]!, section: "objections", text: "Still open for the officer: records disagree." };
    show({ ...base, cam: { ...base.cam, sentences: [line] }, objections: [{ ...base.objections[0]!, code: "CHK_CONTRADICTION" }] }, detail({ status: "APPROVED" }));
    await press();
    await waitFor(() => expect(print).toHaveBeenCalled());
    expect(paper().textContent).toContain("Answered in writing by the officer: records disagree.");
    expect(paper().textContent).not.toContain("Still open");
  });
  it("opens the print window only after the sources have arrived", async () => {
    let arrive: (v: unknown) => void = () => undefined;
    show(packet(), detail(), () => new Promise((r) => { arrive = r; }));
    expect(await screen.findByText("Preparing the paper…")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Print or save as PDF" }) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Print or save as PDF" }));
    expect(print).not.toHaveBeenCalled();
    expect(document.querySelector(".printout")).toBeNull();
    arrive({ case_id: "C1", items: [view], missing: [] });
    await press();
    await waitFor(() => expect(print).toHaveBeenCalledTimes(1));
  });
  it("asks for the sources in groups of 50", async () => {
    const ids = Array.from({ length: 120 }, (_, i) => `ev:AAAAAA:F:p00${Math.floor(i / 100)}:r${String(i % 100).padStart(3, "0")}`);
    const base = packet();
    const client = show({ ...base, cam: { ...base.cam, sentences: [{ ...base.cam.sentences[0]!, ev_ids: ids }] } });
    await press();
    await waitFor(() => expect(print).toHaveBeenCalled());
    expect(client.getEvidenceList.mock.calls.map((c) => (c as unknown as [string, string[]])[1].length)).toEqual([50, 50, 20]);
  });
  it("shows a blocked case and a recorded decision as what they are", async () => {
    show(packet({ policy_results: [{ rule_id: "POL-FRD-001", rule_kind: "HARD", outcome: "FAIL", observed_text: "1", threshold_text: "== 0", ev_ids: [] }] }));
    await press();
    await waitFor(() => expect(print).toHaveBeenCalled());
    expect(paper().textContent).toContain("Blocked: a hard rule did not pass.");
    cleanup();
    show(packet({ status: "REJECTED" }), detail({ status: "REJECTED", last_decision: { kind: "REJECT", reason_text: "The money went in a circle.", decided_by_name: "officer1", decided_by_role: "officer", decided_at: "2026-12-26T05:00:00Z", run_no: 1 } }));
    await press();
    await waitFor(() => expect(print).toHaveBeenCalledTimes(2));
    expect(paper().textContent).toContain("Rejected");
    expect(paper().textContent).toContain("The money went in a circle.");
    expect(paper().textContent).not.toContain("No decision yet");
  });
  it("T-UI-181: only an approved paper is signed, with the stored name, role and time, and the code of its own memo", async () => {
    const last = { kind: "APPROVE", reason_text: "", decided_by_name: "officer1", decided_by_role: "officer", decided_at: "2026-12-26T05:00:00Z", run_no: 1 } as const;
    const sign = async (d: Partial<CaseDetail>, p = packet()) => {
      cleanup();
      show(p, detail(d));
      await screen.findByRole("article");
      return paper().querySelector(".printout-signed")?.textContent ?? null;
    };
    const signed = await sign({ status: "APPROVED", last_decision: last });
    expect(signed).toMatch(/^officer1Signed in Saakshya, credit officer, .*2026.*Memo code bbbbbbbb$/);
    expect(paper().textContent).not.toContain("Name, date and signature");
    expect(paper().textContent).not.toMatch(/e-?sign|digital(ly)? sign|legal/i);
    expect(await sign({ status: "APPROVED", last_decision: { ...last, run_no: 2 } })).not.toContain("Memo code"); // the memo of another run
    expect(await sign({ status: "APPROVED", last_decision: { ...last, decided_by_name: null } })).toBeNull();
    expect(await sign({ status: "REJECTED", last_decision: { ...last, kind: "REJECT" } })).toBeNull();
    expect(await sign({ status: "SENT_BACK", last_decision: { ...last, kind: "SEND_BACK" } })).toBeNull();
    expect(await sign({})).toBeNull();
    expect(paper().textContent).toContain("Name, date and signature");
  });
  it("says why there is nothing to print", async () => {
    const base = packet();
    show({ ...base, cam: { ...base.cam, sentences: [] } });
    expect(await screen.findByText("This case has no memo yet, so there is nothing to print.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Print or save as PDF" }) as HTMLButtonElement).disabled).toBe(true);
    expect(print).not.toHaveBeenCalled();
  });
  it("says why good points still give a low grade", async () => {
    workflow.risk!.caps = [{ cap_code: "CAP_CRITICAL_FRAUD", capped_at: "A" }] as never;
    show();
    await screen.findByRole("article");
    expect(paper().textContent).toMatch(/A \(95 of 100 points, held at A by [a-z ]+\)/);
    workflow.risk!.caps = [];
  });
  it("the answer is green when it can be approved, red when it is blocked", async () => {
    show();
    expect((await screen.findByText("Can be approved. An officer decides.")).className).toContain("answer-pass");
    cleanup();
    show(packet({ policy_results: [{ rule_id: "POL-FRD-001", rule_kind: "HARD", outcome: "FAIL", observed_text: "1", threshold_text: "== 0", ev_ids: [] }] }));
    expect((await screen.findByText("Blocked: a hard rule did not pass.")).className).toContain("answer-stop");
  });
});

describe("the printed memo, a hard rule that could not be checked", () => {
  const rule = (rule_id: string, outcome: string) => ({ rule_id, rule_kind: "HARD", outcome, observed_text: "x", threshold_text: "y", ev_ids: [] });
  const quoted = (rule_id: string) => ({ objection_id: `O-${rule_id}`, code: "CHK_POLICY_HARD", severity: "CRITICAL", blocker_class: "HARD", status: "OPEN", owner_agent: "challenger", text: `HARD policy rule ${rule_id} did not pass.`, ev_ids: [] });
  const blocked = async (results: unknown[]) => {
    show(packet({ policy_results: results as never, objections: [quoted("POL-FRD-001"), quoted("POL-BNC-001")] as never, blocking: { blocked: true, open_hard: 2, open_overridable: 0 } as never }));
    await press();
    await waitFor(() => expect(print).toHaveBeenCalled());
    return paper().textContent ?? "";
  };
  it("only failed", async () => {
    const t = await blocked([rule("POL-FRD-001", "FAIL"), rule("POL-BNC-001", "FAIL")]);
    expect(t).toContain("Blocked: 2 hard rules did not pass.");
    expect(t).toContain("The hard rule “Cheque bounces” did not pass.");
    expect(t).not.toContain("could not be checked");
  });
  it("only not checked", async () => {
    const t = await blocked([rule("POL-FRD-001", "UNKNOWN"), rule("POL-BNC-001", "UNKNOWN")]);
    expect(t).toContain("Blocked: 2 hard rules could not be checked.");
    expect(t).toContain("The hard rule “Cheque bounces” could not be checked.");
    expect(t).not.toContain("did not pass");
  });
  it("both", async () => {
    const t = await blocked([rule("POL-FRD-001", "FAIL"), rule("POL-BNC-001", "UNKNOWN")]);
    expect(t).toContain("Blocked: 1 hard rule did not pass. 1 could not be checked.");
    expect(t).toContain("The hard rule “Critical fraud flags” did not pass.");
    expect(t).toContain("The hard rule “Cheque bounces” could not be checked.");
  });
});
