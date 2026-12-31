// The right side of a decided case: what was decided, by whom and when, the loan of an approval, and what can be done
// next. The reason is in the banner. The number of the ledger entry comes from the sanctions list.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { ApiClient } from "../../api/client";
import type { CaseDetail, CaseStatus, ReviewPacket } from "../../api/types";
import { whoText } from "../../lib/decision";
import { formatWhen } from "../../lib/when";
import { Icon, type IconName } from "../../ui";
import { ReportLink } from "../memo/CaseReport";
import { CertificateLink } from "../memo/Certificate";
import { MemoLink } from "../memo/PrintMemo";
import { rupeesText } from "./MoneyCircle";
import { rateText } from "./SummaryTab";

const STAMP: Partial<Record<CaseStatus, [words: string, tone: string, icon: IconName]>> = {
  APPROVED: ["Approved", "pass", "check"],
  REJECTED: ["Rejected", "stop", "x"],
  SENT_BACK: ["Sent back", "warn", "undo-2"],
};

export function isDecided(detail: CaseDetail): boolean {
  return detail.status in STAMP && Boolean(detail.last_decision);
}

export function DecidedCard({ detail, packet, client, tell, report = false }: { detail: CaseDetail; packet: ReviewPacket; client: Partial<Pick<ApiClient, "listSanctions">>; tell: { label: string; open: () => void } | null; report?: boolean }) {
  const [entry, setEntry] = useState<string | null>(null);
  const approved = detail.status === "APPROVED";
  useEffect(() => {
    if (!approved || !client.listSanctions) return;
    let active = true;
    // Extra help: without the list the card only has no entry number.
    client.listSanctions().then((all) => active && setEntry(all.items.find((s) => s.case_id === detail.case_id)?.entry_id ?? null), () => undefined);
    return () => { active = false; };
  }, [approved, client, detail.case_id]);
  const decided = detail.last_decision;
  const [words, tone, icon] = STAMP[detail.status] ?? ["Decided", "pass", "check"];
  if (!decided) return null;
  const loan = packet.proposal;
  return (
    <section className="decision-panel decided" aria-labelledby="decided-title">
      <h2 id="decided-title">Decision recorded</h2>
      <p className={`stamp stamp-${tone}`}><Icon name={icon} size={28} /> {words}</p>
      <dl>
        {detail.created_by_name && (<><dt>Opened by</dt><dd>{detail.created_by_name}</dd></>)}
        <dt>{approved ? "Approved by" : "By"}</dt><dd>{whoText(decided)}</dd>
        <dt>When</dt><dd>{formatWhen(decided.decided_at)}</dd>
        <dt>Case</dt><dd>{detail.case_id}, run {decided.run_no}</dd>
        {approved && (
          <>
            <dt>Loan</dt><dd>{rupeesText(loan.amount_paise)} · {loan.tenure_months} months</dd>
            <dt>Rate</dt><dd>{rateText(loan.rate_bp)}</dd>
            {entry !== null && (<><dt>Ledger entry</dt><dd><code>{entry}</code></dd></>)}
          </>
        )}
      </dl>
      {decided.reason_text.trim() === "" && <p className="muted">No reason was written. An approval with nothing to answer does not need one.</p>}
      <p className="muted">{approved ? "This is a draft sanction. No money has moved. " : ""}A decision is final. It is also in the audit trail.</p>
      <div className="decided-next">
        {tell && <button type="button" className="btn-main" onClick={tell.open}>{tell.label}</button>}
        <MemoLink caseId={detail.case_id}>Print the credit memo</MemoLink>
        {report && <ReportLink caseId={detail.case_id} />}
        {report && <CertificateLink caseId={detail.case_id} />}
        {approved && <Link className="btn" to="/sanctions">See it in Sanctions</Link>}
      </div>
    </section>
  );
}
