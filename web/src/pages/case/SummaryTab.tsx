// Summary tab. For now: today's review packet facts. Sathwik builds the guide v2 Summary here (styles/summary.css).
import { shortHash } from "../../components/common";
import { formatInr } from "../../lib/formatInr";
import type { CaseTabProps } from "./types";

export function SummaryTab({ packet }: CaseTabProps) {
  const { proposal } = packet;
  return (
    <>
      <h2>Review packet</h2>
      <dl className="facts">
        <dt>Case version / run</dt>
        <dd>
          {packet.case_version} / {packet.run_no}
        </dd>
        <dt>Proposal hash</dt>
        <dd>
          <code>{shortHash(packet.proposal_hash)}</code>
        </dd>
        <dt>CAM hash</dt>
        <dd>
          <code>{shortHash(packet.cam_hash)}</code>
        </dd>
        <dt>Proposed amount</dt>
        <dd>
          {formatInr(proposal.amount_paise)} over {proposal.tenure_months} months, EMI {formatInr(proposal.emi_paise)},
          grade {proposal.risk_grade}
        </dd>
      </dl>
    </>
  );
}
