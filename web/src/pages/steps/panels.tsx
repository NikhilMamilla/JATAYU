// What each step shows, one panel per agent. Everything is the agents' own stored output; the drawings only place it.
// Every document-derived string is rendered as plain text by React.
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { CaseDetail, FindingView, ObjectionView, ReviewPacket, WorkflowMonth, WorkflowView } from "../../api/types";
import { DocumentList } from "../../components/DocumentList";
import type { PageClient } from "../../components/PageViewer";
import { Why } from "../../components/Why";
import { decidedText } from "../../lib/decision";
import { checkWords, findingSentence, ruleWords } from "../../lib/words";
import { RuleNotes } from "../case/RuleNotes";
import { Chip, type IconName, SourceChip } from "../../ui";
import { MoneyCircle, rupeesText } from "../case/MoneyCircle";
import { rateText } from "../case/SummaryTab";
import { factorWords } from "../engine/scoreWords";
import { evidenceWord } from "../EvidencePanel";
import { officerTitle } from "./brief";
import { figure, figureSources, ratioText } from "./story";

export interface PanelProps {
  workflow: WorkflowView;
  packet: ReviewPacket | null;
  detail: CaseDetail;
  onEvidence: (evIds: string[]) => void;
  /** For the View buttons. Without it the documents are only listed. */
  client?: Partial<PageClient>;
}

function Fact({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="step-fact">
      <dt>{label}</dt>
      <dd>{value}</dd>
      {note && <dd className="step-fact-note">{note}</dd>}
    </div>
  );
}

function Sources({ evIds, onEvidence }: { evIds: string[]; onEvidence: PanelProps["onEvidence"] }) {
  return evIds.length > 0 ? <SourceChip evIds={evIds} noun={evidenceWord(evIds)} onOpen={onEvidence} /> : null;
}

