// What each step shows, one panel per agent. Everything is the agents' own stored output; the drawings only place it.
// Every document-derived string is rendered as plain text by React.
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { CaseDetail, FindingView, ObjectionView, ReviewPacket, WorkflowMonth, WorkflowView } from "../../api/types";
import { checkWords, ruleWords } from "../../lib/words";
import { Chip, type IconName, SourceChip } from "../../ui";
import { MoneyCircle, rupeesText } from "../case/MoneyCircle";
import { rateText } from "../case/SummaryTab";
import { circleNotChecked } from "../engine/results";
import { CAPS, factorWords } from "../engine/scoreWords";
import { evidenceWord } from "../EvidencePanel";
import { figure, figureSources, isPrepared, plural, ratioText } from "./story";

export interface PanelProps {
  workflow: WorkflowView;
  packet: ReviewPacket | null;
  detail: CaseDetail;
  onEvidence: (evIds: string[]) => void;
}

const DOC_WORDS: Record<string, string> = {
  BANK_STATEMENT: "Bank statement",
  GST_RETURN_1: "GST return (GSTR-1)",
  GST_RETURN_3B: "GST return (GSTR-3B)",
  ITR: "Income tax return",
  FINANCIAL_STATEMENTS: "Financial statements",
  KYC: "KYC record",
  UDYAM: "Udyam certificate",
  BUREAU_REPORT: "Credit bureau report",
  LOAN_APPLICATION: "Loan application",
};

const READ_WORDS: Record<string, [string, "ok" | "warn"]> = {
  PARSED: ["Read", "ok"],
  PARTIAL: ["Partly read", "warn"],
  FAILED: ["Could not be read", "warn"],
  NEEDS_PASSWORD: ["Needs a password", "warn"],
  REJECTED: ["Refused", "warn"],
};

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

export function IntakePanel({ workflow, detail }: PanelProps) {
  const prepared = isPrepared(workflow);
  const live = workflow.steps[0]?.state === "WORKING" || workflow.steps[0]?.state === "WAITING";
  return (
    <>
      <p className="step-lead">
        {workflow.status === "NEEDS_DOCS"
          ? "A bank statement of the business is needed. The case stopped here, so no other agent ran."
          : prepared
            ? `${plural(workflow.documents.length, "document")} for ${detail.applicant_label ?? "this case"}. This is a prepared demo case, so its documents were loaded as data.`
            : live
              ? "Each file is opened in its own locked-down process and searched for hidden text."
              : `The files of ${detail.applicant_label ?? "this case"} were opened, searched for hidden text and read.`}
      </p>
      <ul className="step-docs">
        {workflow.documents.map((d) => {
          const [words, tone] = READ_WORDS[d.read_status ?? ""] ?? [prepared ? "Loaded" : live ? "Waiting" : "Not read", prepared ? "ok" : "wait"];
          return (
            <li key={d.doc_id} className={`step-doc step-doc-${tone}`}>
              <span className="step-doc-name">{DOC_WORDS[d.doc_type] ?? d.doc_type}</span>
              <span className="step-doc-state">{words}</span>
            </li>
          );
        })}
      </ul>
      {workflow.documents.some((d) => d.read_status === "PARTIAL") && (
        <p>
          Partly read: something in the file could not be checked, for example a statement that prints no opening balance. It
          was reported, not guessed.
        </p>
      )}
    </>
  );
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
      <p className="step-lead">
        {average === undefined
          ? "The bank statement did not give a full monthly picture."
          : `About ${rupeesText(average)} came in each month.`}
      </p>
      {workflow.months.length > 0 && (
        <MonthBars months={workflow.months}>
          <Sources evIds={figureSources(workflow, "TOTAL_INFLOW")} onEvidence={onEvidence} />
        </MonthBars>
      )}
      <dl className="step-facts">
        <Fact label="Total money in" value={total === undefined ? "—" : rupeesText(total)} />
        <Fact label="Months covered" value={covered ?? "—"} />
        <Fact label="Cheque bounces" value={bounces ?? "—"} />
        <Fact label="Cover before the loan" value={ratioText(figure(workflow, "DSCR"))} />
      </dl>
    </>
  );
}

