// The credit memo as a clean paper (/cases/:caseId/memo), printed by the browser on A4. The paper is shown and can be
// printed only after every source has arrived; styles/print.css hides the rest of the app while it prints. A read only.
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { ApiClient } from "../../api/client";
import type { CaseDetail, CaseStatus, EvidenceView, ReviewPacket, WorkflowRisk } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { BackLink } from "../../components/BackLink";
import { CaseError } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { roleText, whoText } from "../../lib/decision";
import { MEMO_LATER, memoLine, saysMore } from "../../lib/memoLine";
import { gradeOnHold, HOLD_WORD } from "../../lib/gradeHold";
import { formatWhen } from "../../lib/when";
import { Icon, Loader, Logo } from "../../ui";
import { CAPS } from "../engine/scoreWords";
import { hardStopClause } from "../../lib/ruleOutcome";
import { objectionSentence, ruleValue, ruleWords } from "../../lib/words";
import { coverAfterLoan, coverLimit, twoDecimalsDown } from "../case/DecisionBanner";
import { PrintedObjectionCount } from "../case/ObjectionCount";
import { sectionWords } from "../case/MemoTab";
import { rulesInOrder } from "../case/RulesTab";
import { rateText } from "../case/SummaryTab";
import { MAX_EVIDENCE_BATCH, rupees } from "../EvidencePanel";
import { numberSources } from "./sources";

export type PrintClient = Pick<ApiClient, "getCase" | "getReview" | "getWorkflow" | "getEvidenceList">;
export interface PaperData {
  detail: CaseDetail;
  packet: ReviewPacket;
  risk: WorkflowRisk | null;
  sources: ReadonlyMap<string, EvidenceView>;
  printedAt: string;
}

const DECIDED: Partial<Record<CaseStatus, string>> = { APPROVED: "Approved", REJECTED: "Rejected", SENT_BACK: "Sent back" };
const RESULT: Record<string, string> = { PASS: "Passed", FAIL: "Did not pass", UNKNOWN: "Not checked" };

async function loadPaper(client: PrintClient, caseId: string): Promise<PaperData> {
  const [detail, packet, workflow] = await Promise.all([client.getCase(caseId), client.getReview(caseId), client.getWorkflow(caseId)]);
  const ids = [...new Set(packet.cam.sentences.filter((s) => s.status === "OK").flatMap((s) => s.ev_ids))];
  const sources = new Map<string, EvidenceView>();
  for (let i = 0; i < ids.length; i += MAX_EVIDENCE_BATCH) {
    for (const v of (await client.getEvidenceList(caseId, ids.slice(i, i + MAX_EVIDENCE_BATCH))).items) sources.set(v.ev_id, v);
  }
  return { detail, packet, risk: workflow.risk ?? null, sources, printedAt: new Date().toISOString() };
}

/** Money without empty paise: ₹20,00,000.00 becomes ₹20,00,000, and ₹65,477.44 stays. */
const tidy = (text: string) => text.replace(/(₹[\d,]*\d)\.00(?!\d)/g, "$1");
/** A cover of 1.4433 is 1.44 here, rounded down, as in the box at the top. */
const shortValue = (value: string) => (/^-?\d+\.\d{3,}$/.test(value) ? twoDecimalsDown(value) : tidy(value));

type Tone = "pass" | "stop" | "warn";

/** The answer in one line, as the case page gives it, and its colour. */
function answer(detail: CaseDetail, packet: ReviewPacket): [text: string, tone: Tone] {
  const decided = DECIDED[detail.status];
  if (decided) return [`${decided} by an officer.`, detail.status === "APPROVED" ? "pass" : detail.status === "REJECTED" ? "stop" : "warn"];
  const hard = packet.policy_results.filter((r) => r.rule_kind === "HARD" && r.outcome !== "PASS");
  if (hard.length > 0) return [`Blocked: ${hardStopClause(hard, false)}`, "stop"];
  if (packet.blocking.open_hard > 0) return ["Blocked: a hard objection is open.", "stop"];
  if (packet.objections.some((o) => o.status === "OPEN")) return ["Not yet: the officer has to answer the objections first.", "warn"];
  return ["Can be approved. An officer decides.", "pass"];
}

/** "A, 97 of 100 points", or why good points still give a low grade. */
function gradeText(grade: string, risk: WorkflowRisk | null): string {
  if (grade === "INCONCLUSIVE") return "Not graded";
  if (!risk) return grade;
  const points = `${risk.score_points} of ${risk.max_points} points`;
  const cap = risk.caps.find((c) => c.capped_at === risk.grade);
  return cap && grade === risk.grade ? `${grade} (${points}, held at ${grade} by ${CAPS[cap.cap_code] ?? "a finding"})` : `${grade}, ${points}`;
}

