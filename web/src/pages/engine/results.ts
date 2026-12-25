// This case's result for each check that writes a finding or an objection. "Nothing found" is said only when the check
// could run: without a GST return, or with the statements of one account only, the check says it could not.
import type { ReviewPacket, WorkflowView } from "../../api/types";
import { figure } from "../steps/story";
import type { CheckResult } from "./AgentBody";
import { AGENT_INFO } from "./agents";

const NEEDS_GST = new Set(["GST_BANK_MISMATCH", "MISSING_FILING", "UNIT_ANOMALY"]);
const CIRCLE_NOT_CHECKED = new Set(["MULTIHOP_NOT_ASSESSABLE", "CYCLE_SEARCH_TRUNCATED"]);

/** The Fraud agent said that it could not follow money through other parties to the end. */
export function circleNotChecked(packet: ReviewPacket | null): boolean {
  return (packet?.findings ?? []).some((f) => CIRCLE_NOT_CHECKED.has(f.code));
}

export function checkResults(
  agent: string,
  workflow: WorkflowView,
  packet: ReviewPacket | null,
): Record<string, CheckResult> | undefined {
  const done = workflow.steps.find((s) => s.agent === agent)?.state === "DONE";
  if (packet === null || !done || (agent !== "fraud" && agent !== "challenger")) return undefined;
  const own = packet.findings.filter((f) => f.agent === "fraud");
  const serious = new Set(own.filter((f) => f.severity === "CRITICAL" || f.severity === "HIGH").map((f) => f.code));
  const written = new Set(agent === "fraud" ? own.map((f) => f.code) : packet.objections.map((o) => o.code));
  const noGst = figure(workflow, "BANK_TO_GST_RATIO") === undefined;
  const noCircle = circleNotChecked(packet);
  const checks = AGENT_INFO.find((a) => a.id === agent)?.checks ?? [];
  return Object.fromEntries(
    checks.flatMap(({ code }): [string, CheckResult][] => {
      if (code === undefined) return [];
      if (agent === "challenger") return [[code, written.has(code) ? "objected" : "quiet"]];
      if (written.has(code)) return [[code, serious.has(code) ? "found" : "noticed"]];
      if ((noGst && NEEDS_GST.has(code)) || (noCircle && code === "CIRCULAR_TRADING")) return [[code, "open"]];
      return [[code, "clear"]];
    }),
  );
}
