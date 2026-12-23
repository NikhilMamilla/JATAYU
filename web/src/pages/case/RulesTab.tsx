// Rules tab: the policy results exactly as the server sent them. The words come from guide v2 page 11; the screen
// never works out an outcome itself.
import type { PolicyResultView } from "../../api/types";
import { EvidenceChip } from "./parts";
import type { CaseTabProps } from "./types";

const OUTCOME_LABELS: Record<PolicyResultView["outcome"], string> = {
  PASS: "Passed",
  FAIL: "Failed",
  UNKNOWN: "Not checked",
};

const KIND_LABELS: Record<PolicyResultView["rule_kind"], string> = {
  HARD: "Hard rule",
  SOFT: "Soft rule",
};

export function RulesTab({ packet, onEvidence }: CaseTabProps) {
  const results = packet.policy_results;
  return (
    <>
      <h2>Policy rules</h2>
      {results.length === 0 ? (
        <p>None.</p>
      ) : (
        <ul className="list">
          {results.map((rule) => (
            <li key={rule.rule_id}>
              <span className="tag">{OUTCOME_LABELS[rule.outcome]}</span> <span className="tag">{KIND_LABELS[rule.rule_kind]}</span>{" "}
              <code>{rule.rule_id}</code> observed {rule.observed_text}, threshold {rule.threshold_text}{" "}
              {rule.ev_ids.map((ev) => (
                <EvidenceChip key={ev} ev={ev} onOpen={onEvidence} />
              ))}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
