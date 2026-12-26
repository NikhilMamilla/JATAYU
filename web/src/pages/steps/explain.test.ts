// The plain sentence under a log line: built from the stored results, and none at all when it would be a guess.
import { describe, expect, it } from "vitest";

import type { ActivityView, CaseDetail, ReviewPacket, WorkflowView } from "../../api/types";
import { explain, type Records } from "./explain";

type Line = ActivityView["lines"][number];
const line = (over: Partial<Line>): Line => ({ after_ms: 0, agent: "policy", kind: "RULE", count: 1, text: "", to: null, codes: [], ...over });
const loan = { amount_paise: 200000000, tenure_months: 36, emi_paise: 7638091, rate_bp: 2200, risk_grade: "E", binding_constraint: "REQUESTED" };
function records(over: { workflow?: object; packet?: object | null; status?: string } = {}): Records {
  return {
    workflow: { documents: [], metrics: [], messages: [], risk: null, ...over.workflow } as unknown as WorkflowView,
    packet: over.packet === null ? null : ({ proposal: loan, blocking: { blocked: false }, objections: [], policy_results: [], findings: [], cam: { sentences: [] }, ...over.packet } as unknown as ReviewPacket),
    detail: { status: over.status ?? "AWAITING_APPROVAL" } as CaseDetail,
  };
}

describe("the sentence under a line", () => {
  it("says what became of the loan, as the case stands", () => {
    const l = line({ agent: "structuring", kind: "LOAN" });
    expect(explain(l, [], records())).toBe("Proposed ₹20,00,000 over 36 months at 22% a year, ₹76,380.91 each month. It is only a proposal until a person approves.");
    expect(explain(l, [], records({ packet: { blocking: { blocked: true } } }))).toContain("nobody can approve it now");
    expect(explain(l, [], records({ status: "APPROVED" }))).toContain("A person approved it later.");
    expect(explain(l, [], records({ packet: { proposal: { ...loan, binding_constraint: "NONE_FEASIBLE" } } }))).toBe("No loan fits, so it proposes nothing.");
  });

  it("explains a finding only when the log line can mean one finding alone", () => {
    const l = line({ agent: "fraud", kind: "FINDING", codes: ["ROUND_AMOUNTS"] });
    const f = { agent: "fraud", code: "ROUND_AMOUNTS", text: "Many round amounts." };
    expect(explain(l, [], records({ packet: { findings: [f] } }))).toBe("Many round amounts.");
    expect(explain(l, [], records({ packet: { findings: [f, { ...f, text: "Another one." }] } }))).toBeNull();
  });

  it("explains a message by its stored kind, and a kind it does not know not at all", () => {
    const l = line({ agent: "fraud", kind: "MESSAGE", text: "Count again.", to: "cash_flow" });
    const message = { frm: "fraud", to: "cash_flow", kind: "REQUEST_RECHECK", code: "RECHECK_INFLOW_EXCLUDING", text: "Count again.", ev_ids: [] };
    expect(explain(l, [], records({ workflow: { messages: [message] } }))).toMatch(/asked Cash flow to check the total without it/);
    expect(explain(l, [], records({ workflow: { messages: [{ ...message, code: "SOMETHING_NEW" }] } }))).toBeNull();
  });

  it("a locked file is never called read", () => {
    const l = line({ agent: "intake", kind: "DOCUMENT", codes: ["D1"] });
    expect(explain(l, [], records({ workflow: { documents: [{ doc_id: "D1", read_status: "NEEDS_PASSWORD" }] } }))).toBe("The file asks for a password, so it could not be read.");
  });

  it("a rule that could not be checked is not called passed", () => {
    const l = line({ kind: "FINDING", codes: ["POLICY_UNKNOWN_FACT"] });
    expect(explain(l, [], records({ packet: { policy_results: [{ rule_id: "POL-DSCR-001", rule_kind: "HARD", outcome: "UNKNOWN" }] } }))).toMatch(/never as passed/);
  });

  it("says nothing without the results, or about a kind of line it does not know", () => {
    for (const kind of ["FINDING", "LOAN", "OBJECTION", "MEMO", "GRADE", "DOCUMENT", "SOMETHING"]) expect(explain(line({ kind, codes: ["X"] }), [], records({ packet: null }))).toBeNull();
  });
});
