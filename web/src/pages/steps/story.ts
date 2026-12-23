// Words for the "Step by step" screen: one short result per agent, from what the server sent. The screen computes no
// figure: amounts, ratios and points are shown as the agents stored them, and counts are counts of rows.
import type { CaseDetail, ReviewPacket, WorkflowStep, WorkflowView } from "../../api/types";
import { rupeesText } from "../case/MoneyCircle";

export type Tone = "good" | "bad" | "warn" | "plain";

export interface Step {
  id: string;
  name: string;
  /** What this agent is there for, in one plain line. */
  job: string;
  state: WorkflowStep["state"];
  result: string;
  tone: Tone;
}

const AGENTS: Record<string, [string, string]> = {
  intake: ["Intake", "Opens every file in a safe place, checks it and reads it."],
  cash_flow: ["Cash flow", "Adds up the money that came in and went out."],
  fraud: ["Fraud", "Looks for money that is not what it seems."],
  credit_risk: ["Credit risk", "Scores the business and gives it a grade."],
  policy: ["Policy", "Checks the bank's rules. The rules are code, so no agent can bend them."],
  structuring: ["Structuring", "Works out a loan the business can repay."],
  challenger: ["Challenger", "Argues against the loan. Its only job is to find reasons to say no."],
  cam_writer: ["Memo", "Writes the credit memo, with a source for each figure."],
};

/** One figure of one agent, as stored; undefined when the agent did not write it or could not conclude it. */
export function figure(workflow: WorkflowView, code: string): string | undefined {
  return workflow.metrics.find((m) => m.code === code && m.value_text !== null)?.value_text ?? undefined;
}

export function figureSources(workflow: WorkflowView, code: string): string[] {
  return workflow.metrics.find((m) => m.code === code)?.ev_ids ?? [];
}

