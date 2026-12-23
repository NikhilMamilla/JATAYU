// Decision banner, above the tabs. For now it shows today's blocking line; part 2 gives it the guide v2 look.
import type { CaseTabProps } from "./types";

export function DecisionBanner({ packet }: CaseTabProps) {
  const { blocking } = packet;
  return (
    <div className={blocking.blocked ? "error" : "ok"} role="status">
      {blocking.blocked
        ? `Blocked: ${blocking.open_objections} open objection(s) (${blocking.reasons.join(", ")}); ${blocking.open_hard} hard, ${blocking.open_critical} critical.`
        : "No open blocking objections."}
    </div>
  );
}
