// Officer tools: the what-if sliders, what to ask the owner, companies shared with other cases, and a way
// to put two cases side by side. Reads only. Nothing here changes the case. A message to the customer is in MessageBox.tsx.
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import type { ApiClient } from "../../api/client";
import type { BriefView, CaseSummary, PlanView, ReviewPacket } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { SourceChip } from "../../ui";
import { evidenceWord } from "../EvidencePanel";
import { rupeesText } from "./MoneyCircle";
import { StressTest } from "./StressTest";
import { rateText } from "./SummaryTab";
import { WayBox } from "./WayBox";

export type ToolsClient = Pick<ApiClient, "getBrief" | "getPlan" | "getWay" | "listCases">;
const LAKH = 1_00_000_00;

export function WhatIf({ caseId, packet, client, onEvidence }: { caseId: string; packet: ReviewPacket; client: Pick<ApiClient, "getPlan"> & Partial<Pick<ApiClient, "getStress">>; onEvidence: (ids: string[]) => void }) {
  const start = packet.proposal.amount_paise > 0 ? packet.proposal.amount_paise : 20 * LAKH;
  const [amount, setAmount] = useState(Math.max(1, Math.round((start / LAKH) * 2) / 2));
  const [months, setMonths] = useState(packet.proposal.tenure_months || 36);
  const [fall, setFall] = useState(0);
  const [plan, setPlan] = useState<PlanView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      client.getPlan(caseId, Math.round(amount * LAKH), months, fall).then(
        (p) => { if (active) { setPlan(p); setError(null); } },
        (e: unknown) => active && setError(toApiError(e)),
      );
    }, 150); // while the slider moves, only its last place is asked for
    return () => { active = false; window.clearTimeout(timer); };
  }, [client, caseId, amount, months, fall]);
  const cap = (plan?.cap_paise ?? 50 * LAKH) / LAKH;
  const fits = plan !== null && plan.fits_cover && plan.fits_cap;
  return (
    <section className="box tools-plan" aria-labelledby="plan-title">
      <h2 id="plan-title" className="box-title">What if the loan was different?</h2>
      {error?.code === "E-API-008" ? <p className="muted">The yearly cash of this business is not known, so there is nothing to work with.</p> : (
        <>
          <div className="tools-sliders">
            <label>Amount: <output>₹{amount} lakh</output><input type="range" aria-label="Amount in lakh" min={1} max={Math.round(cap * 1.2)} step={0.5} value={amount} onChange={(e) => setAmount(Number(e.target.value))} /></label>
            <label>Time: <output>{months} months</output><input type="range" aria-label="Time in months" min={12} max={60} step={12} value={months} onChange={(e) => setMonths(Number(e.target.value))} /></label>
            {plan?.sales && <label>Sales fall by: <output>{fall}%</output><input type="range" aria-label="Sales fall by, in percent" min={0} max={50} step={5} value={fall} onChange={(e) => setFall(Number(e.target.value))} /></label>}
          </div>
          {error && <ErrorNotice error={error} />}
          {plan && (
            <div aria-live="polite">
              <dl className="tools-figures">
                <div><dt>EMI each month</dt><dd>{rupeesText(plan.emi_paise)}</dd></div>
                <div><dt>Cash covers the debt</dt><dd className={plan.fits_cover ? "tools-ok" : "tools-no"}>{plan.cover_text} times</dd></div>
                <div><dt>Largest loan that fits</dt><dd>{rupeesText(Math.min(plan.largest_paise, plan.cap_paise))}</dd></div>
              </dl>
              <meter className={plan.fits_cover ? "tools-meter-ok" : "tools-meter-no"} min={0} max={Number(plan.cover_needed) * 2} value={Math.min(Number(plan.cover_text), Number(plan.cover_needed) * 2)} aria-label="Cover against the limit" />
              <p className="muted tools-limit">The limit is {plan.cover_needed}, the middle of the bar. Rate {rateText(plan.rate_bps)} for this grade.</p>
              <p className={fits ? "tools-ok" : "tools-no"}>
                <strong>{fits ? "This would fit the two limits." : !plan.fits_cap ? `Above the policy limit of ${rupeesText(plan.cap_paise)}.` : "The cash is not enough for this loan."}</strong>
                {plan.blocked && " The case stays blocked whatever the amount is."}
              </p>
              {plan.sales ? <SalesFall sales={plan.sales} /> : <p className="muted">The sales of an average month are not known, so falling sales can&apos;t be tested.</p>}
              {client.getStress && <StressTest caseId={caseId} amountPaise={Math.round(amount * LAKH)} months={months} capPaise={plan.cap_paise} client={client as Pick<ApiClient, "getStress">} onEvidence={onEvidence} />}
              <p className="muted">This is a sum on the side. The proposal of the case does not change. {plan.ev_ids.length > 0 && <SourceChip evIds={plan.ev_ids} noun={evidenceWord(plan.ev_ids)} onOpen={onEvidence} />}</p>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function holdsUntil(until: number | null | undefined): string {
  if (until === null || until === undefined) return "It does not hold today, so there is nothing to test.";
  if (until >= 50) return "If the costs fall with the sales, the loan holds even if half of the sales are gone.";
  if (until === 0) return "This loan breaks as soon as sales fall by 1%.";
  return `If the costs fall with the sales, the loan holds until sales fall by about ${until}%.`;
}

/** The strict view: every lost rupee is missing. Always shown below the main one. */
function strictUntil(until: number | null | undefined): string {
  if (until === null || until === undefined) return "How it is if no cost falls can't be said: the bank shows less sales in a year than the free cash on paper.";
  if (until >= 50) return "If no cost falls at all, it holds even then.";
  return `If no cost falls at all, ${until === 0 ? "it breaks as soon as sales fall by 1%" : `only until about ${until}%`}. The truth lies between the two.`;
}

function SalesFall({ sales }: { sales: NonNullable<PlanView["sales"]> }) {
  const until = sales.holds_until_pct ?? 0;
  return (
    <div className="tools-fall">
      <h3>What if sales fall?</h3>
      <p className="tools-fall-point">{holdsUntil(sales.holds_until_pct)}</p>
      {Boolean(sales.holds_until_pct) && <p>{strictUntil(sales.strict_until_pct)}</p>}
      <div className="tools-fall-bar" role="img" aria-label={`Now at ${sales.pct}% less sales. The loan holds up to ${until}%.`}>
        <span className="tools-fall-ok" style={{ width: `${until * 2}%` }} />
        <span className="tools-fall-now" style={{ left: `${sales.pct * 2}%` }} />
      </div>
      <p className="tools-fall-scale" aria-hidden="true"><span>0%</span><span>25%</span><span>50% less sales</span></p>
      <p>
        With {sales.pct}% less sales the cash covers the debt {sales.cover_text} times.{" "}
        <strong className={sales.holds ? "tools-ok" : "tools-no"}>{sales.holds ? "The loan still holds" : "The loan no longer holds"}</strong>
        {sales.pct > 0 && `: ${rupeesText(sales.lost_paise)} of free cash a year would be missing.`}
      </p>
      <p className="muted">This is a calculation, not a forecast. The sales are {rupeesText(sales.month_paise)} in an average month, without suspicious money{sales.months < 12 ? `. The papers show only ${sales.months} full months, so read this as a rough guide` : ""}.</p>
    </div>
  );
}

type Reuse = BriefView["reuse"][number];
/** Words before and after the name of the other case. */
function reuseWords({ how, doc_type, detail }: Reuse): [before: string, after: string] {
  const paper = PAPER_IN_A_SENTENCE[doc_type] ?? "paper";
  if (how === "SAME_FILE") return [`The ${paper} is the very same file as in `, "."];
  if (how === "SAME_PAN") return [`The PAN ${detail} on the ${paper} also belongs to the applicant of `, ". Two businesses, one PAN."];
  if (how === "SAME_ACCOUNT") return ["The same account may be used here and in ", `: same bank, same branch, last four digits ${detail}. The full number is not stored, so check it.`];
  if (how === "NEARLY_SAME") return ["The bank statement nearly matches the one in ", `: same bank and last four digits, and ${detail} rows have the same date, direction and amount. Ask which one is the real one.`];
  if (doc_type === "BANK_STATEMENT") return ["The bank statement matches the one in ", ": same bank, last four digits, period, and first and last rows, saved as another file."];
  if (doc_type === "UDYAM") return ["The Udyam certificate has the same number as the one in ", "."];
  if (doc_type === "FINANCIAL_STATEMENTS") return ["The financial statements show the same company, year and figures as those in ", "."];
  return [`The ${paper} is for the same company and the same months as the one in `, "."];
}
const PAPER_IN_A_SENTENCE: Partial<Record<Reuse["doc_type"], string>> = {
  BANK_STATEMENT: "bank statement", GST_RETURN_3B: "GST return", GST_RETURN_1: "GST return", ITR: "income tax return", FINANCIAL_STATEMENTS: "paper with the financial statements",
  KYC: "KYC record", UDYAM: "Udyam certificate", BUREAU_REPORT: "credit report", LOAN_APPLICATION: "loan application",
};

const listed = (words: string[]) => `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`;

export function ReuseNote({ reuse }: { reuse: Reuse[] }) {
  const navigate = useNavigate();
  const name = (r: Reuse) => <button type="button" className="linklike" onClick={() => navigate(`/cases/${encodeURIComponent(r.other_case_id)}`)}>{r.other_name}</button>;
  const warn = reuse.filter((r) => !r.same_business);
  /** The papers that are the same file in this one other case. Two or more are said in one line. */
  const files = (r: Reuse) => (r.how === "SAME_FILE" ? warn.filter((x) => x.how === "SAME_FILE" && x.other_case_id === r.other_case_id) : [r]);
  const lines = warn.filter((r) => files(r)[0] === r);
  const again = reuse.filter((r) => r.same_business);
  return (
    <>
      {warn.length > 0 && (
        <section className="box" role="alert" aria-labelledby="reuse-title">
          <h2 id="reuse-title" className="box-title">Seen in another case</h2>
          <ul className="tools-links">{lines.map((r) => <li key={`${r.other_case_id}-${r.doc_type}-${r.how}`}>{files(r).length > 1 ? <>{files(r).length} papers are the very same files as in {name(r)}: {listed(files(r).map((x) => `the ${PAPER_IN_A_SENTENCE[x.doc_type] ?? "paper"}`))}.</> : <>{reuseWords(r)[0]}{name(r)}{reuseWords(r)[1]}</>}</li>)}</ul>
          <p className="muted">Ask the owner why. This is a warning: it changes no grade and blocks nothing.</p>
        </section>
      )}
      {again.map((r) => <p key={r.other_case_id} className="muted">This business has another case here: {name(r)}. Same name, same PAN.</p>)}
    </>
  );
}

export function LinkNote({ links }: { links: BriefView["links"] }) {
  const navigate = useNavigate();
  const once = links.filter((l, i) => links.findIndex((x) => x.party === l.party && x.other_name === l.other_name) === i); // the same business tried twice is said once
  return (
    <ul className="tools-links">
      {once.map((l) => (
        <li key={`${l.other_case_id}-${l.party}`}>
          <strong>{l.party}</strong> is in the money circle of <button type="button" className="linklike" onClick={() => navigate(`/cases/${encodeURIComponent(l.other_case_id)}`)}>{l.other_name}</button>
          {l.also_circle_here ? ", and in the circle of this case too." : `. This business has ${l.payments} ${l.payments === 1 ? "payment" : "payments"} with it, ${rupeesText(l.paise)} in all.`}
        </li>
      ))}
    </ul>
  );
}

export function ToolsTab({ caseId, packet, client, onEvidence, brief, showWay = false }: { caseId: string; packet: ReviewPacket | null; client: ToolsClient; onEvidence: (ids: string[]) => void; brief: BriefView | null; showWay?: boolean }) {
  const [others, setOthers] = useState<CaseSummary[]>([]);
  const navigate = useNavigate();
  useEffect(() => {
    let active = true;
    client.listCases().then((r) => active && setOthers(r.items.filter((c) => c.case_id !== caseId)), () => undefined);
    return () => { active = false; };
  }, [client, caseId]);
  return (
    <div className="tools">
      {showWay && <WayBox caseId={caseId} client={client} onEvidence={onEvidence} />}
      {packet && <WhatIf caseId={caseId} packet={packet} client={client} onEvidence={onEvidence} />}
      {brief === null ? <p className="muted">The questions could not be read. Reload the page.</p> : (
        <>
          <ReuseNote reuse={brief.reuse} />
          {brief.links.length > 0 && <section className="box"><h2 className="box-title">Also seen in another case</h2><LinkNote links={brief.links} /><p className="muted">A shared company is a reason to look. It proves nothing, and it changes no grade.</p></section>}
          {brief.asks.length > 0 && (
            <section className="box" aria-labelledby="asks-title">
              <h2 id="asks-title" className="box-title">What to ask the owner</h2>
              <ol className="tools-asks">
                {brief.asks.map((a) => <li key={a.question}><strong>{a.question}</strong><span className="muted">{a.why} {a.ev_ids.length > 0 && <SourceChip evIds={a.ev_ids} noun={evidenceWord(a.ev_ids)} onOpen={onEvidence} />}</span></li>)}
              </ol>
            </section>
          )}
        </>
      )}
      {packet && others.length > 0 && (
        <section className="box">
          <h2 className="box-title">Put another case beside it</h2>
          <label>Compare with
            <select defaultValue="" onChange={(e) => e.target.value && navigate(`/compare/${encodeURIComponent(caseId)}/${encodeURIComponent(e.target.value)}`)}>
              <option value="" disabled>Choose a case</option>
              {others.map((c) => <option key={c.case_id} value={c.case_id}>{c.applicant_label ?? c.case_id}</option>)}
            </select>
          </label>
        </section>
      )}
    </div>
  );
}
