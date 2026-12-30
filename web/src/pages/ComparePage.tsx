// Two cases side by side (/compare/:left/:right). Every cell is what the server stores for that case; a row that differs
// is marked, so the eye goes there first. It gives no advice.
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { CaseSummary, ReviewPacket } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BackLink } from "../components/BackLink";
import { ErrorNotice, STATUS_LABELS } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { gradeShown, gradeText } from "../lib/gradeHold";
import { findingSentence, ruleWords } from "../lib/words";
import { rupeesText } from "./case/MoneyCircle";
import { rateText } from "./case/SummaryTab";
import { loadCase } from "./CaseDetailPage";
import { loadAllCases } from "./CaseListPage";
import { Loader } from "../ui";

type Loaded = Awaited<ReturnType<typeof loadCase>>;
const NONE = "Not known";

function metric(p: ReviewPacket | null, code: string, show: (v: string) => string): string {
  const m = p?.metrics.find((x) => x.code === code && x.value_text !== null && x.value_text !== undefined);
  return m?.value_text ? show(m.value_text) : NONE;
}
const cut = (v: string) => /^\d+(\.\d{0,2})?/.exec(v)?.[0] ?? v; // never rounded up, as on the case page
const loan = (p: ReviewPacket | null) => (p && p.proposal.amount_paise > 0 ? p.proposal : null);

type Group = [name: string, rows: [name: string, value: string][]];

export function rowsOf(l: Loaded): Group[] {
  const p = l.packet;
  const failed = (p?.policy_results ?? []).filter((r) => r.outcome !== "PASS");
  const serious = (p?.findings ?? []).filter((f) => f.agent !== "policy" && (f.severity === "HIGH" || f.severity === "CRITICAL"));
  const hard = l.detail.status === "AWAITING_APPROVAL" && p?.policy_results.some((r) => r.rule_kind === "HARD" && r.outcome !== "PASS");
  const objection = l.detail.status === "AWAITING_APPROVAL" && (p?.blocking.open_hard ?? 0) > 0;
  return [
    ["The result", [
      ["Where it stands", hard ? "Blocked by a hard rule" : objection ? "Blocked by an objection" : STATUS_LABELS[l.detail.status]],
      ["Risk grade", p ? gradeText(gradeShown(p, l.detail.status)) : NONE],
      ["Open objections", p ? String(p.blocking.open_objections) : NONE],
    ]],
    ["The loan", [
      ["Asked for", l.detail.requested_amount_paise ? rupeesText(l.detail.requested_amount_paise) : NONE],
      ["Loan the agents worked out", loan(p) ? rupeesText(loan(p)!.amount_paise) : "None"],
      ["EMI", loan(p) ? rupeesText(loan(p)!.emi_paise) : NONE],
      ["Rate and time", loan(p) ? `${rateText(loan(p)!.rate_bp)}, ${loan(p)!.tenure_months} months` : NONE],
    ]],
    ["The money", [
      ["Cash covers the debt", metric(p, "DSCR_PROFORMA", (v) => `${cut(v)} times`)],
      ["Money in each month", metric(p, "AVG_MONTHLY_TURNOVER", (v) => rupeesText(v))],
      ["Cheque bounces", metric(p, "BOUNCE_COUNT", (v) => v)],
    ]],
    ["The problems", [
      ["Rules that did not pass", p ? failed.map((r) => ruleWords(r.rule_id)).join(", ") || "None" : NONE],
      ["Serious findings", p ? serious.map((f) => findingSentence(f.text)).join(" ") || "None" : NONE],
    ]],
  ];
}

export function ComparePage() {
  const { left = "", right = "" } = useParams();
  const { client } = useAuth();
  return <Compare left={left} right={right} client={client} />;
}

const nameOf = (c: { case_id: string; applicant_label?: string | null }) => c.applicant_label ?? c.case_id;
const option = (c: { case_id: string; applicant_label?: string | null }) => (c.applicant_label ? `${c.applicant_label} · ${c.case_id}` : c.case_id);

