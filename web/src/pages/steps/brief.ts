// Every step starts the same way: what the agent looked at, what it found, and who comes next. The sentences only say
// what the server sent; amounts, points and counts are shown as stored.
import type { CaseDetail, ReviewPacket, WorkflowView } from "../../api/types";
import { missingKinds, OPTIONAL_KINDS, REQUIRED_KINDS } from "../../lib/documents";
import { hardStopClause, hardStopSentence } from "../../lib/ruleOutcome";
import { rupeesText } from "../case/MoneyCircle";
import { circleNotChecked } from "../engine/results";
import { CAPS } from "../engine/scoreWords";
import { figure, isPrepared, plural } from "./story";

export interface Brief {
  looked: string;
  found: string;
  next: string;
}

interface Input {
  workflow: WorkflowView;
  packet: ReviewPacket | null;
  detail: CaseDetail;
}

function list(words: string[]): string {
  return words.length <= 1 ? words.join("") : `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

function intake({ workflow }: Input): Brief {
  const types = new Set(workflow.documents.map((d) => d.doc_type as string));
  const missing = missingKinds(types);
  const optional = OPTIONAL_KINDS.filter((k) => types.has(k.type)).length;
  const files = plural(workflow.documents.length, "file");
  const working = workflow.steps[0]?.state !== "DONE";
  const failed = workflow.documents.filter((d) => d.read_status === "FAILED" || d.read_status === "REJECTED").length;
  const looked = isPrepared(workflow)
    ? `${files}. This demo case was loaded as data; the files show that data.`
    : `${files}. Each one is opened in its own process, with a time and memory limit, and searched for hidden text.`;
  if (workflow.status === "NEEDS_DOCS") {
    return {
      looked,
      found: "The business's own bank statement is missing. Without it nobody can check the money, so the case stopped here.",
      next: "Nobody. The case waits until the bank statement is added.",
    };
  }
  const all =
    missing.length === 0
      ? `All ${REQUIRED_KINDS.length} mandatory documents are here, and ${optional} of ${OPTIONAL_KINDS.length} optional ones.`
      : `${REQUIRED_KINDS.length - missing.length} of ${REQUIRED_KINDS.length} mandatory documents are here. Missing: ${list(missing.map((k) => k.name))}.`;
  return {
    looked,
    found: working ? "It is still reading." : failed > 0 ? `${all} ${plural(failed, "file")} could not be read.` : all,
    next: "Cash flow adds up the money in the bank statement.",
  };
}

function cashFlow({ workflow }: Input): Brief {
  const average = figure(workflow, "AVG_MONTHLY_TURNOVER");
  const months = figure(workflow, "MONTHS_COVERED");
  return {
    looked: `Every row of the business's own bank statement${months ? `, ${plural(Number(months), "month")}` : ""}.`,
    found:
      average === undefined
        ? "The bank statement did not give a full monthly picture."
        : `About ${rupeesText(average)} came in each month.`,
    next: "Fraud checks whether that money is what it seems.",
  };
}

function fraud({ workflow, packet }: Input): Brief {
  const own = (packet?.findings ?? []).filter((f) => f.agent === "fraud");
  const circle = own.some((f) => f.code === "CIRCULAR_TRADING");
  const serious = own.some((f) => f.severity === "CRITICAL" || f.severity === "HIGH");
  const noGst = figure(workflow, "BANK_TO_GST_RATIO") === undefined;
  const oneHolder = own.find((f) => f.code === "MULTIHOP_NOT_ASSESSABLE");
  return {
    looked: `Who paid whom, row by row${noGst ? "" : ", and the sales in the bank against the sales in the GST return"}.`,
    found: circle
      ? "Money went out through other parties and came back. Sales look bigger than they are."
      : serious
        ? "Something here needs a closer look."
        : `Nothing serious.${noGst ? " There was no GST return to compare with the bank." : ""}${
            !circleNotChecked(packet)
              ? ""
              : !oneHolder
                ? " The search for money circles stopped at its limit, so we could not check all of them."
                : ` With the statements of one account holder only, we could not check for a money circle.${
                    oneHolder.ev_ids.length > 0
                      ? " But one payment out and one payment in look like a pair. Ask for the bank statements of both companies."
                      : ""
                  }`
          }`,
    next: circle ? "Cash flow counts again without that money. Then Credit risk gives a grade." : "Credit risk gives a grade.",
  };
}

function creditRisk({ workflow }: Input): Brief {
  const risk = workflow.risk;
  const graded = risk && risk.grade !== "INCONCLUSIVE";
  const cap = risk?.caps.find((c) => c.capped_at === risk.grade);
  return {
    looked: `${plural(risk?.factors.length ?? 0, "fact")} about the business. Each one gives points.`,
    found: !risk
      ? "It left no grade."
      : !graded
        ? "A fact it needs is missing, so it gives no grade instead of a guess."
        : cap
          ? `The points look good, but ${CAPS[cap.cap_code] ?? "a finding"} caps the grade at ${cap.capped_at}, whatever the points.`
          : `${risk.score_points} of ${risk.max_points} points, so grade ${risk.grade}.`,
    next: "Policy checks the rules of the lender.",
  };
}

