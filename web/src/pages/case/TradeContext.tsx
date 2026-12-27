// Context for a money circle (night build S3), under the circle on the summary. Honest firms that trade both ways all
// year can look like a circle; for each other party of the circle this shows what the applicant's own bank statement
// says about them: payments each way, the months, the amounts, each with its rows. It changes no finding, objection or
// grade, and says so. Asked only when a finding carries a money circle. Party labels come from documents and stay plain
// text (React text nodes). Money through formatInr, dates read from the digits.
import { useEffect, useState } from "react";

import type { ApiClient } from "../../api/client";
import type { TradeContextView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { titleName } from "../../lib/names";
import { Box, Loader, SourceChip } from "../../ui";
import { longDate, rupees } from "../EvidencePanel";

export const NOTE = "Context for the officer. It does not change any finding, objection or grade.";

type Party = TradeContextView["circles"][number]["parties"][number];
type Pay = NonNullable<Party["first"]>;
type Side = Party["paid_out"];

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2025-04" -> "Apr 2025", read from the digits. */
export function monthText(month: string): string {
  const match = /^(\d{4})-(\d{2})$/.exec(month);
  const name = match ? MONTHS[Number(match[2]) - 1] : undefined;
  return match && name ? `${name} ${match[1]}` : month;
}

function count(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

function sideText(side: Side): string {
  return side.count === 0 ? "None" : `${count(side.count, "payment", "payments")}, ${rupees(Number(side.total_paise))} in all`;
}

function payText(pay: Pay): string {
  return `${rupees(Number(pay.amount_paise))} on ${longDate(pay.date)}`;
}

export function PartyTable({ party, onEvidence }: { party: Party; onEvidence: (evIds: string[]) => void }) {
  const name = titleName(party.label);
  const rows = party.months_any.ev_ids;
  if (rows.length === 0) {
    return (
      <div className="tc-party">
        <h3 className="tc-name">{name}</h3>
        <p className="muted">No payment with this party is in the applicant&apos;s bank statement.</p>
      </div>
    );
  }
  const chip = (evIds: string[]) => <SourceChip evIds={evIds} noun="transaction" onOpen={onEvidence} />;
  const pays: [string, Pay | null | undefined][] = [
    ["First payment", party.first],
    ["Last payment", party.last],
    ["Smallest payment", party.smallest],
    ["Middle payment", party.middle],
    ["Largest payment", party.largest],
  ];
  const any = party.months_any.months;
  const both = party.months_both.months;
  return (
    <div className="tc-party">
      <table className="tc-table">
        <caption className="tc-name">{name}</caption>
        <tbody>
          <tr>
            <th scope="row">Sent by the applicant</th>
            <td>{sideText(party.paid_out)}</td>
            <td>{chip(party.paid_out.ev_ids)}</td>
          </tr>
          <tr>
            <th scope="row">Received by the applicant</th>
            <td>{sideText(party.paid_in)}</td>
            <td>{chip(party.paid_in.ev_ids)}</td>
          </tr>
          <tr>
            <th scope="row">Months with any payment</th>
            <td>{`${count(any.length, "month", "months")}: ${any.map(monthText).join(", ")}`}</td>
            <td>{chip(party.months_any.ev_ids)}</td>
          </tr>
          <tr>
            <th scope="row">Months with payments both ways</th>
            <td>{both.length === 0 ? "None" : `${count(both.length, "month", "months")}: ${both.map(monthText).join(", ")}`}</td>
            <td>{chip(party.months_both.ev_ids)}</td>
          </tr>
          {pays.map(([label, pay]) =>
            pay ? (
              <tr key={label}>
                <th scope="row">{label}</th>
                <td>{payText(pay)}</td>
                <td>{chip([pay.ev_id])}</td>
              </tr>
            ) : null,
          )}
        </tbody>
      </table>
    </div>
  );
}

export function TradeContext({
  caseId,
  findings,
  client,
  onEvidence,
}: {
  caseId: string;
  findings: readonly { money_circle?: unknown }[];
  client: Pick<ApiClient, "getTradeContext">;
  onEvidence: (evIds: string[]) => void;
}) {
  const hasCircle = findings.some((f) => f.money_circle);
  const [view, setView] = useState<TradeContextView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    if (!hasCircle) return;
    let active = true;
    client.getTradeContext(caseId).then((v) => active && setView(v), (e: unknown) => active && setError(toApiError(e)));
    return () => {
      active = false;
    };
  }, [client, caseId, hasCircle]);
  if (!hasCircle) return null;
  if (error) return <ErrorNotice error={error} />;
  if (!view) return <Loader>Reading the applicant&apos;s payments with the parties of the circle…</Loader>;
  const parties = view.circles.flatMap((c) => c.parties);
  return (
    <section className="tc" aria-labelledby="tc-title">
      <Box>
        <h2 id="tc-title" className="box-title">The other parties of the circle in the applicant&apos;s bank statement</h2>
        <p className="tc-note">{NOTE}</p>
        {parties.length === 0 ? (
          <p className="muted">The circle has no other party to show.</p>
        ) : (
          view.circles.map((c) => (
            <div key={c.finding_id} className="tc-circle">
              {c.parties.map((p) => (
                <PartyTable key={p.label} party={p} onEvidence={onEvidence} />
              ))}
            </div>
          ))
        )}
      </Box>
    </section>
  );
}
