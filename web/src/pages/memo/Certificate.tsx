// The decision certificate (/cases/:caseId/certificate): what was decided, by whom and when, and whether the stored
// loan, memo and audit trail still give what was recorded at the decision. One read of the server (GET
// /cases/{id}/certificate), shown as one paper and printed by the browser. Each check is said in words; colour only
// repeats it. Nothing is green before the answer is here, and nothing after an error.
import { type ReactNode, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { ApiClient } from "../../api/client";
import type { CertificateView } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { BackLink } from "../../components/BackLink";
import { CaseError } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { formatWhen } from "../../lib/when";
import { ruleValue, ruleWords } from "../../lib/words";
import { Icon, Loader, Logo, Message } from "../../ui";
import { rupeesText } from "../case/MoneyCircle";
import { rateText } from "../case/SummaryTab";

type Check = CertificateView["checks"][number];

const CHECK: Record<Check["name"], string> = {
  PROPOSAL_HASH: "The approved loan",
  MEMO_HASH: "The memo",
  AUDIT_LOG: "The audit trail",
  APPROVER_AND_TIME: "The approver and the time",
};
const DID: Record<string, string> = { APPROVE: "Approved", REJECT: "Rejected", SEND_BACK: "Sent back" };
const OUTCOME: Record<string, string> = { PASS: "Passed", FAIL: "Did not pass", UNKNOWN: "Could not be checked" };
const SHORT = 12;

/** The first 12 characters, and the whole code one click away. */
function Code({ value }: { value: string | null }) {
  if (!value) return <>None</>;
  return (
    <span className="cert-code">
      <details>
        <summary><code className="gov-code">{value.slice(0, SHORT)}…</code></summary>
        <code className="gov-code">{value}</code>
      </details>
      <code className="gov-code cert-print-only">{value}</code>
    </span>
  );
}

function Rows({ label, rows }: { label: string; rows: [string, ReactNode][] }) {
  return (
    <table aria-label={label}>
      <tbody>{rows.map(([k, v]) => <tr key={k}><th scope="row">{k}</th><td>{v}</td></tr>)}</tbody>
    </table>
  );
}

/** The line at the top: a match only when every check matches, and even then it says what was not checked. */
function answer(c: CertificateView): string {
  const bad = c.checks.filter((k) => k.result !== "MATCH");
  if (!c.all_match || bad.length > 0) {
    const names = bad.map((k) => CHECK[k.name]).join(", ");
    return `${bad.length === 1 ? "1 check does not match" : `${bad.length} checks do not match`}: ${names}.`;
  }
  const n = c.not_checked.length;
  return `All four checks match.${n === 0 ? "" : ` ${n === 1 ? "1 thing was" : `${n} things were`} not checked: see the box below.`}`;
}

export function CertificatePaper({ cert: c }: { cert: CertificateView }) {
  const ok = c.all_match && c.checks.every((k) => k.result === "MATCH");
  return (
    <article className="printout cert" lang="en" aria-label="Decision certificate" tabIndex={0}>
      <header>
        <p className="printout-logo"><Logo size={34} /> <strong>Saakshya<span>.</span></strong></p>
        <h2 className="printout-title">Decision certificate</h2>
        <p className="printout-name">{c.business ?? c.case_id}</p>
        <p>Case {c.case_id}, run {c.run_no}. Decision {c.decision_id}.</p>
        <p className="printout-small">{c.note}</p>
      </header>
      <p className={`printout-answer printout-answer-${ok ? "pass" : "stop"}`}>{answer(c)}</p>

      <h2>The checks</h2>
      <table aria-label="The checks" className="cert-checks">
        <thead><tr><th scope="col">What</th><th scope="col">Result</th><th scope="col">What was compared</th></tr></thead>
        <tbody>
          {c.checks.map((k) => (
            <tr key={k.name}>
              <th scope="row">{CHECK[k.name]}</th>
              <td>{k.result === "MATCH"
                ? <strong className="cert-match"><Icon name="check" size={16} /> Matches</strong>
                : <strong className="cert-no-match"><Icon name="x" size={16} /> Does not match</strong>}</td>
              <td>{k.says}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {c.not_checked.length > 0 && (
        <section className="cert-box" aria-label="Not checked">
          <h3>Not checked</h3>
          <p className="printout-small">These are not part of the four checks above. A match above says nothing about them.</p>
          <ul>{c.not_checked.map((n, i) => <li key={`${n.why}-${n.what}-${i}`}><code className="gov-code">{n.what}</code>: {n.text}</li>)}</ul>
        </section>
      )}

      <h2>The decision</h2>
      <Rows label="The decision" rows={[
        ["Decision", DID[c.decision] ?? c.decision],
        ["By", c.decided_by ? `${c.decided_by} (${c.decided_by_role})` : `Not known (${c.decided_by_role})`],
        ["On", formatWhen(c.decided_at)],
        ["Loan", c.terms
          ? `${rupeesText(c.terms.amount_paise)} over ${c.terms.months} months at ${rateText(c.terms.rate_bp)}, EMI ${rupeesText(c.terms.emi_paise)}, grade ${c.terms.grade}`
          : c.decision === "APPROVE"
            ? "Not shown: the stored loan no longer gives the fingerprint that was approved."
            : "No loan was approved."],
        ["Loan code", <Code key="p" value={c.proposal_hash} />],
        ["Memo code", <Code key="m" value={c.memo_hash} />],
      ]} />

      <h2>The policy</h2>
      <Rows label="The policy" rows={[
        ["Policy", c.policy_name ? `${c.policy_name}, version ${c.policy_version}` : "Not available"],
        ["Policy code", <Code key="h" value={c.policy_hash} />],
      ]} />
      <p className="printout-small">{c.policy_note}</p>
      {c.rules.length > 0 && (
        <table aria-label="The rules" className="cert-rules">
          <thead><tr><th scope="col">Rule</th><th scope="col">Kind</th><th scope="col">Found</th><th scope="col">Needed</th><th scope="col">Result</th></tr></thead>
          <tbody>{c.rules.map((r) => {
            const shown = ruleValue({ rule_id: r.rule_id, observed_text: r.value_shown, threshold_text: r.threshold_shown });
            return <tr key={r.rule_id}><td>{ruleWords(r.rule_id)} <code className="gov-code">{r.rule_id}</code></td><td>{r.kind === "HARD" ? "Hard" : "Soft"}</td><td>{shown.value}</td><td>{shown.limit}</td><td>{OUTCOME[r.outcome] ?? r.outcome}</td></tr>;
          })}</tbody>
        </table>
      )}

      <div className="cert-two">
        <section className="cert-covers"><h3>What the checks cover</h3><ul>{c.covers.map((line) => <li key={line}>{line}</li>)}</ul></section>
        <section><h3>What they do not cover</h3><ul>{c.does_not_cover.map((line) => <li key={line}>{line}</li>)}</ul></section>
      </div>
    </article>
  );
}

const NO_DECISION = "This case has no decision yet. A certificate is made when an officer decides.";
/** The endpoint's 409 for a case nobody has decided: a plain note, not an error. Any other refusal stays an error. */
const noDecision = (error: ApiError) => error.code === "E-API-008" && error.details.reason === "NO_DECISION";

export function CertificateLink({ caseId }: { caseId: string }) {
  return <Link className="btn" to={`/cases/${encodeURIComponent(caseId)}/certificate`}>Decision certificate</Link>;
}

export function CertificatePage() {
  const { caseId = "" } = useParams();
  const { client } = useAuth();
  return <Certificate key={caseId} caseId={caseId} client={client} />;
}

export function Certificate({ caseId, client }: { caseId: string; client: Pick<ApiClient, "getCertificate"> }) {
  const [error, setError] = useState<ApiError | null>(null);
  const [cert, setCert] = useState<CertificateView | null>(null);
  useEffect(() => {
    let active = true;
    client.getCertificate(caseId).then((next) => active && setCert(next), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client, caseId]);
  const name = cert ? cert.business ?? cert.case_id : null;
  useEffect(() => {
    if (name === null) return;
    const title = document.title;
    document.title = `Decision certificate, ${name}`; // the name the browser gives the file
    return () => { document.title = title; };
  }, [name]);
  return (
    <section className="memo-page" aria-labelledby="cert-title">
      <div className="memo-bar">
        <BackLink to={`/cases/${encodeURIComponent(caseId)}`}>{name ?? "Back to case"}</BackLink>
        <h1 id="cert-title">Decision certificate</h1>
        <button type="button" className="btn-main" disabled={cert === null} onClick={() => window.print()}><Icon name="file-text" /> Print or save as PDF</button>
      </div>
      {cert === null && error === null && <Loader>Checking the stored decision…</Loader>}
      {error && (noDecision(error) ? <Message tone="note">{NO_DECISION}</Message> : <CaseError error={error} />)}
      {cert && <CertificatePaper cert={cert} />}
    </section>
  );
}
