// Decision banner (UI guide v2 page 15): the answer first, then the key facts. Every figure is the server's, formatted
// only; nothing here is computed or scored. It reads the useDecision object, so it follows an answer on this screen.
import type { CaseDetail, CaseStatus, ReviewPacket } from "../../api/types";
import { STATUS_LABELS } from "../../components/common";
import { formatInr, formatInrOrDash } from "../../lib/formatInr";
import type { Decision } from "../useDecision";
import type { CaseTabProps } from "./types";

/** One metric of the packet, as the server sends it. */
export type MetricView = ReviewPacket["metrics"][number];

export type BannerTone = "solid" | "pass" | "warn" | "stop" | "neutral";

export interface BannerWord {
  word: string;
  line: string;
  tone: BannerTone;
}

const STATUS_TONES: Partial<Record<CaseStatus, BannerTone>> = {
  INTERRUPTED: "warn",
  NEEDS_DOCS: "warn",
  AGENT_FAILED: "stop",
  REJECTED: "stop",
  APPROVED: "pass",
};

/** What the case status means for the officer, in words. */
export function statusLine(status: CaseStatus): string {
  if (status === "APPROVED" || status === "REJECTED" || status === "SENT_BACK")
    return "A decision is recorded for this case.";
  if (status === "INTERRUPTED" || status === "AGENT_FAILED") return "The analysis did not finish. It can be run again.";
  if (status === "AWAITING_APPROVAL") return "The case and its review packet do not agree. Reload the page.";
  return "There is nothing to decide yet.";
}

/**
 * The banner's word. "Blocked" when a hard rule failed or an objection still blocks; "Can be approved" only when a
 * decision is possible and nothing blocks; otherwise the case status in words. The server still decides every request.
 */
export function bannerWord(
  canDecide: boolean,
  decision: Pick<Decision, "hardBlocks" | "blocked">,
  status: CaseStatus,
): BannerWord {
  if (canDecide && decision.hardBlocks.length > 0)
    return {
      word: "Blocked",
      line: "A hard rule failed or could not be checked. You can reject or send back.",
      tone: "solid",
    };
  if (canDecide && decision.blocked)
    return { word: "Blocked", line: "An open objection blocks approval. See the Objections tab.", tone: "solid" };
  if (canDecide)
    return { word: "Can be approved", line: "No open blocking objections. The decision is yours.", tone: "pass" };
  return { word: STATUS_LABELS[status], line: statusLine(status), tone: STATUS_TONES[status] ?? "neutral" };
}

/** Cover after the loan is the metric DSCR_PROFORMA (it includes the new EMI), never DSCR. Missing: null. */
export function coverAfterLoan(metrics: readonly MetricView[]): string | null {
  const metric = metrics.find((m) => m.code === "DSCR_PROFORMA");
  if (!metric || metric.value_text === null) return null;
  // Trailing zeros only ("1.4400" -> "1.44"); the value itself is never rounded.
  const text = metric.value_text.includes(".")
    ? metric.value_text.replace(/0+$/, "").replace(/\.$/, "")
    : metric.value_text;
  return `${text}×`;
}

/** The limit of the HARD cover rule as the server wrote it, if the packet has that rule. */
export function coverLimit(packet: ReviewPacket): string | null {
  return packet.policy_results.find((r) => r.rule_id === "POL-DSCR-001")?.threshold_text ?? null;
}

function sameAmount(detail: CaseDetail, packet: ReviewPacket): boolean {
  const asked = detail.requested_amount_paise;
  return asked !== null && asked !== undefined && String(asked) === String(packet.proposal.amount_paise);
}

export function DecisionBanner({
  packet,
  detail,
  decision,
  canDecide,
}: CaseTabProps & { decision: Decision; canDecide: boolean }) {
  const { word, line, tone } = bannerWord(canDecide, decision, detail.status);
  const { proposal, blocking } = packet;
  const cover = coverAfterLoan(packet.metrics ?? []);
  const limit = coverLimit(packet);
  const same = sameAmount(detail, packet);
  return (
    <div className={`decision-banner decision-banner-${tone}`}>
      <div className="banner-answer">
        <p className="label">Decision</p>
        <p className="banner-word">{word}</p>
        <p className="banner-line">{line}</p>
        {canDecide && decision.blocked && blocking.blocked && (
          <p className="banner-detail">
            Blocked: {blocking.open_objections} open objection(s) ({blocking.reasons.join(", ")}); {blocking.open_hard}{" "}
            hard, {blocking.open_critical} critical.
          </p>
        )}
      </div>
      <dl className="banner-facts">
        <div>
          <dt className="label">Risk grade</dt>
          <dd className="banner-grade">{proposal.risk_grade}</dd>
        </div>
        <div>
          <dt className="label">Asked for</dt>
          <dd className="banner-money">{formatInrOrDash(detail.requested_amount_paise)}</dd>
          {same && <dd className="banner-sub">{proposal.tenure_months} months</dd>}
        </div>
        {!same && (
          <div>
            <dt className="label">Proposed</dt>
            <dd className="banner-money">{formatInr(proposal.amount_paise)}</dd>
            <dd className="banner-sub">{proposal.tenure_months} months</dd>
          </div>
        )}
        <div>
          <dt className="label">EMI</dt>
          <dd className="banner-money">{formatInr(proposal.emi_paise)}</dd>
        </div>
        <div>
          <dt className="label">Cover after loan</dt>
          <dd className="banner-money">{cover ?? "—"}</dd>
          {cover !== null && limit !== null && <dd className="banner-sub">limit {limit}</dd>}
        </div>
      </dl>
    </div>
  );
}

/** The banner when there is no review packet: the case status in words and what the server says is missing. */
export function NoPacketBanner({ detail, message }: { detail: CaseDetail; message: string }) {
  return (
    <div className={`decision-banner decision-banner-${STATUS_TONES[detail.status] ?? "neutral"}`}>
      <div className="banner-answer">
        <p className="label">Decision</p>
        <p className="banner-word">{STATUS_LABELS[detail.status]}</p>
        <p className="banner-line">{message}</p>
      </div>
      <dl className="banner-facts">
        <div>
          <dt className="label">Asked for</dt>
          <dd className="banner-money">{formatInrOrDash(detail.requested_amount_paise)}</dd>
        </div>
      </dl>
    </div>
  );
}
