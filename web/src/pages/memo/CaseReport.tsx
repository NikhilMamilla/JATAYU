// The case report (/cases/:caseId/report): which papers, which policy, what was proposed, who decided, and whether the
// stored files and the audit trail still fit. One read of the server, shown as a paper and printed by the browser.
import { type ReactNode, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { ApiClient } from "../../api/client";
import type { CaseReportView } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { BackLink } from "../../components/BackLink";
import { CaseError, STATUS_LABELS } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { whoText } from "../../lib/decision";
import { documentName } from "../../lib/documents";
import { formatWhen } from "../../lib/when";
import { objectionSentence } from "../../lib/words";
import { Icon, Loader, Logo } from "../../ui";

type Paper = CaseReportView["papers"][number];

const FILE: Record<Paper["file"], string> = {
  SAME: "Same file as uploaded",
  CHANGED: "Changed or missing",
  NOT_KEPT: "Demo data, no file kept",
};
const DID = { APPROVE: "Approved", REJECT: "Rejected", SEND_BACK: "Sent back" } as const;

const code = (text: string | null | undefined): ReactNode => (text ? <code className="gov-code">{text}</code> : "None");

function Rows({ label, rows }: { label: string; rows: [string, ReactNode][] }) {
  return (
    <table aria-label={label}>
      <tbody>{rows.map(([k, v]) => <tr key={k}><th scope="row">{k}</th><td>{v}</td></tr>)}</tbody>
    </table>
  );
}

/** What does not fit, in one box at the top. */
function problems(r: CaseReportView): string[] {
  const changed = r.papers.filter((p) => p.file === "CHANGED").length;
  return [
    changed > 0 ? `${changed === 1 ? "1 paper is" : `${changed} papers are`} changed or missing.` : "",
    r.audit.ok ? "" : `The audit trail does not fit from line ${r.audit.first_broken_seq ?? "?"}.`,
    r.decided_on_this === false ? "The decision was made on an earlier run, proposal or memo." : "",
  ].filter(Boolean);
}

export function ReportPaper({ report: r }: { report: CaseReportView }) {
  const { case: c, run } = r;
  const done = c.last_decision;
  const wrong = problems(r);
  return (
    <article className="printout gov-report" lang="en" aria-label="Case report" tabIndex={0}>
      <header>
        <p className="printout-logo"><Logo size={34} /> <strong>Saakshya<span>.</span></strong></p>
        <h2 className="printout-title">Case report</h2>
        <p className="printout-name">{c.applicant_label ?? c.case_id}</p>
        <p>Case {c.case_id}, version {c.case_version}. Made on {formatWhen(r.made_at)}.</p>
        {c.synthetic && <p><strong>Made-up data, for a demonstration.</strong></p>}
      </header>
      <p className={`printout-answer printout-answer-${wrong.length ? "stop" : "pass"}`}>
        {wrong.length ? wrong.join(" ") : "The stored files that were kept and the audit trail fit."}
      </p>
      <h2>The case</h2>
      <Rows label="The case" rows={[
        ["State", STATUS_LABELS[c.status]],
        ["Opened by", c.created_by_name ?? "The setup program"],
        ["Opened on", formatWhen(c.created_at)],
      ]} />
      <h2>The analysis</h2>
      {run ? (
        <Rows label="The analysis" rows={[
          ["Run", <>{run.run_no}, {code(run.run_id)}</>],
          ["Started", formatWhen(run.started_at)],
          ["Finished", run.finished_at ? formatWhen(run.finished_at) : "Not finished"],
          ["Policy", run.policy_name ? `${run.policy_name}, version ${run.policy_version}` : run.policy_hash ? "Another version than the one in use now" : "None"],
          ["Policy code", code(run.policy_hash)],
          ["Proposal code", code(run.proposal_hash)],
          ["Memo code", code(run.cam_hash)],
        ]} />
      ) : <p>Not analysed yet.</p>}
      <h2>The papers</h2>
      {r.papers.length === 0 ? <p>None.</p> : (
        <table aria-label="The papers">
          <thead><tr><th scope="col">Paper</th><th scope="col">Pages</th><th scope="col">Fingerprint (SHA-256)</th><th scope="col">Stored file</th></tr></thead>
          <tbody>{r.papers.map((p) => <tr key={p.doc_id}><td>{documentName(p.doc_type)}</td><td>{p.page_count}</td><td>{code(p.sha256)}</td><td>{FILE[p.file]}</td></tr>)}</tbody>
        </table>
      )}
      <h2>The objections</h2>
      {r.objections.length === 0 ? <p>None.</p> : (
        <ol>
          {r.objections.map((o) => (
            <li key={o.objection_id}>
              {objectionSentence(o.text)}{" "}
              {o.answer_text
                ? <><em>Answered by {o.answered_by_name ?? "an unknown user"}{o.answered_at ? ` on ${formatWhen(o.answered_at)}` : ""}:</em> {o.answer_text}</>
                : <em>{o.blocker_class === "HARD" ? "Blocks the loan." : "Not answered."}</em>}
            </li>
          ))}
        </ol>
      )}
      <section className="printout-decision">
        <h2>The decision</h2>
        {done ? (
          <Rows label="The decision" rows={[
            ["Decision", DID[done.kind]],
            ["By", whoText(done)],
            ["On", formatWhen(done.decided_at)],
            ["Reason", done.reason_text.trim() || "None written"],
            ["Decided on", r.decided_on_this ? `This run, proposal and memo (run ${done.run_no})` : `Run ${done.run_no}, not what is shown here`],
          ]} />
        ) : <p>No decision yet.</p>}
      </section>
      <h2>The audit trail</h2>
      <Rows label="The audit trail" rows={[
        ["Check", r.audit.ok ? `All ${r.audit.events_checked} lines fit` : `Does not fit from line ${r.audit.first_broken_seq ?? "?"}`],
        ["Last line", r.checkpoint.seq],
        ["Seal of the last line", code(r.checkpoint.hash)],
      ]} />
      <p className="printout-small">Keep this paper: the seal shows later whether a line up to {r.checkpoint.seq} was changed or removed.</p>
      <h2>What this report does not prove</h2>
      <ol>{r.not_proved.map((line) => <li key={line}>{line}</li>)}</ol>
    </article>
  );
}

export function ReportLink({ caseId }: { caseId: string }) {
  return <Link className="btn" to={`/cases/${encodeURIComponent(caseId)}/report`}>Print the case report</Link>;
}

export function ReportPage() {
  const { caseId = "" } = useParams();
  const { client } = useAuth();
  return <CaseReport key={caseId} caseId={caseId} client={client} />;
}

export function CaseReport({ caseId, client }: { caseId: string; client: Pick<ApiClient, "getCaseReport"> }) {
  const [error, setError] = useState<ApiError | null>(null);
  const [report, setReport] = useState<CaseReportView | null>(null);
  useEffect(() => {
    let active = true;
    client.getCaseReport(caseId).then((next) => active && setReport(next), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client, caseId]);
  const name = report ? report.case.applicant_label ?? report.case.case_id : null;
  useEffect(() => {
    if (name === null) return;
    const title = document.title;
    document.title = `Case report, ${name}`; // the name the browser gives the file
    return () => { document.title = title; };
  }, [name]);
  return (
    <section className="memo-page" aria-labelledby="report-title">
      <div className="memo-bar">
        <BackLink to={`/cases/${encodeURIComponent(caseId)}`}>{name ?? "Back to case"}</BackLink>
        <h1 id="report-title">Case report</h1>
        <button type="button" className="btn-main" disabled={report === null} onClick={() => window.print()}><Icon name="file-text" /> Print or save as PDF</button>
      </div>
      {report === null && error === null && <Loader>Preparing the report…</Loader>}
      {error && <CaseError error={error} />}
      {report && <ReportPaper report={report} />}
    </section>
  );
}
