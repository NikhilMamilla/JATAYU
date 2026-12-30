// Summary tab (UI guide v2, pages 15 and 16): exactly one key box, then up to 3 policy rules, then "Worth a look".
// The key box is circular trading with the money circle when the case has it, otherwise the proposed loan. The screen
// shows what the server sends and computes nothing: no risk score, no monthly chart, and never the cover before the
// loan as if it were the one after it: both are named. Then the cash flow, what to ask the owner and the documents.
// Finding text is rendered as plain text.
import type { ReactNode } from "react";

import type { BriefView, FindingView, ObjectionView, PolicyResultView, ReviewPacket, WorkflowView } from "../../api/types";
import { Money } from "../../components/Money";
import { OPTIONAL_KINDS, REQUIRED_KINDS } from "../../lib/documents";
import { findingSentence, ruleValue, ruleWords } from "../../lib/words";
import { Box, Chip, type ChipTone, type IconName, KeyBox, SourceChip } from "../../ui";
import { evidenceWord } from "../EvidencePanel";
import { twoDecimalsDown } from "./DecisionBanner";
import { MoneyCircle, rupeesText } from "./MoneyCircle";
import { Completeness } from "./Completeness";
import { RedFlags } from "./RedFlags";
import type { CaseTab, CaseTabProps } from "./types";