function CaseHead({ l }: { l: Loaded }) {
  const stands = rowsOf(l)[0]?.[1][0]?.[1] ?? "";
  return (
    <div className="compare-case">
      <Link to={`/cases/${encodeURIComponent(l.detail.case_id)}`}>{nameOf(l.detail)}</Link>
      <span className={stands.startsWith("Blocked") ? "compare-stands compare-stop" : "compare-stands"}>{stands}</span>
    </div>
  );
}

export function Compare({ left, right, client }: { left: string; right: string; client: Pick<ApiClient, "getCase" | "getReview" | "listCases"> }) {
  const navigate = useNavigate();
  const [both, setBoth] = useState<[Loaded, Loaded] | null>(null);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [only, setOnly] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  // The two cases that are open stay on the screen until the next ones are here, so nothing jumps.
  useEffect(() => {
    let active = true;
    setError(null);
    Promise.all([loadCase(client, left), loadCase(client, right)]).then((b) => active && setBoth(b), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client, left, right]);
  useEffect(() => {
    let active = true;
    loadAllCases(client).then((all) => active && setCases(all.items), () => undefined); // without the list the two cases still show
    return () => { active = false; };
  }, [client]);
  if (error) return <section><BackLink /><ErrorNotice error={error} /></section>;
  if (!both) return <Loader kind="page">Loading both cases…</Loader>;
  const [a, b] = both;
  const second = rowsOf(b);
  const groups = rowsOf(a).map(([group, rows], g) => ({ group, rows: rows.map(([name, value], i) => { const other = second[g]?.[1][i]?.[1] ?? NONE; return { name, value, other, differs: value !== other }; }) }));
  const count = groups.flatMap((g) => g.rows).filter((r) => r.differs).length;
  const others = cases.filter((c) => c.case_id !== left);
  return (
    <section className="compare" aria-labelledby="compare-title">
      <BackLink to={`/cases/${encodeURIComponent(left)}`}>{nameOf(a.detail)}</BackLink>
      <div className="page-head compare-head">
        <h1 id="compare-title">Side by side</h1>
        <p>Two cases, the same questions. It does not choose the better one for you.</p>
        <div className="audit-pick" role="group" aria-label="Rows">
          <button type="button" aria-pressed={!only} onClick={() => setOnly(false)}>All rows</button>
          <button type="button" aria-pressed={only} onClick={() => setOnly(true)}>Only differences</button>
        </div>
      </div>
      <table>
        <thead>
          <tr>
            <th scope="col" className="compare-count"><strong>{count}</strong><small>{count === 1 ? "row differs" : "rows differ"}</small></th>
            <th scope="col"><small>This case</small><span className="compare-fixed">{option(a.detail)}</span><CaseHead l={a} /></th>
            <th scope="col">
              <small>Compare with</small>
              <select aria-label="Compare with" value={right} onChange={(e) => navigate(`/compare/${encodeURIComponent(left)}/${encodeURIComponent(e.target.value)}`, { replace: true })}>
                {!others.some((c) => c.case_id === right) && <option value={right}>{option(b.detail)}</option>}
                {others.map((c) => <option key={c.case_id} value={c.case_id}>{option(c)}</option>)}
              </select>
              <CaseHead l={b} />
            </th>
          </tr>
        </thead>
        {groups.map(({ group, rows }) => {
          const shown = only ? rows.filter((r) => r.differs) : rows;
          return shown.length > 0 && (
            <tbody key={group}>
              <tr className="compare-group"><th scope="rowgroup" colSpan={3}>{group}</th></tr>
              {shown.map((r) => (
                <tr key={r.name} className={r.differs ? "compare-differs" : undefined}>
                  <th scope="row"><span>{r.name}</span><small>{r.differs ? "Differs" : "Same"}</small></th><td>{r.value}</td><td>{r.other}</td>
                </tr>
              ))}
            </tbody>
          );
        })}
      </table>
      {only && count === 0 && <p>No row differs.</p>}
    </section>
  );
}
