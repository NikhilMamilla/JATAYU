// Decision banner (UI guide v2 page 15): the answer first, then the key facts. Every figure is the server's, formatted
// only; nothing here is computed or scored. It reads the useDecision object, so it follows an answer on this screen.
import type { CaseDetail, CaseStatus, ReviewPacket } from "../../api/types";
import { STATUS_LABELS } from "../../components/common";
import { decidedText } from "../../lib/decision";
import { GRADE_IS_NOT_APPROVAL, gradeShown, HOLD_WORD, holdLine, NOT_GRADED } from "../../lib/gradeHold";
import { Money } from "../../components/Money";
import { ruleValue, ruleWords } from "../../lib/words";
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

const DECIDED: ReadonlySet<CaseStatus> = new Set<CaseStatus>(["APPROVED", "REJECTED", "SENT_BACK"]);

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
  mayDecide = true,
  own = false,
): BannerWord {
  if (canDecide && decision.hardBlocks.length > 0)
    return {
      word: "Blocked",
      line: `${decision.hardBlocks.length === 1 ? "A hard rule" : `${decision.hardBlocks.length} hard rules`} did not pass: ${decision.hardBlocks.map((r) => ruleWords(r.rule_id)).join(", ")}.`,
      tone: "solid",
    };
  if (canDecide && decision.blocked)
    return { word: "Blocked", line: "An open objection blocks approval. See the Objections tab.", tone: "solid" };
  if (canDecide)
    return { word: "Can be approved", line: `No open blocking objections. ${own && mayDecide ? "Another officer has to approve it." : mayDecide ? "The decision is yours." : "An officer can approve it."}`, tone: "pass" };
  return { word: STATUS_LABELS[status], line: statusLine(status), tone: STATUS_TONES[status] ?? "neutral" };
}

/**
 * A decimal string cut to 2 decimals, rounded DOWN, never up: "1.3188" -> "1.31", "1.4" -> "1.40",
 * "-1.3112" -> "-1.32". Done on the digits, no floating point. Anything else comes back unchanged.
 */
export function twoDecimalsDown(text: string): string {
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(text.trim());
  if (!m) return text;
  const negative = m[1] === "-";
  const frac = (m[3] ?? "").padEnd(2, "0");
  let cents = BigInt(m[2] ?? "0") * 100n + BigInt(frac.slice(0, 2));
  if (negative && /[1-9]/.test(frac.slice(2))) cents += 1n; // down means away from zero for a negative value
  const sign = negative && cents > 0n ? "-" : "";
  return `${sign}${cents / 100n}.${(cents % 100n).toString().padStart(2, "0")}`;
}

/** Cover after the loan is the metric DSCR_PROFORMA (it includes the new EMI), never DSCR. Missing: null. */
export function coverAfterLoan(metrics: readonly MetricView[]): string | null {
  const metric = metrics.find((m) => m.code === "DSCR_PROFORMA");
  if (!metric || metric.value_text === null) return null;
  return `${twoDecimalsDown(metric.value_text)}×`;
}

/** The limit of the HARD cover rule in words ("1.25 or more"), if the packet has that rule. */
export function coverLimit(packet: ReviewPacket): string | null {
  const rule = packet.policy_results.find((r) => r.rule_id === "POL-DSCR-001");
  return rule ? ruleValue(rule).limit : null;
}