/** The grade line of the paper: on hold (lib/gradeHold) as on the case page, with the calculated grade kept. */
function gradeLine(detail: CaseDetail, packet: ReviewPacket, risk: WorkflowRisk | null): string {
  const text = gradeText(packet.proposal.risk_grade, risk);
  return gradeOnHold(packet, detail.status) ? `${HOLD_WORD}. Calculated grade ${text}. Unresolved serious findings.` : text;
}

export function Paper({ data }: { data: PaperData }) {
  const { detail, packet, risk } = data;
  const { proposal, cam } = packet;
  const noLoan = proposal.binding_constraint === "NONE_FEASIBLE";
  const src = numberSources(data.sources);
  const cover = coverAfterLoan(packet.metrics);
  const limit = coverLimit(packet);
  const kept = cam.sentences.filter((s) => s.status === "OK");
  const sections = [...new Set(kept.map((s) => s.section))];
  const [say, tone] = answer(detail, packet);
  const done = DECIDED[detail.status] ? detail.last_decision : null;
  const signed = detail.status === "APPROVED" && done?.kind === "APPROVE" && done.decided_by_name ? done : null;
  const facts: [string, string][] = [
    ["Asked for", detail.requested_amount_paise === null || detail.requested_amount_paise === undefined ? "Not known" : rupees(detail.requested_amount_paise)],
    ["Proposed loan", noLoan ? "No loan fits" : rupees(proposal.amount_paise)],
    ["Time", noLoan ? "None" : `${proposal.tenure_months} months`],
    ["Rate", noLoan ? "None" : rateText(proposal.rate_bp)],
    ["Monthly payment (EMI)", noLoan ? "None" : rupees(proposal.emi_paise)],
    ["Risk grade", gradeLine(detail, packet, risk)],
    ["Cover after this loan", cover === null ? "Not known" : `${cover}${limit ? `, needs ${limit}` : ""}`],
  ];
  return (
    <article className="printout" lang="en" aria-label="Credit memo" tabIndex={0}>
      <header>
        <p className="printout-logo"><Logo size={34} /> <strong>Saakshya<span>.</span></strong></p>
        <h2 className="printout-title">Credit appraisal memo</h2>
        <p className="printout-name">{detail.applicant_label ?? detail.case_id}</p>
        <p>Case {detail.case_id}, version {packet.case_version}, run {packet.run_no}. Printed on {formatWhen(data.printedAt)}.</p>
        <p><strong>Made-up data, for a demonstration.</strong></p>
      </header>
      <dl className="printout-facts">
        {facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl>
      <p className={`printout-answer printout-answer-${tone}`}>{say}</p>
      <PrintedObjectionCount objections={packet.objections} rules={packet.policy_results} />
      <h2>The memo</h2>
      {saysMore(kept.map((s) => s.text), packet.objections, detail.status) && <p className="printout-small">{MEMO_LATER}</p>}
      {sections.map((section) => (
        <section key={section}>
          <h3>{sectionWords(section)}</h3>
          {kept.filter((s) => s.section === section).map((s) => (
            <p key={s.sentence_id}>
              {tidy(memoLine(s.text, packet.objections, detail.status).replace(", which can be opened here.", "."))}{" "}
              {s.ev_ids.length > 0 ? <sup>{numbersText(src.numbers(s.ev_ids, s.text.startsWith("The fraud checks found")))}</sup> : <span className="printout-small">(no source)</span>}
            </p>
          ))}
        </section>
      ))}
      {cam.deleted_count > 0 && <p className="printout-small">{cam.deleted_count === 1 ? "1 sentence was" : `${cam.deleted_count} sentences were`} left out, because no paper proves {cam.deleted_count === 1 ? "it" : "them"}.</p>}
      {cam.limitations.map((l) => <p key={l} className="printout-small">{tidy(l)}</p>)}
      <h2>The rules</h2>
      <table>
        <thead><tr><th scope="col">Rule</th><th scope="col">Needed</th><th scope="col">Found</th><th scope="col">Result</th></tr></thead>
        <tbody>
          {rulesInOrder(packet.policy_results).map((r) => {
            const { value, limit: needed } = ruleValue(r);
            return <tr key={r.rule_id}><td>{ruleWords(r.rule_id)}{r.rule_kind === "HARD" ? " (hard)" : ""}</td><td>{tidy(needed)}</td><td>{shortValue(value)}</td><td>{RESULT[r.outcome]}</td></tr>;
          })}
        </tbody>
      </table>
      <h2>The objections</h2>
      {packet.objections.length === 0 ? <p>None.</p> : (
        <ol className="printout-objections">
          {packet.objections.map((o) => (
            <li key={o.objection_id}>
              {tidy(objectionSentence(o.text, packet.policy_results))} <em>{o.answer_text ? "Answered:" : o.blocker_class === "HARD" ? "Blocks the loan." : "Not answered."}</em> {o.answer_text}
            </li>
          ))}
        </ol>
      )}
      <section className="printout-decision">
        <h2>The decision</h2>
        {done ? (
          <>
            <p><strong>{DECIDED[detail.status]}</strong> by {whoText(done)} on {formatWhen(done.decided_at)}.</p>
            {done.reason_text.trim() !== "" && <p>Reason: {done.reason_text}</p>}
            {signed && (
              <div className="printout-signed">
                <p className="printout-signature">{signed.decided_by_name}</p>
                <p>Signed in Saakshya, {roleText(signed)}, {formatWhen(signed.decided_at)}</p>
                {/* Only the memo of the run that was decided: the hash on the page belongs to packet.run_no. */}
                {signed.run_no === packet.run_no && <p>Memo code <code>{packet.cam_hash.slice(0, 8)}</code></p>}
              </div>
            )}
          </>
        ) : (
          <>
            <p>No decision yet.</p>
            <p className="printout-sign">Name, date and signature</p>
          </>
        )}
      </section>
      <h2>The sources</h2>
      <ol className="printout-sources">{src.list().map((line, i) => <li key={i}>[{i + 1}] {line}</li>)}</ol>
    </article>
  );
}

/** [1] or [1, 2] or, for a long unbroken row, [4 to 15]. */
export function numbersText(numbers: readonly number[]): string {
  const sorted = [...numbers].sort((a, b) => a - b);
  const parts: string[] = [];
  for (let i = 0; i < sorted.length; ) {
    let j = i;
    while (sorted[j + 1] === (sorted[j] ?? 0) + 1) j += 1;
    parts.push(j - i >= 2 ? `${sorted[i]} to ${sorted[j]}` : sorted.slice(i, j + 1).join(", "));
    i = j + 1;
  }
  return `[${parts.join(", ")}]`;
}

/** The way to the paper, from the memo of a case, its decision and the register. */
export function MemoLink({ caseId, children = "Print or save as PDF" }: { caseId: string; children?: string }) {
  return <Link className="btn" to={`/cases/${encodeURIComponent(caseId)}/memo`}>{children}</Link>;
}

export function MemoPage() {
  const { caseId = "" } = useParams();
  const { client } = useAuth();
  return <PrintedMemo key={caseId} caseId={caseId} client={client} />;
}

export function PrintedMemo({ caseId, client }: { caseId: string; client: PrintClient }) {
  const [error, setError] = useState<ApiError | null>(null);
  const [data, setData] = useState<PaperData | null>(null);
  useEffect(() => {
    let active = true;
    loadPaper(client, caseId).then((next) => active && setData(next), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client, caseId]);
  useEffect(() => {
    if (data === null) return;
    const title = document.title;
    document.title = `Credit memo, ${data.detail.applicant_label ?? data.detail.case_id}`; // the name the browser gives the file
    return () => { document.title = title; };
  }, [data]);
  const empty = data !== null && !data.packet.cam.sentences.some((s) => s.status === "OK");
  return (
    <section className="memo-page" aria-labelledby="memo-title">
      <div className="memo-bar">
        <BackLink to={`/cases/${encodeURIComponent(caseId)}`}>{data?.detail.applicant_label ?? "Back to case"}</BackLink>
        <h1 id="memo-title">Printed memo</h1>
        <button type="button" className="btn-main" disabled={data === null || empty} onClick={() => window.print()}><Icon name="file-text" /> Print or save as PDF</button>
      </div>
      {data === null && error === null && <Loader>Preparing the paper…</Loader>}
      {empty && <p className="muted" role="status">This case has no memo yet, so there is nothing to print.</p>}
      {error && (error.code === "E-API-008" ? <p className="muted" role="status">This case has no memo yet, so there is nothing to print.</p> : <CaseError error={error} />)}
      {data && !empty && <Paper data={data} />}
    </section>
  );
}
