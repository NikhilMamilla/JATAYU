// Summary tab (UI guide v2, pages 15 and 16): exactly one key box, then up to 3 policy rules, then "Worth a look".
// The key box is circular trading with the money circle when the case has it, otherwise the proposed loan. The screen
// shows what the server sends and computes nothing: no risk score, no monthly chart, and never the cover before the
// loan (the cover in the banner is DSCR_PROFORMA). Finding text is rendered as plain text.
import type { FindingView, PolicyResultView, ReviewPacket } from "../../api/types";
import { ruleWords } from "../../lib/words";
import { Box, Chip, type ChipTone, type IconName, KeyBox, SourceChip } from "../../ui";
import { evidenceWord } from "../EvidencePanel";
import { MoneyCircle, type MoneyCircleData, rupeesText } from "./MoneyCircle";
import type { CaseTabProps } from "./types";

/** FindingView.money_circle is being added to the API; until the schema has it, it is read as optional here. */
type Finding = FindingView & { money_circle?: MoneyCircleData | null };

const SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"];

const SEVERITY_WORDS: Record<string, string> = {
  CRITICAL: "Critical",
  HIGH: "High",
  MEDIUM: "Medium",
  LOW: "Low",
  INFO: "Information",
};

function bySeverity(a: Finding, b: Finding): number {
  return SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity);
}

const BINDING_WORDS: Record<string, string> = {
  REQUESTED: "the request",
  POLICY_CAP: "the policy limit",
  DSCR_CAPACITY: "cover after the loan",
  MIN_TICKET: "the smallest loan allowed",
  TENURE_LIMIT: "the tenure limit",
  NONE_FEASIBLE: "no loan fits",
};

function loanTitle(binding: string | undefined): string {
  if (binding === "REQUESTED") return "The full amount fits inside policy";
  if (binding === "NONE_FEASIBLE") return "No loan fits inside policy";
  if (binding !== undefined && binding in BINDING_WORDS) return "The loan is limited by a rule, not the request";
  return "The proposed loan";
}

/** 1150 basis points -> "11.5% a year": the decimal point moves on the digits, nothing is computed. */
export function rateText(rateBp: number | undefined): string {
  if (rateBp === undefined || !Number.isSafeInteger(rateBp) || rateBp < 0) return "—";
  const digits = String(rateBp).padStart(3, "0");
  const whole = digits.slice(0, -2);
  const fraction = digits.slice(-2).replace(/0+$/, "");
  return `${fraction ? `${whole}.${fraction}` : whole}% a year`;
}

function CircularBox({ finding, onEvidence }: { finding: Finding; onEvidence: (evIds: string[]) => void }) {
  const label = `Circular trading · ${SEVERITY_WORDS[finding.severity] ?? finding.severity}`;
  const circle = finding.money_circle;
  const sources = <SourceChip evIds={finding.ev_ids} noun={evidenceWord(finding.ev_ids)} onOpen={onEvidence} />;
  if (!circle) {
    return (
      <KeyBox label={label} title={finding.text}>
        {sources}
      </KeyBox>
    );
  }
  return (
    <KeyBox label={label} title={`Money went round ${circle.parties.length} parties and came back`}>
      <MoneyCircle {...circle} sentence={finding.text} />
      <p className="summary-sources">{sources}</p>
    </KeyBox>
  );
}

function LoanBox({ proposal }: { proposal: Partial<ReviewPacket["proposal"]> }) {
  const binding = proposal.binding_constraint;
  const facts: [string, string][] = [
    ["Amount", proposal.amount_paise === undefined ? "—" : rupeesText(proposal.amount_paise)],
    ["Tenure", proposal.tenure_months === undefined ? "—" : `${proposal.tenure_months} months`],
    ["Rate", rateText(proposal.rate_bp)],
    ["Limited by", binding === undefined ? "—" : (BINDING_WORDS[binding] ?? binding)],
  ];
  return (
    <KeyBox label="Proposed loan" title={loanTitle(binding)}>
      <dl className="summary-loan">
        {facts.map(([term, value]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </KeyBox>
  );
}

const OUTCOME_ORDER: PolicyResultView["outcome"][] = ["FAIL", "UNKNOWN", "PASS"];
/** Page 16 shows these three first when every rule passed; the rest follow in rule-id order. */
const IMPORTANT = ["POL-DSCR-001", "POL-FRD-001", "POL-BNC-001"];

function importance(ruleId: string): number {
  const at = IMPORTANT.indexOf(ruleId);
  return at === -1 ? IMPORTANT.length : at;
}

/** Failed first, then not checked, then passed; hard before soft; then the page-16 order; then rule id. */
export function rulesToShow(results: PolicyResultView[], count = 3): PolicyResultView[] {
  return [...results]
    .sort(
      (a, b) =>
        OUTCOME_ORDER.indexOf(a.outcome) - OUTCOME_ORDER.indexOf(b.outcome) ||
        Number(a.rule_kind === "SOFT") - Number(b.rule_kind === "SOFT") ||
        importance(a.rule_id) - importance(b.rule_id) ||
        a.rule_id.localeCompare(b.rule_id),
    )
    .slice(0, count);
}

const RESULT: Record<PolicyResultView["outcome"], [string, ChipTone, IconName]> = {
  PASS: ["Passed", "pass", "check"],
  FAIL: ["Failed", "stop", "x"],
  UNKNOWN: ["Not checked", "warn", "circle-help"],
};

function RulesBox({ results }: { results: PolicyResultView[] }) {
  const passed = results.filter((r) => r.outcome === "PASS").length;
  return (
    <Box title={`Policy rules: ${passed} of ${results.length} passed`}>
      {results.length === 0 ? (
        <p className="muted">No policy results in this packet.</p>
      ) : (
        <table className="summary-rules">
          <thead>
            <tr>
              <th scope="col">Rule</th>
              <th scope="col">Type</th>
              <th scope="col">Result</th>
            </tr>
          </thead>
          <tbody>
            {rulesToShow(results).map((r) => {
              const [word, tone, icon] = RESULT[r.outcome];
              return (
                <tr key={r.rule_id}>
                  <td>{ruleWords(r.rule_id)}</td>
                  <td className="summary-kind">{r.rule_kind}</td>
                  <td className="summary-result">
                    <Chip tone={tone} icon={icon}>
                      {word}
                    </Chip>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </Box>
  );
}

function WorthALook({ findings, onEvidence }: { findings: Finding[]; onEvidence: (evIds: string[]) => void }) {
  return (
    <Box title="Worth a look">
      <ul className="summary-look">
        {findings.map((f) => (
          <li key={f.finding_id}>
            <span>
              {f.text} {SEVERITY_WORDS[f.severity] ?? f.severity} severity.
            </span>
            <SourceChip evIds={f.ev_ids} noun={evidenceWord(f.ev_ids)} onOpen={onEvidence} />
          </li>
        ))}
      </ul>
    </Box>
  );
}

export function SummaryTab({ packet, onEvidence }: CaseTabProps) {
  const findings: Finding[] = packet.findings ?? [];
  const circular = findings.filter((f) => f.code === "CIRCULAR_TRADING").sort(bySeverity)[0];
  const low = findings.filter((f) => f.severity === "LOW");
  return (
    <div className="summary">
      {circular ? (
        <CircularBox finding={circular} onEvidence={onEvidence} />
      ) : (
        <LoanBox proposal={packet.proposal ?? {}} />
      )}
      <RulesBox results={packet.policy_results ?? []} />
      {low.length > 0 && <WorthALook findings={low} onEvidence={onEvidence} />}
    </div>
  );
}
