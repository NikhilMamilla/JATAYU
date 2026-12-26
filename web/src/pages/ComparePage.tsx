// Two cases side by side (/compare/:left/:right). Every cell is what the server stores for that case; a row that differs
// is marked, so the eye goes there first. It gives no advice.
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { ReviewPacket } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BackLink } from "../components/BackLink";
import { ErrorNotice, STATUS_LABELS } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { findingSentence, ruleWords } from "../lib/words";
import { rupeesText } from "./case/MoneyCircle";
import { rateText } from "./case/SummaryTab";
import { loadCase } from "./CaseDetailPage";
import { Loader } from "../ui";

type Loaded = Awaited<ReturnType<typeof loadCase>>;
const NONE = "Not known";

function metric(p: ReviewPacket | null, code: string, show: (v: string) => string): string {
  const m = p?.metrics.find((x) => x.code === code && x.value_text !== null && x.value_text !== undefined);
  return m?.value_text ? show(m.value_text) : NONE;
}
const cut = (v: string) => /^\d+(\.\d{0,2})?/.exec(v)?.[0] ?? v; // never rounded up, as on the case page
const loan = (p: ReviewPacket | null) => (p && p.proposal.amount_paise > 0 ? p.proposal : null);

export function rowsOf(l: Loaded): [string, string][] {
  const p = l.packet;
  const failed = (p?.policy_results ?? []).filter((r) => r.outcome !== "PASS");
  const serious = (p?.findings ?? []).filter((f) => f.agent !== "policy" && (f.severity === "HIGH" || f.severity === "CRITICAL"));
  return [
    ["Where it stands", p && l.detail.status === "AWAITING_APPROVAL" && p.policy_results.some((r) => r.rule_kind === "HARD" && r.outcome !== "PASS") ? "Blocked by a hard rule" : p && l.detail.status === "AWAITING_APPROVAL" && p.blocking.open_hard > 0 ? "Blocked by an objection" : STATUS_LABELS[l.detail.status]],
    ["Asked for", l.detail.requested_amount_paise ? rupeesText(l.detail.requested_amount_paise) : NONE],
    ["Loan the agents worked out", loan(p) ? rupeesText(loan(p)!.amount_paise) : "None"],
    ["EMI", loan(p) ? rupeesText(loan(p)!.emi_paise) : NONE],
    ["Rate and time", loan(p) ? `${rateText(loan(p)!.rate_bp)}, ${loan(p)!.tenure_months} months` : NONE],
    ["Risk grade", p ? String(p.proposal.risk_grade) : NONE],
    ["Cash covers the debt", metric(p, "DSCR_PROFORMA", (v) => `${cut(v)} times`)],
    ["Money in each month", metric(p, "AVG_MONTHLY_TURNOVER", (v) => rupeesText(v))],
    ["Cheque bounces", metric(p, "BOUNCE_COUNT", (v) => v)],
    ["Rules that did not pass", p ? failed.map((r) => ruleWords(r.rule_id)).join(", ") || "None" : NONE],
    ["Serious findings", p ? serious.map((f) => findingSentence(f.text)).join(" ") || "None" : NONE],
    ["Open objections", p ? String(p.blocking.open_objections) : NONE],
  ];
}

export function ComparePage() {
  const { left = "", right = "" } = useParams();
  const { client } = useAuth();
  return <Compare left={left} right={right} client={client} />;
}

export function Compare({ left, right, client }: { left: string; right: string; client: Pick<ApiClient, "getCase" | "getReview"> }) {
  const [both, setBoth] = useState<[Loaded, Loaded] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let active = true;
    setBoth(null);
    Promise.all([loadCase(client, left), loadCase(client, right)]).then((b) => active && setBoth(b), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client, left, right]);
  if (error) return <section><BackLink /><ErrorNotice error={error} /></section>;
  if (!both) return <Loader kind="page">Loading both cases…</Loader>;
  const [a, b] = both.map(rowsOf) as [[string, string][], [string, string][]];
  return (
    <section className="compare" aria-labelledby="compare-title">
      <BackLink to={`/cases/${encodeURIComponent(left)}`}>{both[0].detail.applicant_label ?? left}</BackLink>
      <h1 id="compare-title">Side by side</h1>
      <table>
        <thead><tr><th scope="col"><span className="sr-only">What</span></th>{both.map((l) => <th key={l.detail.case_id} scope="col"><Link to={`/cases/${encodeURIComponent(l.detail.case_id)}`}>{l.detail.applicant_label ?? l.detail.case_id}</Link></th>)}</tr></thead>
        <tbody>{a.map(([name, value], i) => <tr key={name} className={value === b[i]?.[1] ? undefined : "compare-differs"}><th scope="row">{name}</th><td>{value}</td><td>{b[i]?.[1]}</td></tr>)}</tbody>
      </table>
      <p className="muted">Marked rows differ. The better row is not chosen for you.</p>
    </section>
  );
}
