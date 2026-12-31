// The register of approved loans (/sanctions, GET /sanctions). A practice ledger: every entry is a draft and no money
// moves. A read only: no button changes an entry.
import { Fragment, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { SanctionsView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { formatWhen } from "../lib/when";
import { Icon, Loader } from "../ui";
import { rateText } from "./case/SummaryTab";
import { rupees } from "./EvidencePanel";
import { CertificateLink } from "./memo/Certificate";

type Entry = SanctionsView["items"][number];

export function SanctionsPage() {
  const { client, session } = useAuth();
  const role = session?.user.role;
  return <Sanctions client={client} admin={role === "admin"} certificate={role === "officer" || role === "admin"} />;
}

/** `certificate`: the user may read the decision certificate (officer and admin). */
export function Sanctions({ client, admin = false, certificate = false }: { client: Pick<ApiClient, "listSanctions">; admin?: boolean; certificate?: boolean }) {
  const [view, setView] = useState<SanctionsView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const table = useRef<HTMLTableElement>(null);
  useEffect(() => {
    let active = true;
    client.listSanctions().then((v) => active && setView(v)).catch((e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client]);
  const changed = view?.items.filter((e) => !e.fits) ?? [];
  const showChanged = () => {
    const first = changed[0];
    if (!first) return;
    setOpen(first.entry_id);
    const button = [...(table.current?.querySelectorAll<HTMLElement>("[data-entry]") ?? [])].find((b) => b.dataset["entry"] === first.entry_id);
    button?.focus({ preventScroll: true });
    button?.closest("tr")?.scrollIntoView?.({ block: "center" });
  };
  return (
    <section className="sanctions" aria-labelledby="sanctions-title">
      <div className="page-head sanctions-head">
        <h1 id="sanctions-title">Sanctions</h1>
        <p>The register of approved loans. This is a practice ledger.</p>
      </div>
      {error && <ErrorNotice error={error} />}
      {!view && !error && <Loader>Reading the register…</Loader>}
      {view && view.items.length === 0 && (
        <div className="sanctions-none" role="status">
          <strong>No loan has been approved yet.</strong>
          <p>When an officer approves one, the entry appears here.</p>
        </div>
      )}
      {view && view.items.length > 0 && (
        <>
          {changed.length > 0 && (
            <div className="sanctions-alarm" role="alert">
              <span>Changed after approval</span>
              <div>
                <strong>{changed.length === 1 ? "1 entry was" : `${changed.length} entries were`} changed after a person approved {changed.length === 1 ? "it" : "them"}.</strong>
                <p>Do not use {changed.length === 1 ? "it" : "them"}. {admin ? "Open the case and find out what happened." : "Tell the admin."}</p>
              </div>
              <button type="button" className="btn-main" onClick={showChanged}>Show me</button>
            </div>
          )}
          <dl className="sanctions-stats">
            <div><dt>Loans approved</dt><dd>{view.items.length}</dd><dd>{view.items.length === 1 ? "It was approved by a person." : "Each one was approved by a person."}</dd></div>
            <div>
              <dt>Approved amount</dt>
              <dd>{rupees(view.total_paise)}</dd>
              <dd>{changed.length === 0 ? "The total of the entries below." : changed.length === 1 ? "The changed entry is not counted." : "The changed entries are not counted."}</dd>
            </div>
            {/* Always 0: nothing in this app moves money. */}
            <div><dt>Money moved</dt><dd>₹0</dd><dd>Every entry is a draft. No money moves from here.</dd></div>
          </dl>
          <div className="sanctions-table">
            <table ref={table}>
              <thead>
                <tr>
                  <th scope="col">Business</th>
                  <th scope="col" className="num">Amount</th>
                  <th scope="col">Time</th>
                  <th scope="col">Rate</th>
                  <th scope="col" className="num">EMI</th>
                  <th scope="col" className="mid">Grade</th>
                  <th scope="col">Approved by</th>
                  <th scope="col">When</th>
                  <th scope="col" className="mid">Details</th>
                </tr>
              </thead>
              <tbody>
                {view.items.map((e) => {
                  const on = open === e.entry_id;
                  const name = e.business ?? e.case_id;
                  return (
                    <Fragment key={e.entry_id}>
                      <tr className={`sanctions-row${on ? " sanctions-on" : ""}${e.fits ? "" : " sanctions-bad"}`} onClick={() => setOpen(on ? null : e.entry_id)}>
                        <td className="business"><strong>{name}</strong><small>{e.case_id}</small>{!e.fits && <em>Changed after approval</em>}</td>
                        <td className="num">{rupees(e.amount_paise)}</td>
                        <td>{e.months} months</td>
                        <td>{rateText(e.rate_bp)}</td>
                        <td className="num">{rupees(e.emi_paise)}</td>
                        <td className="mid"><span className="sanctions-grade">{e.grade}</span></td>
                        <td>{e.approved_by ?? "Not known"}</td>
                        <td>{formatWhen(e.approved_at)}</td>
                        <td className="mid"><button type="button" data-entry={e.entry_id} aria-expanded={on} aria-label={`Details of ${name}`}><Icon name={on ? "chevron-down" : "chevron-right"} /></button></td>
                      </tr>
                      {on && <tr className="sanctions-open"><td colSpan={9}><EntryDetail entry={e} certificate={certificate} /></td></tr>}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

/** What was approved beside what the register says now: only the numbers that differ. */
function differences(entry: Entry): [name: string, approved: string, now: string][] {
  const was = entry.approved;
  if (!was) return [];
  const all: [string, string, string][] = [
    ["Amount", rupees(was.amount_paise), rupees(entry.amount_paise)],
    ["Time", `${was.months} months`, `${entry.months} months`],
    ["Rate", rateText(was.rate_bp), rateText(entry.rate_bp)],
    ["EMI", rupees(was.emi_paise), rupees(entry.emi_paise)],
    ["Grade", was.grade, entry.grade],
  ];
  return all.filter(([, approved, now]) => approved !== now);
}

function EntryDetail({ entry, certificate }: { entry: Entry; certificate: boolean }) {
  const short = (hash: string) => `${hash.slice(0, 8)}…`;
  const tied = <>memo <span className="mono">{short(entry.memo_hash)}</span> and proposal <span className="mono">{short(entry.proposal_hash)}</span></>;
  const differ = differences(entry);
  return (
    <div className="sanctions-detail">
      <div className="sanctions-box">
        <h3>The entry</h3>
        <dl>
          <dt>Entry</dt>
          <dd className="mono">{entry.entry_id}</dd>
          <dt>Case</dt>
          <dd className="mono">{entry.case_id}, run {entry.run_no}</dd>
          <dt>Reason</dt>
          <dd>{entry.reason.trim() || "None was written. An approval with nothing to answer does not need one."}</dd>
        </dl>
      </div>
      {entry.fits ? (
        <div className="sanctions-box">
          <h3>Has anything changed?</h3>
          <p>Tied to {tied}: if somebody changes them later, these numbers no longer fit.</p>
          <p className="sanctions-ok">Checked just now: both still fit.</p>
        </div>
      ) : (
        <div className="sanctions-box sanctions-box-bad">
          <h3>Has anything changed?</h3>
          <p className="sanctions-no">Yes. This entry no longer matches what was approved.</p>
          {differ.map(([name, approved, now]) => (
            <dl key={name} className="sanctions-vs">
              <div><dt>{name}: {entry.approved_by ?? "the officer"} approved</dt><dd>{approved}</dd></div>
              <div><dt>{name}: the register now says</dt><dd>{now}</dd></div>
            </dl>
          ))}
          {!entry.approved && <p>What was approved cannot be shown, because the stored proposal was changed too.</p>}
          {entry.approved && differ.length === 0 && <p>The numbers in the register are still the approved ones. The memo or the proposal behind them was changed.</p>}
          <p className="sanctions-small">The approval is tied to {tied}: these numbers no longer fit.</p>
        </div>
      )}
      <div className="sanctions-acts">
        <Link className="btn" to={`/cases/${encodeURIComponent(entry.case_id)}`}>Open the case</Link>
        <Link className="btn btn-main" to={`/cases/${encodeURIComponent(entry.case_id)}/memo`}>Print the credit memo</Link>
        {certificate && <CertificateLink caseId={entry.case_id} />}
      </div>
    </div>
  );
}