/** "3.3333" -> "3.33": digits are cut, never rounded up, so a cover never looks better than it is. */
export function ratioText(value: string | undefined): string {
  if (value === undefined || !/^\d+(\.\d+)?$/.test(value)) return "—";
  const [whole, fraction = ""] = value.split(".");
  return `${whole}.${`${fraction}00`.slice(0, 2)}×`;
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

const READ = new Set(["PARSED", "PARTIAL"]);

export function filesRead(workflow: WorkflowView): number {
  return workflow.documents.filter((d) => READ.has(d.read_status ?? "")).length;
}

/** Prepared demo cases were loaded as data, so no file was read in their run. The screen says so. */
export function isPrepared(workflow: WorkflowView): boolean {
  return (
    workflow.documents.length > 0 &&
    workflow.steps[0]?.state === "DONE" &&
    workflow.documents.every((d) => d.read_status === null || d.read_status === undefined)
  );
}

/** These agents' findings, rules, loan, objections and memo come with the review packet. Without it (the run is still
 * going, or the case has no loan proposal to review) the screen must not say that nothing was found. */
const NEEDS_PACKET = new Set(["fraud", "policy", "structuring", "challenger", "cam_writer"]);

export function resultHidden(id: string, packet: ReviewPacket | null): boolean {
  return packet === null && NEEDS_PACKET.has(id);
}

function doneResult(id: string, w: WorkflowView, packet: ReviewPacket | null): [string, Tone] {
  if (resultHidden(id, packet)) return ["Finished", "plain"];
  switch (id) {
    case "intake": {
      const files = plural(w.documents.length, "document");
      if (w.status === "NEEDS_DOCS") return ["A needed document is missing", "warn"];
      if (isPrepared(w)) return [files, "good"];
      const read = filesRead(w);
      return read === w.documents.length
        ? [`${files} read`, "good"]
        : [`${read} of ${w.documents.length} read`, "warn"];
    }
    case "cash_flow": {
      const average = figure(w, "AVG_MONTHLY_TURNOVER");
      return average === undefined ? ["No monthly figure", "warn"] : [`${rupeesText(average)} a month`, "good"];
    }
    case "fraud": {
      const found = (packet?.findings ?? []).filter((f) => f.agent === "fraud");
      if (found.some((f) => f.code === "CIRCULAR_TRADING")) return ["Money went in a circle", "bad"];
      const serious = found.filter((f) => f.severity === "CRITICAL" || f.severity === "HIGH").length;
      return serious > 0 ? [plural(serious, "serious flag"), "bad"] : ["No serious flag", "good"];
    }
    case "credit_risk":
      if (!w.risk || w.risk.grade === "INCONCLUSIVE") return ["No grade: facts missing", "warn"];
      return [`Grade ${w.risk.grade}`, w.risk.grade === "D" || w.risk.grade === "E" ? "bad" : "good"];
    case "policy": {
      const rules = packet?.policy_results ?? [];
      if (rules.length === 0) return ["Rules checked", "plain"];
      const passed = rules.filter((r) => r.outcome === "PASS").length;
      const hardStop = rules.some((r) => r.rule_kind === "HARD" && r.outcome !== "PASS");
      return [`${passed} of ${rules.length} passed`, hardStop ? "bad" : passed === rules.length ? "good" : "warn"];
    }
    case "structuring": {
      const p = packet?.proposal;
      if (!p || p.binding_constraint === "NONE_FEASIBLE") return ["No loan proposed", "warn"];
      return [`${rupeesText(p.amount_paise)} proposed`, "good"];
    }
    case "challenger": {
      const all = packet?.objections ?? [];
      if (all.length === 0) return ["No objection found", "good"];
      const hard = all.filter((o) => o.blocker_class === "HARD").length;
      return hard > 0 ? [plural(hard, "hard objection"), "bad"] : [plural(all.length, "objection"), "warn"];
    }
    default: {
      const n = packet?.cam.sentences.length ?? 0;
      return [n > 0 ? `${n} sentences` : "Written", "good"];
    }
  }
}

function officerStep(detail: CaseDetail, packet: ReviewPacket | null): Step {
  const base = {
    id: "officer",
    name: "The officer",
    job: "A person makes the decision. The system cannot approve a loan by itself.",
  };
  const decided: Record<string, [string, Tone]> = {
    APPROVED: ["Approved by a person", "good"],
    REJECTED: ["Rejected by a person", "bad"],
    SENT_BACK: ["Sent back by a person", "warn"],
  };
  const done = decided[detail.status];
  if (done) return { ...base, state: "DONE", result: done[0], tone: done[1] };
  if (detail.status === "AWAITING_APPROVAL" && packet === null) {
    return { ...base, state: "WORKING", result: "Nothing to approve", tone: "warn" };
  }
  if (detail.status !== "AWAITING_APPROVAL" || packet === null) {
    return { ...base, state: "WAITING", result: "Not reached yet", tone: "plain" };
  }
  return packet.blocking.blocked
    ? { ...base, state: "WORKING", result: "Cannot approve", tone: "bad" }
    : { ...base, state: "WORKING", result: "Can approve", tone: "good" };
}

export function buildSteps(workflow: WorkflowView, packet: ReviewPacket | null, detail: CaseDetail): Step[] {
  const steps = workflow.steps.map((s): Step => {
    const [name, job] = AGENTS[s.agent] ?? [s.agent, ""];
    if (s.state === "DONE") {
      const [result, tone] = doneResult(s.agent, workflow, packet);
      return { id: s.agent, name, job, state: s.state, result, tone };
    }
    const waiting =
      s.state === "NOT_RUN"
        ? "Did not run"
        : s.state === "WORKING"
          ? s.agent === "intake" && workflow.documents.length > 0
            ? `${workflow.documents.filter((d) => d.read_status).length} of ${workflow.documents.length} files done`
            : "Working…"
          : "Waiting";
    return { id: s.agent, name, job, state: s.state, result: waiting, tone: "plain" };
  });
  return [...steps, officerStep(detail, packet)];
}