export function IntakePanel({ workflow, detail, client }: PanelProps) {
  return <DocumentList documents={workflow.documents} caseId={detail.case_id} client={client} />;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function monthText(label: string): string {
  const m = /^(\d{4})-(\d{2})$/.exec(label);
  return m ? `${MONTHS[Number(m[2]) - 1] ?? m[2]} ${m[1]?.slice(2)}` : label;
}

/** Two bars a month: money in, money out. Heights are for the eye; the exact amounts are in the table below it. */
export function MonthBars({ months, children }: { months: WorkflowMonth[]; children?: ReactNode }) {
  const top = Math.max(1, ...months.flatMap((m) => [m.inflow_paise, m.outflow_paise]));
  const W = 760;
  const H = 168;
  const slot = W / months.length;
  const bar = Math.min(34, slot * 0.32);
  const h = (paise: number) => Math.max(1, Math.round((paise / top) * (H - 8)));
  const few = months.length <= 4;
  return (
    <figure className="step-bars">
      <figcaption>
        <span className="step-key step-key-in">Money in</span>
        <span className="step-key step-key-out">Money out</span>
        {children}
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H + 44}`} role="img" aria-label="Money in and money out for each month">
        <line className="step-axis" x1="0" x2={W} y1={H + 20.5} y2={H + 20.5} />
        {months.map((m, i) => {
          const mid = slot * i + slot / 2;
          return (
            <g key={m.label}>
              <title>{`${monthText(m.label)}: ${rupeesText(m.inflow_paise)} in, ${rupeesText(m.outflow_paise)} out`}</title>
              <rect className="step-bar-in" x={mid - bar - 2} y={H + 20 - h(m.inflow_paise)} width={bar} height={h(m.inflow_paise)} />
              <rect className="step-bar-out" x={mid + 2} y={H + 20 - h(m.outflow_paise)} width={bar} height={h(m.outflow_paise)} />
              {few && (
                <text className="step-bar-value" x={mid - bar / 2 - 2} y={H + 14 - h(m.inflow_paise)} textAnchor="middle">
                  {rupeesText(m.inflow_paise)}
                </text>
              )}
              <text className="step-bar-label" x={mid} y={H + 38} textAnchor="middle">
                {monthText(m.label)}
              </text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

export function CashFlowPanel({ workflow, onEvidence }: PanelProps) {
  const average = figure(workflow, "AVG_MONTHLY_TURNOVER");
  const covered = figure(workflow, "MONTHS_COVERED");
  const bounces = figure(workflow, "BOUNCE_COUNT");
  const total = figure(workflow, "TOTAL_INFLOW");
  return (
    <>
      {workflow.months.length > 0 && (
        <MonthBars months={workflow.months}>
          <Sources evIds={figureSources(workflow, "TOTAL_INFLOW")} onEvidence={onEvidence} />
        </MonthBars>
      )}
      <dl className="step-facts">
        <Fact label="Total money in" value={total === undefined ? "—" : rupeesText(total)} />
        <Fact label="Months covered" value={covered ?? "—"} />
        <Fact label="Cheque bounces" value={bounces ?? "—"} />
        <Fact label="Cover before this loan" value={ratioText(figure(workflow, "DSCR"))} />
      </dl>
      <Talk workflow={workflow} onEvidence={onEvidence} code="ROW_IN_DOUBT" asked="Intake told Cash flow" answered="Cash flow answered the Challenger" />
    </>
  );
}

const SEVERITY = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"];
const FRAUD_WORDS: Record<string, string> = {
  GST_BANK_MISMATCH: "The bank and the GST return do not match",
  POSSIBLE_SAME_PARTY: "Two names look alike. They were not merged; the officer decides.",
};

/** One message and its answer, in the agents' own words. Nothing is shown when there was no message. */
function Talk({ workflow, onEvidence, code, asked, answered }: Pick<PanelProps, "workflow" | "onEvidence"> & { code: string; asked: string; answered: string }) {
  const said = [
    { who: asked, message: workflow.messages.find((m) => m.code === code) },
    { who: answered, message: workflow.messages.find((m) => m.code === `${code}_ANSWER`) },
  ];
  if (!said[0]?.message) return null;
  return (
    <div className="step-talk" aria-label="Message between two agents">
      {said.map(
        ({ who, message }, i) =>
          message && (
            <div key={who} className={i === 0 ? "step-say" : "step-say step-say-back"}>
              <p className="step-who">
                {who} <Sources evIds={message.ev_ids} onEvidence={onEvidence} />
              </p>
              <p>“{message.text}”</p>
            </div>
          ),
      )}
    </div>
  );
}

/** The real exchange between two agents, when there was one: the question Fraud sent, and Cash flow's new total. */
export function Exchange({ workflow, onEvidence }: Pick<PanelProps, "workflow" | "onEvidence">) {
  const question = workflow.messages.find((m) => m.kind === "REQUEST_RECHECK" && m.to === "cash_flow");
  const before = figure(workflow, "TOTAL_INFLOW");
  const after = figure(workflow, "TOTAL_INFLOW_ADJ");
  if (!question) return null;
  return (
    <div className="step-talk" aria-label="Message between two agents">
      <div className="step-say">
        <p className="step-who">
          Fraud asked Cash flow <Sources evIds={question.ev_ids} onEvidence={onEvidence} />
        </p>
        <p>“{question.text}”</p>
      </div>
      {before !== undefined && after !== undefined && (
        <div className="step-say step-say-back">
          <p className="step-who">Cash flow counted again</p>
          <p className="step-change">
            <s>{rupeesText(before)}</s> <strong>{rupeesText(after)}</strong>
          </p>
          <p className="muted">Money in, with that money left out.</p>
        </div>
      )}
    </div>
  );
}

export function FraudPanel({ workflow, packet, onEvidence }: PanelProps) {
  const found: FindingView[] = (packet?.findings ?? [])
    .filter((f) => f.agent === "fraud")
    .sort((a, b) => SEVERITY.indexOf(a.severity) - SEVERITY.indexOf(b.severity));
  const circular = found.find((f) => f.code === "CIRCULAR_TRADING");
  const rest = found.filter((f) => f !== circular);
  const lines = new Map<string, { text: string; severity: string; evIds: string[]; count: number }>();
  for (const f of rest) {
    const line = lines.get(f.code);
    if (line) {
      line.count += 1;
      line.evIds = [...new Set([...line.evIds, ...f.ev_ids])];
    } else lines.set(f.code, { text: FRAUD_WORDS[f.code] ?? f.text, severity: f.severity, evIds: f.ev_ids, count: 1 });
  }
  return (
    <>
      {circular?.money_circle && (
        <div className="step-circle">
          <MoneyCircle {...circular.money_circle} sentence={circular.text} />
          <Sources evIds={circular.ev_ids} onEvidence={onEvidence} />
        </div>
      )}
      <Exchange workflow={workflow} onEvidence={onEvidence} />
      {lines.size > 0 && (
        <ul className="step-lines">
          {[...lines].map(([code, line]) => (
            <li key={code}>
              <span>
                {findingSentence(line.text)}
                {line.count > 1 ? ` (${line.count} times)` : ""}
              </span>
              <Sources evIds={line.evIds} onEvidence={onEvidence} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export function RiskPanel({ workflow }: PanelProps) {
  const risk = workflow.risk;
  if (!risk) return <p>This agent left no grade.</p>;
  const graded = risk.grade !== "INCONCLUSIVE";
  const missing = risk.factors.filter((f) => f.status === "MISSING").map((f) => factorWords(f.factor_code).toLowerCase());
  return (
    <div className="step-risk">
      <div className={graded ? "step-grade" : "step-grade step-grade-none"}>
        <span>{graded ? risk.grade : "?"}</span>
        <p>{graded ? `${risk.score_points} of ${risk.max_points} points` : "Not graded"}</p>
      </div>
      <div>
        <ul className="step-factors">
          {risk.factors.map((f) => (
            <li key={f.factor_code}>
              <span>{factorWords(f.factor_code)}</span>
              <progress value={f.points} max={f.max_points} aria-label={`${f.points} of ${f.max_points} points`} />
              <span className="mono">{f.status === "MISSING" ? "missing" : `${f.points}/${f.max_points}`}</span>
            </li>
          ))}
        </ul>
        {!graded && missing.length > 0 && (
          <Why question="Why is there no grade?">
            Nothing is known about: {missing.join(", ")}. A grade given anyway would be a guess, so there is none, and without a
            grade the loan cannot be approved.
          </Why>
        )}
      </div>
    </div>
  );
}

const OUTCOME: Record<string, [string, IconName, string]> = {
  PASS: ["Passed", "check", "pass"],
  FAIL: ["Failed", "x", "stop"],
  UNKNOWN: ["Not checked", "circle-help", "warn"],
};

export function PolicyPanel({ packet }: PanelProps) {
  const rules = [...(packet?.policy_results ?? [])].sort(
    (a, b) =>
      ["FAIL", "UNKNOWN", "PASS"].indexOf(a.outcome) - ["FAIL", "UNKNOWN", "PASS"].indexOf(b.outcome) ||
      Number(a.rule_kind === "SOFT") - Number(b.rule_kind === "SOFT") ||
      a.rule_id.localeCompare(b.rule_id),
  );
  return (
    <>
      <ul className="step-rules">
        {rules.map((r) => {
          const [words, icon, tone] = OUTCOME[r.outcome] ?? ["—", "minus", "plain"];
          return (
            <li key={r.rule_id} className={`step-rule step-rule-${tone}`}>
              <span className="step-rule-name">{ruleWords(r.rule_id)}</span>
              <span className="step-rule-foot">
                <Chip tone={tone as "pass" | "stop" | "warn"} icon={icon}>
                  {words}
                </Chip>
                {r.rule_kind === "HARD" && <span className="step-hard">Hard rule</span>}
              </span>
            </li>
          );
        })}
      </ul>
      {rules.length > 0 && <RuleNotes unknown={rules.some((r) => r.outcome === "UNKNOWN")} />}
    </>
  );
}

function CoverBar({ label, value }: { label: string; value: string | undefined }) {
  const width = value === undefined ? 0 : Math.min(100, Number(value) * 25);
  return (
    <div className="step-cover-row">
      <span>{label}</span>
      <span className="step-cover-track" aria-hidden="true">
        <span className="step-cover-fill" style={{ width: `${width}%` }} />
        <span className="step-cover-floor" />
      </span>
      <strong className="mono">{ratioText(value)}</strong>
    </div>
  );
}

export function StructuringPanel({ workflow, packet }: PanelProps) {
  const p = packet?.proposal;
  if (!p || p.binding_constraint === "NONE_FEASIBLE") {
    return (
      <Why question="Why is there no loan?">
        A loan is worked out from the grade, the free cash and the loans the business already pays. When one of them is
        missing, or nothing fits, it proposes nothing.
      </Why>
    );
  }
  return (
    <>
      <dl className="step-facts step-facts-big">
        <Fact label="Amount" value={rupeesText(p.amount_paise)} />
        <Fact label="Paid back in" value={`${p.tenure_months} months`} />
        <Fact label="Rate" value={rateText(p.rate_bp)} note={`for grade ${p.risk_grade}`} />
        <Fact label="Each month" value={rupeesText(p.emi_paise)} />
      </dl>
      <div className="step-cover">
        <h3>Cover: how many times the free cash of a year can pay the loan instalments of a year</h3>
        <CoverBar label="Before this loan" value={figure(workflow, "DSCR")} />
        <CoverBar label="After this loan" value={figure(workflow, "DSCR_PROFORMA")} />
        <p className="muted">The orange line is the lowest allowed, 1.25 times. Below it, the loan is refused.</p>
      </div>
    </>
  );
}

export function ChallengerPanel({ workflow, packet, onEvidence }: PanelProps) {
  const groups = new Map<string, { o: ObjectionView; count: number; evIds: string[] }>();
  for (const o of packet?.objections ?? []) {
    const key = `${o.blocker_class}:${o.code}`;
    const g = groups.get(key);
    if (g) {
      g.count += 1;
      g.evIds = [...new Set([...g.evIds, ...o.ev_ids])];
    } else groups.set(key, { o, count: 1, evIds: o.ev_ids });
  }
  const list = [...groups.values()].sort((a, b) => Number(a.o.blocker_class !== "HARD") - Number(b.o.blocker_class !== "HARD"));
  const hard = list.some((g) => g.o.blocker_class === "HARD");
  return (
    <>
      <ul className="step-lines">
        {list.map((g) => (
          <li key={`${g.o.blocker_class}:${g.o.code}`}>
            <span>
              <Chip tone={g.o.blocker_class === "HARD" ? "solid" : "warn"} icon={g.o.blocker_class === "HARD" ? "octagon-alert" : "triangle-alert"}>
                {g.o.blocker_class === "HARD" ? "Blocks the loan" : "Needs an answer"}
              </Chip>{" "}
              {checkWords(g.o.code, g.o.blocker_class)}
              {g.count > 1 ? ` (${g.count} times)` : ""}
            </span>
            <Sources evIds={g.evIds} onEvidence={onEvidence} />
          </li>
        ))}
      </ul>
      <Talk workflow={workflow} onEvidence={onEvidence} code="STRESS_COVER" asked="Challenger asked Structuring" answered="Structuring answered" />
    </>
  );
}

const MEMO_SECTIONS = ["applicant", "cash_flow", "fraud", "credit_risk", "policy", "proposal"];

export function MemoPanel({ packet, onEvidence }: PanelProps) {
  const sentences = packet?.cam.sentences ?? [];
  const shown = MEMO_SECTIONS.flatMap((section) => sentences.find((s) => s.section === section) ?? []);
  const sourced = sentences.filter((s) => s.ev_ids.length > 0).length;
  return (
    <>
      <div className="step-memo">
        {shown.map((s) => (
          <p key={s.sentence_id}>
            {s.text} <Sources evIds={s.ev_ids} onEvidence={onEvidence} />
          </p>
        ))}
      </div>
    </>
  );
}

export function OfficerPanel({ packet, detail }: PanelProps) {
  const title = officerTitle(detail, packet);
  const ready = detail.status === "AWAITING_APPROVAL" && packet !== null;
  const blocked = packet?.blocking.blocked ?? false;
  const good = detail.status === "APPROVED" || (ready && !blocked);
  const bad = detail.status === "REJECTED" || detail.status === "SENT_BACK" || detail.status === "AWAITING_APPROVAL";
  return (
    <div className={`step-final step-final-${good ? "good" : bad ? "bad" : "plain"}`}>
      <p className="step-final-title">{title}</p>
      {detail.last_decision && detail.status !== "AWAITING_APPROVAL" && <p>{decidedText(detail.last_decision)}</p>}
      <Link className="btn" to={`/cases/${encodeURIComponent(detail.case_id)}`}>
        {ready ? "Open the case and decide" : "Open the case"}
      </Link>
    </div>
  );
}