/** Open objections in words: "1 hard and 12 other objections are open". Counted from the server's objections. */
export function openObjectionWords(objections: Decision["objections"]): string | null {
  const open = objections.filter((o) => o.status === "OPEN");
  const hard = open.filter((o) => o.blocker_class === "HARD").length;
  const other = open.length - hard;
  if (open.length === 0) return null;
  const verb = open.length === 1 ? "is" : "are";
  if (hard > 0 && other > 0) return `${hard} hard and ${other} other objections ${verb} open`;
  if (hard > 0) return `${hard} hard objection${hard === 1 ? "" : "s"} ${verb} open`;
  return `${other} objection${other === 1 ? "" : "s"} ${verb} open`;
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
  mayDecide = true,
  own = false,
  held = null,
}: CaseTabProps & { decision: Decision; canDecide: boolean; mayDecide?: boolean; own?: boolean; held?: string | null }) {
  const banner = bannerWord(canDecide, decision, detail.status, mayDecide, own);
  const { word, tone } = banner;
  const line = !canDecide && detail.last_decision && DECIDED.has(detail.status) ? decidedText(detail.last_decision) : banner.line;
  const { proposal } = packet;
  const openWords = canDecide && decision.blocked ? openObjectionWords(decision.objections) : null;
  const cover = coverAfterLoan(packet.metrics ?? []);
  const limit = coverLimit(packet);
  const same = sameAmount(detail, packet);
  // No loan fits inside policy: there is no proposed amount and no EMI, so a dash, never "₹0.00".
  const noLoan = proposal.binding_constraint === "NONE_FEASIBLE";
  const grade = gradeShown(packet, detail.status, decision.objections);
  return (
    <div className={`decision-banner decision-banner-${tone}`}>
      <div className="banner-answer">
        <p className="label">Decision</p>
        <p className={word.length > 20 ? "banner-word banner-word-long" : "banner-word"}>{word}</p>
        <p className="banner-line">{line}</p>
        {canDecide && packet.two_papers && <p className="banner-detail">{packet.two_papers}</p>}
        {openWords && <p className="banner-detail">{openWords}</p>}
        {grade.kind === "hold" && <p className="banner-detail">{GRADE_IS_NOT_APPROVAL}</p>}
      </div>
      <dl className="banner-facts">
        <div>
          <dt className="label">Risk grade</dt>
          {grade.kind === "none" && <dd className="banner-grade-none">{NOT_GRADED}</dd>}
          {grade.kind === "grade" && <dd className="banner-grade">{grade.grade}</dd>}
          {grade.kind === "hold" && (
            <>
              <dd className="banner-grade res-hold">{HOLD_WORD}</dd>
              <dd className="banner-sub res-hold-line">{holdLine(grade.grade)}</dd>
            </>
          )}
          {grade.kind !== "none" && held && <dd className="banner-sub">held by {held}</dd>}
        </div>
        <div>
          <dt className="label">Asked for</dt>
          <dd className="banner-money"><Money paise={detail.requested_amount_paise} /></dd>
          {same && <dd className="banner-sub">{proposal.tenure_months} months</dd>}
        </div>
        {!same && (
          <div>
            <dt className="label">Proposed</dt>
            <dd className="banner-money"><Money paise={noLoan ? null : proposal.amount_paise} /></dd>
            {!noLoan && <dd className="banner-sub">{proposal.tenure_months} months</dd>}
          </div>
        )}
        <div>
          <dt className="label">EMI</dt>
          <dd className="banner-money"><Money paise={noLoan ? null : proposal.emi_paise} /></dd>
        </div>
        <div>
          <dt className="label">Cover after this loan</dt>
          <dd className="banner-money">{cover ?? "—"}</dd>
          {cover !== null && limit !== null && <dd className="banner-sub">needs {limit}</dd>}
        </div>
      </dl>
    </div>
  );
}

/** The banner when there is no review packet: the case status in words and what the server says is missing. */
export function NoPacketBanner({ detail, message }: { detail: CaseDetail; message: string }) {
  // It waits for an officer, but the agents left no loan: nothing can be approved, so the word is not "Awaiting approval".
  const noLoan = detail.status === "AWAITING_APPROVAL";
  return (
    <div className={`decision-banner decision-banner-${noLoan ? "solid" : (STATUS_TONES[detail.status] ?? "neutral")}`}>
      <div className="banner-answer">
        <p className="label">Decision</p>
        <p className="banner-word">{noLoan ? "Blocked" : STATUS_LABELS[detail.status]}</p>
        <p className="banner-line">{message}</p>
      </div>
      <dl className="banner-facts">
        <div>
          <dt className="label">Asked for</dt>
          <dd className="banner-money"><Money paise={detail.requested_amount_paise} /></dd>
        </div>
      </dl>
    </div>
  );
}
