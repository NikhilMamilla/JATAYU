// Rules tab (UI guide v2, pages 12, 17 and 19): every policy result exactly as the server sent it, failed first, then
// not checked, then passed. Plain words first with the rule id small beside them; value and limit in words from
// ruleValue (the server's text when it cannot be read). The screen never works out an outcome itself.
import type { PolicyResultView } from "../../api/types";
import { ruleGap, ruleValue, ruleWords } from "../../lib/words";
import { SourceChip } from "../../ui";
import { evidenceWord } from "../EvidencePanel";
import { ResultChip } from "./parts";
import { RuleNotes } from "./RuleNotes";
import type { CaseTabProps } from "./types";

const OUTCOME_ORDER: PolicyResultView["outcome"][] = ["FAIL", "UNKNOWN", "PASS"];
const KIND_ORDER: PolicyResultView["rule_kind"][] = ["HARD", "SOFT"];

/** Failed, then not checked, then passed; hard before soft; otherwise the server's order. */
export function rulesInOrder(results: readonly PolicyResultView[]): PolicyResultView[] {
  return results
    .map((rule, i) => ({ rule, i }))
    .sort(
      (a, b) =>
        OUTCOME_ORDER.indexOf(a.rule.outcome) - OUTCOME_ORDER.indexOf(b.rule.outcome) ||
        KIND_ORDER.indexOf(a.rule.rule_kind) - KIND_ORDER.indexOf(b.rule.rule_kind) ||
        a.i - b.i,
    )
    .map(({ rule }) => rule);
}

export function RulesTab({ packet, onEvidence }: CaseTabProps) {
  const results = rulesInOrder(packet.policy_results ?? []);
  const passed = results.filter((r) => r.outcome === "PASS").length;
  return (
    <>
      <h2>Policy rules</h2>
      {results.length === 0 ? (
        <p>None.</p>
      ) : (
        <>
          <p className="rules-count">
            {passed} of {results.length} passed
          </p>
          <RuleNotes unknown={results.some((r) => r.outcome === "UNKNOWN")} />
          <div className="tab-table">
            <table className="rules-table">
              <thead>
                <tr>
                  <th scope="col">Rule</th>
                  <th scope="col">Type</th>
                  <th scope="col" className="num">
                    Value
                  </th>
                  <th scope="col" className="num">
                    Limit
                  </th>
                  <th scope="col">Result</th>
                  <th scope="col">Sources</th>
                </tr>
              </thead>
              <tbody>
                {results.map((rule) => (
                  <RuleRow key={rule.rule_id} rule={rule} onEvidence={onEvidence} />
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}

/** Numbers and money keep the mono face and align right; words ("Not arms, crypto, …", "Yes") use the normal face. */
function cellClass(text: string, column: "rule-value" | "rule-limit"): string {
  return /^[₹\d—-]/.test(text) ? `num ${column}` : `rule-text ${column}`;
}

function RuleRow({ rule, onEvidence }: { rule: PolicyResultView; onEvidence: (evIds: string[]) => void }) {
  const words = ruleWords(rule.rule_id);
  const { value, limit } = ruleValue(rule);
  const gap = ruleGap(rule);
  return (
    <tr>
      <td>
        <span className="rule-words">{words}</span>
        {words !== rule.rule_id && <code className="rule-id">{rule.rule_id}</code>}
      </td>
      <td className="rule-kind">{rule.rule_kind === "HARD" ? "Hard" : "Soft"}</td>
      <td className={cellClass(value, "rule-value")}>
        {value}
        {gap && <span className="rule-gap">{gap}</span>}
      </td>
      <td className={cellClass(limit, "rule-limit")}>{limit}</td>
      <td className="rule-result">
        <ResultChip outcome={rule.outcome} />
      </td>
      <td className="rule-sources">
        {rule.ev_ids.length > 0 ? (
          <SourceChip evIds={rule.ev_ids} noun={evidenceWord(rule.ev_ids)} onOpen={onEvidence} />
        ) : (
          <span className="muted">—</span>
        )}
      </td>
    </tr>
  );
}