function policy({ packet }: Input): Brief {
  const rules = packet?.policy_results ?? [];
  const passed = rules.filter((r) => r.outcome === "PASS").length;
  const stopped = rules.filter((r) => r.rule_kind === "HARD" && r.outcome !== "PASS");
  return {
    looked: `${plural(rules.length, "rule")}. They are code, so no agent can bend them.`,
    found:
      rules.length === 0
        ? "No rule results are stored for this run."
        : stopped.length > 0
          ? `${hardStopSentence(stopped, stopped.length === 1)} That alone blocks the loan.`
          : passed === rules.length
            ? "Every rule passed."
            : "No hard rule failed. The others need the officer's attention.",
    next: "Structuring works out which loan the business can repay.",
  };
}

function structuring({ packet }: Input): Brief {
  const p = packet?.proposal;
  const none = !p || p.binding_constraint === "NONE_FEASIBLE";
  const stopped = packet?.policy_results.filter((r) => r.rule_kind === "HARD" && r.outcome !== "PASS") ?? [];
  return {
    looked: "The grade, the free cash, and the loans the business already pays.",
    found: none
      ? "No loan can be worked out from these facts, so it proposes nothing."
      : packet.blocking.blocked
        ? `By the cash alone, this loan could be repaid. It is still blocked: ${
            stopped.length > 0
              ? hardStopClause(stopped, false).replace(/\.$/, "")
              : packet.blocking.open_hard > 0
                ? "nobody can answer the Challenger's objection away"
                : "an objection needs an answer first"
          }.`
        : p.binding_constraint === "REQUESTED"
          ? "The full amount fits what the business can repay."
          : "The business can repay less than it asked for, so the loan was made smaller.",
    next: "Challenger looks for reasons to say no.",
  };
}

function challenger({ packet }: Input): Brief {
  const all = packet?.objections ?? [];
  const hard = all.some((o) => o.blocker_class === "HARD");
  return {
    looked: "Everything the other agents wrote.",
    found:
      all.length === 0
        ? "It looked for a reason to refuse this loan, and found none."
        : hard
          ? "A reason that nobody can explain away. The rest need a written answer."
          : "Points the officer has to answer in writing before approving.",
    next: "Memo writes it all down for the officer.",
  };
}

function memo({ packet }: Input): Brief {
  const sentences = packet?.cam.sentences ?? [];
  const sourced = sentences.filter((s) => s.ev_ids.length > 0).length;
  return {
    looked: "The figures, the findings, the rules and the loan.",
    found:
      sentences.length === 0
        ? "No memo is stored for this run."
        : `${sentences.length} sentences. ${sourced} of them open back to the row or page they come from. One from each part is below.`,
    next: "The officer reads it and decides.",
  };
}

/** The big word of the last step. */
export function officerTitle(detail: CaseDetail, packet: ReviewPacket | null): string {
  if (detail.status === "APPROVED") return "Approved";
  if (detail.status === "REJECTED") return "Rejected";
  if (detail.status === "SENT_BACK") return "Sent back";
  if (detail.status !== "AWAITING_APPROVAL") return "Not reached";
  if (packet === null) return "Nothing to approve";
  return packet.blocking.blocked ? "Blocked" : "Your decision";
}

function officer({ packet, detail }: Input): Brief {
  const looked = "The memo and the objections, with every source one click away.";
  switch (officerTitle(detail, packet)) {
    case "Approved":
      return { looked, found: "A person approved it.", next: "It is saved as a draft sanction record. No money moves." };
    case "Rejected":
      return { looked, found: "A person rejected it and wrote down why.", next: "Nothing. The decision stays in the audit trail." };
    case "Sent back":
      return { looked, found: "A person sent it back and wrote down why.", next: "The documents are completed, and the agents start again." };
    case "Not reached":
      return { looked: "Nothing yet.", found: "The case has not come to the officer.", next: "The officer decides when all eight agents are done." };
    case "Nothing to approve":
      return { looked, found: "There is no loan in this case, so nobody can approve it.", next: "Complete the documents and run the agents again." };
    case "Blocked":
      if (!packet?.blocking.open_hard && !packet?.policy_results.some((r) => r.rule_kind === "HARD" && r.outcome !== "PASS")) {
        return {
          looked,
          found: "Open objections need an answer before anyone can approve this case.",
          next: "Answer them in the Objections tab, reject the case, or send it back.",
        };
      }
      return {
        looked,
        found: "A hard rule or a hard objection blocks this case, so nobody can approve it.",
        next: "Reject it, or send it back. The server refuses an approval even if someone sends one by hand.",
      };
    default:
      return { looked, found: "Nothing blocks this case.", next: "A person approves, rejects or sends back. The system never decides by itself." };
  }
}

const BRIEFS: Record<string, (input: Input) => Brief> = {
  intake,
  cash_flow: cashFlow,
  fraud,
  credit_risk: creditRisk,
  policy,
  structuring,
  challenger,
  cam_writer: memo,
  officer,
};

export function briefOf(id: string, input: Input): Brief | null {
  return BRIEFS[id]?.(input) ?? null;
}