const SEVERITY = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"];
const FRAUD_WORDS: Record<string, string> = {
  GST_BANK_MISMATCH: "The bank and the GST return do not match",
  POSSIBLE_SAME_PARTY: "Two names look alike. They were not merged; the officer decides.",
};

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
      <p className="step-lead">
        {circular
          ? "Money went out through other parties and came back. Sales look bigger than they are."
          : found.some((f) => f.severity === "CRITICAL" || f.severity === "HIGH")
            ? "Something here needs a closer look."
            : `It ${circleNotChecked(packet) ? "checked the payments with each party" : "followed the money between parties"}${
                figure(workflow, "BANK_TO_GST_RATIO") === undefined
                  ? " and nothing serious came up. There was no GST return to compare with the bank."
                  : " and compared the bank with GST. Nothing serious came up."
              }`}
      </p>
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
                {line.text}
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
  if (!risk) return <p className="step-lead">This agent left no grade.</p>;
  const graded = risk.grade !== "INCONCLUSIVE";
  const cap = risk.caps.find((c) => c.capped_at === risk.grade);
  return (
    <div className="step-risk">
      <div className={graded ? "step-grade" : "step-grade step-grade-none"}>
        <span>{graded ? risk.grade : "?"}</span>
        <p>{graded ? `${risk.score_points} of ${risk.max_points} points` : "Not graded"}</p>
      </div>
      <div>
        <p className="step-lead">
          {!graded
            ? "A fact it needs is missing, so it gives no grade instead of a guess."
            : cap
              ? `The points look good, but ${CAPS[cap.cap_code] ?? "a finding"} caps the grade at ${cap.capped_at}, whatever the points.`
              : "The grade comes only from these points."}
        </p>
        <ul className="step-factors">
          {risk.factors.map((f) => (
            <li key={f.factor_code}>
              <span>{factorWords(f.factor_code)}</span>
              <progress value={f.points} max={f.max_points} aria-label={`${f.points} of ${f.max_points} points`} />
              <span className="mono">{f.status === "MISSING" ? "missing" : `${f.points}/${f.max_points}`}</span>
            </li>
          ))}
        </ul>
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
  const stopped = rules.filter((r) => r.rule_kind === "HARD" && r.outcome !== "PASS");
  return (
    <>
      <p className="step-lead">
        {rules.length === 0
          ? "No rule results are stored for this run."
          : stopped.length > 0
            ? `${stopped.length === 1 ? "One hard rule" : `${stopped.length} hard rules`} did not pass. That alone blocks the loan, whatever the other agents say.`
            : rules.every((r) => r.outcome === "PASS")
              ? "Every rule passed."
              : "No hard rule failed. The others need the officer's attention."}
      </p>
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
      <p className="step-lead">
        It could not find a loan it can support with the facts it has, so it proposes nothing instead of guessing.
      </p>
    );
  }
  return (
    <>
      <p className="step-lead">
        {p.binding_constraint === "REQUESTED"
          ? "The full amount fits what the business can repay. It is only a proposal: the rules and the officer still decide."
          : "The business can repay less than it asked for, so the loan was made smaller."}
      </p>
      <dl className="step-facts step-facts-big">
        <Fact label="Amount" value={rupeesText(p.amount_paise)} />
        <Fact label="Paid back in" value={`${p.tenure_months} months`} />
        <Fact label="Rate" value={rateText(p.rate_bp)} note={`for grade ${p.risk_grade}`} />
        <Fact label="Each month" value={rupeesText(p.emi_paise)} />
      </dl>
      <div className="step-cover">
        <h3>How many times the cash covers the debt</h3>
        <CoverBar label="Before this loan" value={figure(workflow, "DSCR")} />
        <CoverBar label="After this loan" value={figure(workflow, "DSCR_PROFORMA")} />
        <p className="muted">The line is our floor, 1.25 times. Below it, the loan is refused.</p>
      </div>
    </>
  );
}

export function ChallengerPanel({ packet, onEvidence }: PanelProps) {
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
      <p className="step-lead">
        {list.length === 0
          ? "It went through the whole case looking for a reason to refuse it, and found none."
          : hard
            ? "It found a reason that nobody can explain away. The rest need a written answer from the officer."
            : "It found points the officer has to answer in writing before approving."}
      </p>
      <ul className="step-lines">
        {list.map((g) => (
          <li key={`${g.o.blocker_class}:${g.o.code}`}>
            <span>
              <Chip tone={g.o.blocker_class === "HARD" ? "solid" : "warn"} icon={g.o.blocker_class === "HARD" ? "octagon-alert" : "triangle-alert"}>
                {g.o.blocker_class === "HARD" ? "Hard" : "Needs an answer"}
              </Chip>{" "}
              {checkWords(g.o.code)}
              {g.count > 1 ? ` (${g.count} times)` : ""}
            </span>
            <Sources evIds={g.evIds} onEvidence={onEvidence} />
          </li>
        ))}
      </ul>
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
      <p className="step-lead">
        {sentences.length === 0
          ? "No memo is stored for this run."
          : `${sourced} of ${sentences.length} sentences can be opened back to their source. Here is one from each part.`}
      </p>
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
  const blocked = packet?.blocking.blocked ?? false;
  const words: Record<string, [string, string]> = {
    APPROVED: ["Approved", "An officer approved this. It is saved as a draft sanction record, and no money moves."],
    REJECTED: ["Rejected", "An officer rejected this and wrote down the reason."],
    SENT_BACK: ["Sent back", "An officer sent this back and wrote down the reason."],
  };
  const decided = words[detail.status];
  const ready = detail.status === "AWAITING_APPROVAL" && packet !== null;
  const [title, text] =
    decided ??
    (!ready
      ? detail.status === "AWAITING_APPROVAL"
        ? ["Nothing to approve", "This case has no loan proposal, so nobody can approve it."]
        : ["Not reached", "The case has not come to the officer yet."]
      : blocked
        ? ["Blocked", "There is no Approve button on this case. The officer can reject it or send it back, and the server refuses an approval even if someone sends one by hand."]
        : ["Your decision", "Nothing blocks this case. The agents have done their part; now a person reads it and decides."]);
  const tone = detail.status === "APPROVED" || (ready && !blocked) ? "good" : ready || decided ? "bad" : "plain";
  return (
    <div className={`step-final step-final-${tone}`}>
      <p className="step-final-title">{title}</p>
      <p>{text}</p>
      <Link className="btn" to={`/cases/${encodeURIComponent(detail.case_id)}`}>
        {ready ? "Open the case and decide" : "Open the case"}
      </Link>
    </div>
  );
}
