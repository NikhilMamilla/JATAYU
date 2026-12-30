// One plain answer per case for the case list: what happened, and why. It repeats what the server decided (status,
// blocking, findings, rules) in words; it judges nothing.
import type { CaseSummary, ReviewPacket } from "../api/types";
import type { ChipTone, IconName } from "../ui";
import { rupeesText } from "../pages/case/MoneyCircle";
import { didNotPass, hardStopSentence } from "./ruleOutcome";
import { checkWords } from "./words";

export interface Outcome {
  word: string;
  why: string;
  tone: ChipTone;
  icon: IconName;
}

/** From the status alone; null while a case waits for an officer, because then the packet has the answer. */
export function statusOutcome(status: CaseSummary["status"]): Outcome | null {
  switch (status) {
    case "NEEDS_DOCS":
      return { word: "Needs documents", why: "The bank statement is missing, so the agents stopped.", tone: "warn", icon: "triangle-alert" };
    case "QUEUED":
    case "RUNNING":
      return { word: "Agents working", why: "The result comes in about half a minute.", tone: "neutral", icon: "loader-circle" };
    case "APPROVED":
      return { word: "Approved", why: "An officer approved it. No money moves.", tone: "pass", icon: "check" };
    case "REJECTED":
      return { word: "Rejected", why: "An officer rejected it, with a reason.", tone: "stop", icon: "x" };
    case "SENT_BACK":
      return { word: "Sent back", why: "An officer sent it back, with a reason.", tone: "warn", icon: "undo-2" };
    case "INTERRUPTED":
    case "AGENT_FAILED":
      return { word: "Did not finish", why: "The analysis stopped. It can be run again.", tone: "warn", icon: "triangle-alert" };
    case "AWAITING_APPROVAL":
      return null;
    default:
      return { word: "Not analysed yet", why: "Documents are still being added.", tone: "neutral", icon: "circle" };
  }
}

export const NO_LOAN: Outcome = {
  word: "Blocked",
  why: "No loan could be worked out from these documents.",
  tone: "solid",
  icon: "octagon-alert",
};

function objectionReason(packet: ReviewPacket): string {
  const hard = packet.objections.find((o) => o.blocker_class === "HARD" && o.status === "OPEN");
  return hard ? `${checkWords(hard.code, hard.blocker_class)}.` : "An objection has to be dealt with first.";
}

/** From the review packet of a case that waits for an officer. */
export function packetOutcome(packet: ReviewPacket): Outcome {
  const rules = packet.policy_results;
  const stopped = rules.filter((r) => r.rule_kind === "HARD" && r.outcome !== "PASS");
  const first = stopped.find(didNotPass) ?? stopped[0]; // one short line: a rule that failed says more than one not checked
  if (packet.blocking.blocked) {
    const circle = packet.findings.find((f) => f.code === "CIRCULAR_TRADING");
    const amount = circle?.money_circle?.amount_paise;
    const why = circle
      ? amount === undefined
        ? "Fraud found: money went in a circle."
        : `Fraud found: ${rupeesText(amount)} went in a circle.`
      : packet.proposal.risk_grade === "INCONCLUSIVE"
        ? "Facts are missing, so there is no grade."
        : first !== undefined
          ? hardStopSentence([first])
          : objectionReason(packet);
    return { word: "Blocked", why, tone: "solid", icon: "octagon-alert" };
  }
  const passed = rules.filter((r) => r.outcome === "PASS").length;
  return {
    word: "Can be approved",
    why: `${passed} of ${rules.length} rules passed, grade ${packet.proposal.risk_grade}. An officer decides.`,
    tone: "pass",
    icon: "check",
  };
}