/** A finding as the API sends it; a CIRCULAR_TRADING one may carry money_circle (MoneyCircleView). */
type Finding = FindingView;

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
  if (binding === "NONE_FEASIBLE") return "No loan is proposed";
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
  // With no loan proposed the server still sends zeros; "₹0" and "0% a year" would read as a loan, so they are dashes.
  const none = binding === "NONE_FEASIBLE";
  const facts: [string, string][] = [
    ["Amount", none || proposal.amount_paise === undefined ? "—" : rupeesText(proposal.amount_paise)],
    ["Tenure", none || proposal.tenure_months === undefined ? "—" : `${proposal.tenure_months} months`],
    ["Rate", none ? "—" : rateText(proposal.rate_bp)],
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
      {proposal.risk_grade === "INCONCLUSIVE" && <p className="summary-note">The risk grade could not be concluded.</p>}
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

type OpenTab = (tab: CaseTab) => void;

/** The small button of a box that opens the tab with the whole of it. */
function Go({ to, onTab, children }: { to: CaseTab; onTab?: OpenTab; children: ReactNode }) {
  if (!onTab) return null;
  return <button type="button" className="go" onClick={() => onTab(to)}>{children} →</button>;
}

function RulesBox({ results, onTab }: { results: PolicyResultView[]; onTab?: OpenTab }) {
  const passed = results.filter((r) => r.outcome === "PASS").length;
  return (
    <Box title={`Policy rules: ${passed} of ${results.length} passed`} action={<Go to="rules" onTab={onTab}>See all {results.length}</Go>}>
      {results.length === 0 ? (
        <p className="muted">No policy results in this packet.</p>
      ) : (
        <table className="summary-rules">
          <thead>
            <tr>
              <th scope="col">Rule</th>
              <th scope="col">Type</th>
              <th scope="col">Found</th>
              <th scope="col">Needed</th>
              <th scope="col">Result</th>
            </tr>
          </thead>
          <tbody>
            {rulesToShow(results).map((r) => {
              const [word, tone, icon] = RESULT[r.outcome];
              const { value, limit } = ruleValue(r);
              return (
                <tr key={r.rule_id}>
                  <td>{ruleWords(r.rule_id)}</td>
                  <td className="summary-kind">{r.rule_kind === "HARD" ? "Hard" : "Soft"}</td>
                  <td>{value}</td>
                  <td>{limit}</td>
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

/** Plain words for a group of findings with the same code, where the finding's own sentence would repeat or carries
 * a score the officer does not need. Other codes keep their own sentence, one line each. */
const GROUP_WORDS: Record<string, (n: number) => string> = {
  POSSIBLE_SAME_PARTY: (n) =>
    n === 1 ? "Two counterparty names may be one party; not merged." : `${n} pairs of counterparty names may be one party; not merged.`,
};

interface LookLine {
  key: string;
  text: string;
  severity: string;
  evIds: string[];
}

/** One line per finding, except codes with plain group words: those become one line with all their sources. */
export function lookLines(findings: readonly Finding[]): LookLine[] {
  const lines: LookLine[] = [];
  const grouped = new Map<string, LookLine & { count: number }>();
  for (const f of findings) {
    const words = GROUP_WORDS[f.code];
    if (!words) {
      lines.push({ key: f.finding_id, text: findingSentence(f.text), severity: f.severity, evIds: f.ev_ids });
      continue;
    }
    const line = grouped.get(f.code);
    if (line) {
      line.count += 1;
      line.evIds = [...new Set([...line.evIds, ...f.ev_ids])];
      line.text = words(line.count);
    } else {
      const fresh = { key: f.code, text: words(1), severity: f.severity, evIds: [...f.ev_ids], count: 1 };
      grouped.set(f.code, fresh);
      lines.push(fresh);
    }
  }
  return lines;
}

function WorthALook({ findings, onEvidence }: { findings: Finding[]; onEvidence: (evIds: string[]) => void }) {
  return (
    <Box title="Worth a look">
      <ul className="summary-look">
        {lookLines(findings).map((line) => (
          <li key={line.key}>
            <span>
              {line.text} {SEVERITY_WORDS[line.severity] ?? line.severity} severity.
            </span>
            <SourceChip evIds={line.evIds} noun={evidenceWord(line.evIds)} onOpen={onEvidence} />
          </li>
        ))}
      </ul>
    </Box>
  );
}

type Metric = ReviewPacket["metrics"][number];
const FIGURES: [code: string, name: string, words: string][] = [
  ["ABB", "Average bank balance", "from the bank statement"],
  ["AVG_MONTHLY_TURNOVER", "Money in each month", "on average"],
  ["DSCR_PROFORMA", "Cover after this loan", "times the debt payments"], // never the cover before it: 3.33 reads as far safer than it is
  ["BANK_TO_GST_RATIO", "Bank against GST sales", "times the GST figure"],
  ["CASH_DEPOSIT_SHARE", "Paid in as cash", "of all deposits"],
  ["BOUNCE_COUNT", "Returned cheques", "and mandates"],
];

/** Two decimals, rounded as in the memo, on the digits: "1.2251" -> "1.23". Anything else comes back unchanged. */
export function twoDecimals(text: string): string {
  const m = /^(\d+)(?:\.(\d+))?$/.exec(text.trim());
  if (!m) return text;
  const digits = (m[2] ?? "").padEnd(3, "0");
  const cents = BigInt(`${m[1]}${digits.slice(0, 2)}`) + (digits.charAt(2) >= "5" ? 1n : 0n);
  return `${cents / 100n}.${(cents % 100n).toString().padStart(2, "0")}`;
}

function Figure({ metric }: { metric: Metric }) {
  const value = metric.value_text;
  if (value === null) return <>—</>;
  if (metric.unit === "PAISE") return <Money paise={value} />;
  if (metric.unit === "BPS") return <>{twoDecimals(String(Number(value) / 100))}%</>;
  if (metric.code === "DSCR_PROFORMA") return <>{twoDecimalsDown(value)}</>; // as in the strip above: never rounded up
  return <>{metric.unit === "RATIO" ? twoDecimals(value) : value}</>;
}

/** Six figures of the cash flow agent. One it could not work out is a dash, and says so. */
function CashFlow({ metrics, onTab }: { metrics: readonly Metric[]; onTab?: OpenTab }) {
  const found = FIGURES.flatMap(([code, name, words]) => {
    const metric = metrics.find((m) => m.code === code);
    return metric ? [{ metric, name, words: metric.value_text === null ? "could not be worked out" : metric.status === "PARTIAL" ? `${words}, part of the year` : words }] : [];
  });
  if (found.length === 0) return null;
  return (
    <Box title="Cash flow" action={<Go to="memo" onTab={onTab}>Open the memo</Go>}>
      <dl className="figures">
        {found.map(({ metric, name, words }) => (
          <div key={metric.code}>
            <dt>{name}</dt>
            <dd><Figure metric={metric} /></dd>
            <dd className="figures-words">{words}</dd>
          </div>
        ))}
      </dl>
    </Box>
  );
}

const ASKS = 3;

function AskOwner({ asks, onTab }: { asks: BriefView["asks"]; onTab?: OpenTab }) {
  return (
    <Box title="What to ask the owner" action={<Go to="tools" onTab={onTab}>{asks.length > ASKS ? `See all ${asks.length} in Tools` : "Open Tools"}</Go>}>
      <ol className="ask-owner">
        {asks.slice(0, ASKS).map((a) => (
          <li key={a.question}>
            <strong>{a.question}</strong>
            <small>{a.why}</small>
          </li>
        ))}
      </ol>
    </Box>
  );
}

function Papers({ documents, onTab }: { documents: WorkflowView["documents"]; onTab?: OpenTab }) {
  const here = new Set<string>(documents.map((d) => d.doc_type));
  const count = (kinds: typeof REQUIRED_KINDS) => `${kinds.filter((k) => here.has(k.type)).length} of ${kinds.length}`;
  return (
    <Box title="Documents" action={<Go to="documents" onTab={onTab}>See the list</Go>}>
      <dl className="figures figures-two">
        <div><dt>Needed papers received</dt><dd>{count(REQUIRED_KINDS)}</dd></div>
        <div><dt>Optional papers received</dt><dd>{count(OPTIONAL_KINDS)}</dd></div>
      </dl>
    </Box>
  );
}

export function SummaryTab({ packet, onEvidence, brief = null, workflow = null, onTab, objections }: CaseTabProps & { brief?: BriefView | null; workflow?: WorkflowView | null; onTab?: OpenTab; objections?: readonly ObjectionView[] }) {
  const findings: Finding[] = packet.findings ?? [];
  const circular = findings.filter((f) => f.code === "CIRCULAR_TRADING").sort(bySeverity)[0];
  // Low findings, except the policy agent's: those are already in the rules.
  const low = findings.filter((f) => f.severity === "LOW" && f.agent !== "policy");
  return (
    <div className="summary">
      <RedFlags policy_results={packet.policy_results ?? []} objections={objections ?? packet.objections ?? []} findings={findings} workflow={workflow} onTab={onTab} onEvidence={onEvidence} />
      {circular ? (
        <CircularBox finding={circular} onEvidence={onEvidence} />
      ) : (
        <LoanBox proposal={packet.proposal ?? {}} />
      )}
      <RulesBox results={packet.policy_results ?? []} onTab={onTab} />
      <Completeness results={packet.policy_results ?? []} documents={workflow === null ? null : workflow.documents.map((d) => d.doc_type)} />
      <CashFlow metrics={packet.metrics ?? []} onTab={onTab} />
      {low.length > 0 && <WorthALook findings={low} onEvidence={onEvidence} />}
      {brief !== null && brief.asks.length > 0 && <AskOwner asks={brief.asks} onTab={onTab} />}
      {workflow !== null && <Papers documents={workflow.documents} onTab={onTab} />}
    </div>
  );
}
