// The stress test (night build S6): the loan of the what-if sliders today and with a higher rate and higher costs,
// side by side, with the rule that would fail and the assumptions written out. A sum on the side: it reads only.
import { useEffect, useState } from "react";

import type { ApiClient } from "../../api/client";
import type { StressView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { ruleValue, ruleWords } from "../../lib/words";
import { SourceChip } from "../../ui";
import { evidenceWord } from "../EvidencePanel";
import { rupeesText } from "./MoneyCircle";
import { rateText } from "./SummaryTab";

type Side = StressView["today"];

const ROWS: { label: string; show: (s: Side, cap: number) => string }[] = [
  { label: "Rate on the new loan", show: (s) => rateText(s.rate_bps) },
  { label: "Free cash in a year", show: (s) => rupeesText(s.free_paise) },
  { label: "EMI each month", show: (s) => rupeesText(s.emi_paise) },
  { label: "Cash covers the debt", show: (s) => `${s.cover_text} times` },
  { label: "Largest loan that fits", show: (s, cap) => rupeesText(Math.min(s.largest_paise, cap)) },
];

export function StressTest({ caseId, amountPaise, months, capPaise, client, onEvidence }: { caseId: string; amountPaise: number; months: number; capPaise: number; client: Pick<ApiClient, "getStress">; onEvidence: (ids: string[]) => void }) {
  const [bps, setBps] = useState(0);
  const [pct, setPct] = useState(0);
  const [view, setView] = useState<StressView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      client.getStress(caseId, amountPaise, months, bps, pct).then(
        (v) => { if (active) { setView(v); setError(null); } },
        (e: unknown) => active && setError(toApiError(e)),
      );
    }, 150); // while a slider moves, only its last place is asked for
    return () => { active = false; window.clearTimeout(timer); };
  }, [client, caseId, amountPaise, months, bps, pct]);
  if (error?.code === "E-API-008") return null; // the what-if box already says the yearly cash is not known
  return (
    <div className="tc-stress">
      <h3>What if the rate or the costs go up?</h3>
      <div className="tools-sliders">
        <label>Rate up by: <output>{rateText(bps)}</output><input type="range" aria-label="Rate up by, in basis points" min={0} max={600} step={50} value={bps} onChange={(e) => setBps(Number(e.target.value))} /></label>
        <label>Costs up by: <output>{pct}%</output><input type="range" aria-label="Costs up by, in percent" min={0} max={30} step={5} value={pct} onChange={(e) => setPct(Number(e.target.value))} /></label>
      </div>
      {error && <ErrorNotice error={error} />}
      {view && (
        <div aria-live="polite">
          <table className="tc-table tc-stress-table">
            <caption className="tc-name">{rupeesText(view.amount_paise)} over {view.months} months</caption>
            <thead>
              <tr><th scope="col">Figure</th><th scope="col">Today</th><th scope="col">Under stress</th></tr>
            </thead>
            <tbody>
              {ROWS.map((row) => (
                <tr key={row.label}>
                  <th scope="row">{row.label}</th>
                  <td className={row.label === "Cash covers the debt" ? (view.today.fits_cover ? "tools-ok" : "tools-no") : undefined}>{row.show(view.today, capPaise)}</td>
                  <td className={row.label === "Cash covers the debt" ? (view.stressed.fits_cover ? "tools-ok" : "tools-no") : undefined}>{row.show(view.stressed, capPaise)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {view.failing.length === 0 ? (
            <p className="tools-ok"><strong>No rule that this sum checks would fail.</strong> The cover needed is {view.cover_needed}.</p>
          ) : (
            <ul className="tc-stress-rules">
              {view.failing.map((r) => (
                <li key={r.rule_id} className="tools-no">
                  <strong>{ruleWords(r.rule_id)} would fail</strong>: {r.reason} It needs {ruleValue({ rule_id: r.rule_id, observed_text: "", threshold_text: r.needed }).limit}.{r.fails_today && " It fails today too, without any stress."}
                </li>
              ))}
            </ul>
          )}
          {view.blocked && <p className="tools-no">The case stays blocked whatever the stress is.</p>}
          {view.costs_paise !== null && view.costs_paise !== undefined && view.cost_rise_pct > 0 && (
            <p>Costs up by {view.cost_rise_pct}%: {rupeesText(view.extra_cost_paise)} more a year, on costs of {rupeesText(view.costs_paise)} a year.</p>
          )}
          <ul className="muted tc-stress-assumptions">
            {view.assumptions.map((a) => <li key={a}>{a}</li>)}
          </ul>
          <p className="muted">{view.note} {view.ev_ids.length > 0 && <SourceChip evIds={view.ev_ids} noun={evidenceWord(view.ev_ids)} onOpen={onEvidence} />}</p>
        </div>
      )}
    </div>
  );
}
