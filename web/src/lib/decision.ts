// The recorded decision in one sentence: who, when, and the reason that was written.
import type { CaseDetail } from "../api/types";
import { formatWhen } from "./when";

export type LastDecision = NonNullable<CaseDetail["last_decision"]>;

const DID: Record<LastDecision["kind"], string> = {
  APPROVE: "approved this case",
  REJECT: "rejected this case",
  SEND_BACK: "sent this case back",
};

export const roleText = (d: LastDecision): string => (d.decided_by_role === "officer" ? "credit officer" : d.decided_by_role);

export function whoText(d: LastDecision): string {
  const role = roleText(d);
  return d.decided_by_name ? `${d.decided_by_name} (${role})` : `The ${role}`;
}

export function decidedText(d: LastDecision): string {
  const reason = d.reason_text.trim();
  return `${whoText(d)} ${DID[d.kind]} on ${formatWhen(d.decided_at)}.${reason ? ` Reason: “${reason}”` : ""}`;
}
