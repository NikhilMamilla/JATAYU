// "Behind the screen": one plain sentence under a line of the log, built from the stored results of the same run. When
// nothing safe can be said about a line, there is no sentence. Amounts and counts are shown as stored, never worked out.
import type { ActivityView, CaseDetail, ReviewPacket, WorkflowView } from "../../api/types";
import { findingSentence, ruleWords } from "../../lib/words";
import { rupeesText } from "../case/MoneyCircle";
import { rateText } from "../case/SummaryTab";
import { CAPS } from "../engine/scoreWords";
import { figure, plural, ratioText } from "./story";

type Line = ActivityView["lines"][number];
export interface Records {
  workflow: WorkflowView;
  packet: ReviewPacket | null;
  detail: CaseDetail;
}

const times = (value: string | undefined) => ratioText(value).replace("×", " times");
const list = (words: string[]) => (words.length < 2 ? words.join("") : `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`);
const small = (words: string) => (/^[A-Z][a-z]/.test(words) ? words.charAt(0).toLowerCase() + words.slice(1) : words);

function figures(line: Line, { workflow, packet }: Records): string | null {
  const has = (code: string) => line.codes?.includes(code) ?? false;
  const value = (code: string) => (has(code) ? figure(workflow, code) : undefined);
  if (line.agent === "cash_flow" && has("TOTAL_INFLOW_ADJ") && !has("TOTAL_INFLOW")) {
    const after = value("TOTAL_INFLOW_ADJ");
    const before = figure(workflow, "TOTAL_INFLOW");
    return after === undefined ? null : `Saved the new money-in total, ${rupeesText(after)}${before === undefined ? "" : `. Before that it was ${rupeesText(before)}`}.`;
  }
  if (line.agent === "cash_flow") {
    const total = value("TOTAL_INFLOW");
    const average = value("AVG_MONTHLY_TURNOVER");
    const months = value("MONTHS_COVERED");
    const balance = value("ABB");
    const bounces = value("BOUNCE_COUNT");
    const cover = value("DSCR");
    const out: string[] = [];
    if (total !== undefined) {
      out.push(`Read the bank rows${months === undefined ? "" : ` for ${plural(Number(months), "month")}`}: ${rupeesText(total)} came in${average === undefined ? "" : `, about ${rupeesText(average)} a month`}.`);
    }
    if (balance !== undefined) out.push(`The average balance is ${rupeesText(balance)}${bounces === undefined ? "" : `, with ${plural(Number(bounces), "cheque bounce")}`}.`);
    if (cover !== undefined) out.push(`The cover for the debt it already has is ${times(cover)}.`);
    return out.join(" ") || null;
  }
  if (has("BANK_TO_GST_RATIO")) return "Compared the sales in the bank with the sales in the GST return.";
  if (line.agent === "credit_risk") {
    const checked = [has("KYC_MATCH") && "that the PAN and name match", has("UDYAM_VALID") && "that the Udyam registration is valid"].filter((w) => w !== false);
    return checked.length > 0 ? `Checked ${checked.join(", and ")}.` : null;
  }
  if (has("DSCR_PROFORMA")) {
    const cover = value("DSCR_PROFORMA");
    const rule = packet?.policy_results.find((r) => r.rule_id === "POL-DSCR-001");
    const met = rule?.outcome === "PASS" ? " That is enough for the lender's rule." : rule?.outcome === "FAIL" ? " That is too low for the lender's rule." : "";
    return cover === undefined ? null : `Worked out the cover after this new loan: ${times(cover)}.${met}`;
  }
  return null;
}

/** Rules that ended like this finding says, by name. */
const POLICY_FINDINGS: Record<string, [(r: ReviewPacket["policy_results"][number]) => boolean, string]> = {
  POLICY_HARD_FAIL: [(r) => r.rule_kind === "HARD" && r.outcome === "FAIL", "A hard rule that fails blocks the loan."],
  POLICY_SOFT_FAIL: [(r) => r.rule_kind === "SOFT" && r.outcome === "FAIL", "The officer has to look at it and answer."],
  POLICY_UNKNOWN_FACT: [(r) => r.outcome === "UNKNOWN", "It is shown as Not checked, never as passed."],
};

