// The register of approved loans (/sanctions, GET /sanctions). A practice ledger: every entry is a draft and no money
// moves. A read only: no button changes an entry.
import { Fragment, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { SanctionsView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { formatWhen } from "../lib/when";
import { Chip, Message } from "../ui";
import { rateText } from "./case/SummaryTab";
import { rupees } from "./EvidencePanel";
import { type PrintClient, PrintMemo } from "./memo/PrintMemo";

type Entry = SanctionsView["items"][number];

export function SanctionsPage() {
  const { client } = useAuth();
  return <Sanctions client={client} />;
}

export function Sanctions({ client }: { client: Pick<ApiClient, "listSanctions"> & PrintClient }) {
  const [view, setView] = useState<SanctionsView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    client.listSanctions().then((v) => active && setView(v)).catch((e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client]);
  const changed = view?.items.filter((e) => !e.fits).length ?? 0;
  return (
    <section aria-labelledby="sanctions-title">
      <div className="page-head"><h1 id="sanctions-title">Sanctions</h1></div>
      {error && <ErrorNotice error={error} />}
      {!view && !error && <p aria-live="polite">Reading the register…</p>}
      {view && view.items.length === 0 && <Message tone="note">No loan has been approved yet. When an officer approves one, the entry appears here.</Message>}
      {view && view.items.length > 0 && (
        <>
          <p className="sanctions-sum">{view.items.length === 1 ? "1 loan" : `${view.items.length} loans`} approved, {rupees(view.total_paise)} in all</p>
          {changed > 0 && <p className="sanctions-changed">{changed === 1 ? "1 loan was" : `${changed} loans were`} changed after the approval and {changed === 1 ? "is" : "are"} not in this sum.</p>}
          <p className="muted">This is a practice ledger. Each entry is a draft. No money moves from here.</p>
          <div className="case-table sanctions">
            <table>
              <thead>
                <tr>
                  <th scope="col">Business</th>
                  <th scope="col" className="num">Amount</th>
                  <th scope="col">Time</th>
                  <th scope="col">Rate</th>
                  <th scope="col" className="num">EMI</th>
                  <th scope="col">Grade</th>
                  <th scope="col">Approved by</th>
                  <th scope="col">When</th>
                </tr>
              </thead>
              <tbody>
                {view.items.map((e) => (
                  <Fragment key={e.entry_id}>
                    <tr>
                      <td className="business"><button type="button" className="linklike" aria-expanded={open === e.entry_id} onClick={() => setOpen(open === e.entry_id ? null : e.entry_id)}>{e.business ?? e.case_id}</button>{!e.fits && <> <Chip tone="stop" icon="triangle-alert">Changed after approval</Chip></>}</td>
                      <td className="num">{rupees(e.amount_paise)}</td>
                      <td>{e.months} months</td>
                      <td>{rateText(e.rate_bp)}</td>
                      <td className="num">{rupees(e.emi_paise)}</td>
                      <td>{e.grade}</td>
                      <td>{e.approved_by ?? "Not known"}</td>
                      <td className="when">{formatWhen(e.approved_at)}</td>
                    </tr>
                    {open === e.entry_id && <tr className="sanctions-open"><td colSpan={8}><EntryDetail entry={e} client={client} /></td></tr>}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function EntryDetail({ entry, client }: { entry: Entry; client: PrintClient }) {
  const short = (hash: string) => `${hash.slice(0, 8)}…`;
  return (
    <div>
      <dl className="facts">
        <dt>Entry</dt>
        <dd className="mono">{entry.entry_id}</dd>
        <dt>Case</dt>
        <dd className="mono">{entry.case_id}, run {entry.run_no}</dd>
        <dt>Reason</dt>
        <dd>{entry.reason.trim() || "None was written. An approval with nothing to answer does not need one."}</dd>
      </dl>
      <p>Tied to memo {short(entry.memo_hash)} and proposal {short(entry.proposal_hash)}: if somebody changes them later, these numbers no longer fit.</p>
      {entry.fits ? <p className="muted">Checked just now: both still fit.</p> : <Message tone="error">They no longer fit. The memo or the proposal was changed after the approval. Tell the admin.</Message>}
      <p className="sanctions-buttons"><Link className="btn" to={`/cases/${encodeURIComponent(entry.case_id)}`}>Open the case</Link></p>
      <PrintMemo caseId={entry.case_id} client={client} label="Print the credit memo" />
    </div>
  );
}