function finding(line: Line, { packet }: Records): string | null {
  const code = line.codes?.[0];
  if (!packet || code === undefined) return null;
  const policy = POLICY_FINDINGS[code];
  if (policy) {
    const names = packet.policy_results.filter(policy[0]).map((r) => ruleWords(r.rule_id));
    return names.length === 0 ? null : `${names.length === 1 ? "The rule" : "The rules"}: ${list(names)}. ${policy[1]}`;
  }
  const found = packet.findings.filter((f) => f.agent === line.agent && f.code === code);
  const circle = found[0]?.money_circle;
  if (circle) {
    return `${rupeesText(circle.amount_paise)} went from the business through ${plural(circle.parties.length - 1, "other party", "other parties")} and came back within ${plural(circle.elapsed_days, "day")}. Sales can look bigger than they are.`;
  }
  if (code === "POSSIBLE_SAME_PARTY") return "Some payer names look alike. They are pointed out, never joined by the system.";
  if (code === "MULTIHOP_NOT_ASSESSABLE") return "Money that moves through other parties can only be followed with their bank statements too.";
  // Several findings with one code cannot be told apart in the log, so only a single one is explained.
  return found.length === 1 && found[0] ? findingSentence(found[0].text) : null;
}

const MESSAGES: Record<string, string> = {
  RECHECK_INFLOW_EXCLUDING: "Fraud did not trust that money, so it asked Cash flow to check the total without it.",
  RECHECK_ANSWER: "Cash flow answered with the new total.",
  ROW_IN_DOUBT: "Intake warned Cash flow about a row that it could not trust.",
  ROW_IN_DOUBT_ANSWER: "Cash flow counted the money with and without that row, for the Challenger.",
  STRESS_COVER: "The loan passes only just, so Challenger asks what happens if the business earns a little less.",
  STRESS_COVER_ANSWER: "Structuring worked the cover out again with less cash. The officer sees the answer.",
  INTEGRITY_SUMMARY: "Fraud passed on what Intake noticed about the files, so that it is not forgotten.",
};

/** `before`: the lines above this one, to tell the two passes of Policy apart. */
export function explain(line: Line, before: readonly Line[], records: Records): string | null {
  const { workflow, packet, detail } = records;
  switch (line.kind) {
    case "DOCUMENT": {
      const file = workflow.documents.find((d) => d.doc_id === line.codes?.[0]);
      if (!file) return null;
      const pages = file.page_count ? plural(file.page_count, "page") : "The file";
      if (file.read_status === "PARSED") return `${pages}, opened in its own limited process and read.`;
      if (file.read_status === "PARTIAL") return `${pages}, opened in its own limited process. Not all of it could be checked.`;
      return file.read_status === "NEEDS_PASSWORD" ? "The file asks for a password, so it could not be read." : file.read_status ? "The file could not be read." : null;
    }
    case "FIGURE":
      return figures(line, records);
    case "FINDING":
      return finding(line, records);
    case "MESSAGE": {
      const message = workflow.messages.find((m) => m.frm === line.agent && m.text === line.text);
      return message ? (MESSAGES[message.code] ?? null) : null;
    }
    case "GRADE": {
      const risk = workflow.risk;
      if (!risk) return null;
      if (risk.grade === "INCONCLUSIVE") return "A fact it needs is missing, so it gives no grade instead of a guess.";
      const cap = risk.caps.find((c) => c.capped_at === risk.grade);
      return `Grade ${risk.grade}, with ${risk.score_points} of ${risk.max_points} points. ${cap ? `The points are not what counts here: ${CAPS[cap.cap_code] ?? "a finding"} caps the grade at ${cap.capped_at}.` : "No cap applies."}`;
    }
    case "RULE": {
      const names = (line.codes ?? []).map((c) => small(ruleWords(c)));
      if (names.length === 0) return null;
      const second = before.some((l) => l.agent === "structuring");
      return second ? `On the loan itself: ${list(names)}.` : `Rules such as ${list(names.slice(0, 4))}. They are written in code.`;
    }
    case "LOAN": {
      const loan = packet?.proposal;
      if (!loan) return null;
      if (loan.binding_constraint === "NONE_FEASIBLE") return "No loan fits, so it proposes nothing.";
      return `Proposed ${rupeesText(loan.amount_paise)} over ${plural(loan.tenure_months, "month")} at ${rateText(loan.rate_bp)}, ${rupeesText(loan.emi_paise)} each month. ${
        packet.blocking.blocked ? "The case is blocked, so nobody can approve it now." : detail.status === "APPROVED" ? "A person approved it later." : "It is only a proposal until a person approves."
      }`;
    }
    case "OBJECTION": {
      const same = (packet?.objections ?? []).filter((o) => o.code === line.codes?.[0]);
      if (same.length === 0) return null;
      if (same.every((o) => o.blocker_class === "HARD")) return "This one cannot be answered away. Nobody can approve the loan while it stands.";
      return same.some((o) => o.blocker_class === "HARD") ? null : "The officer has to answer it in writing before the loan can be approved.";
    }
    case "MEMO": {
      const n = packet?.cam.sentences.length ?? 0;
      return n === 0 ? null : `Wrote ${plural(n, "sentence")} for the officer. The sources open the rows or pages behind the figures.`;
    }
    default:
      return null;
  }
}
