// The values this case put into the code on screen, and what came out. Read from the same stored results the step shows;
// nothing is worked out here except what the text says (a count, a division shown as a check).
import type { ReviewPacket, WorkflowView } from "../../api/types";
import { rupeesText } from "../case/MoneyCircle";
import { rateText } from "../case/SummaryTab";
import { figure } from "./story";

export type Line = [name: string, value: string];

const titled = (name: string) => name.toLowerCase().replace(/\b[a-z]/g, (c) => c.toUpperCase());
const num = (text: string | undefined) => (text === undefined ? undefined : Number(text));

export function thisCase(idea: string, w: WorkflowView, p: ReviewPacket | null): Line[] {
  const money = (code: string): string | undefined => {
    const v = num(figure(w, code));
    return v === undefined ? undefined : rupeesText(v);
  };
  const line = (name: string, value: string | undefined | null): Line[] => (value === undefined || value === null ? [] : [[name, value]]);
  const rules = p?.policy_results ?? [];
  const hard = rules.filter((r) => r.rule_kind === "HARD" && r.outcome !== "PASS");
  const circle = p?.findings.find((f) => f.money_circle)?.money_circle;
  const loan = p?.proposal;
  switch (idea) {
    case "slot":
      return [["Files in this case", String(w.documents.length)]];
    case "hidden": {
      const seen = (p?.objections ?? []).filter((o) => o.code === "CHK_SCAN_SIGNAL").length;
      return p ? [["Hidden text found", seen === 0 ? "none" : `${seen}, sent to the officer`]] : [];
    }
    case "cover":
      return line("Cover before the loan", figure(w, "DSCR"));
    case "free":
      return [...line("Free cash of a year", money("CFADS_ANNUAL")), ...line("Debt of a year", money("DEBT_SERVICE_ANNUAL"))];
    case "bounce":
      return line("Failed payments", figure(w, "BOUNCE_COUNT"));
    case "recount":
      return [...line("Sales that came in", money("TOTAL_INFLOW")), ...line("Counted again", money("TOTAL_INFLOW_ADJ"))];
    case "business":
      return line("Sales that came in", money("TOTAL_INFLOW"));
    case "average":
      return [...line("Full months", figure(w, "MONTHS_COVERED")), ...line("Average", money("AVG_MONTHLY_TURNOVER"))];
    case "circle":
      return circle
        ? [["Path", [...circle.parties, circle.parties[0]].map((q) => titled(q?.label ?? "")).join(" → ")], ["Days", `${circle.elapsed_days} (limit 90)`]]
        : p ? [["Circles found", "none"]] : [];
    case "close":
      return circle ? [["Amount in the circle", rupeesText(circle.amount_paise)]] : [];
    case "gst":
      return line("Bank ÷ GST", figure(w, "BANK_TO_GST_RATIO"));
    case "points":
      return w.risk ? [["Points", `${w.risk.score_points} of ${w.risk.max_points}`]] : [];
    case "cap":
      return w.risk ? [["Final grade", w.risk.grade], ["Pulled down", w.risk.caps.length > 0 ? "yes" : "no"]] : [];
    case "rule":
      return rules.length > 0 ? [["Passed", `${rules.filter((r) => r.outcome === "PASS").length} of ${rules.length}`]] : [];
    case "block":
      return rules.length > 0 ? [["Hard rules that stop it", hard.length === 0 ? "none" : hard.map((r) => r.rule_id).join(", ")]] : [];
    case "binding":
      return loan && loan.amount_paise > 0 ? [["Proposed", rupeesText(loan.amount_paise)], ["Decided by", loan.binding_constraint]] : [];
    case "emi":
      return loan && loan.amount_paise > 0
        ? [["principal", rupeesText(loan.amount_paise)], ["rate", rateText(loan.rate_bp)], ["tenure", `${loan.tenure_months} months`], ["emi", rupeesText(loan.emi_paise)]]
        : [];
    case "capacity":
      return [...line("Cover before the loan", figure(w, "DSCR")), ...line("Cover after the loan", figure(w, "DSCR_PROFORMA")), ["Lowest allowed", "1.25"]];
    case "list":
      return p ? [["Objections raised", String(p.objections.length)]] : [];
    case "near":
      return p ? [["Only just passed", String(p.objections.filter((o) => o.code === "CHK_NEAR_LIMIT").length)]] : [];
    case "hard":
      return p ? [["Can't be answered away", String(p.objections.filter((o) => o.blocker_class === "HARD").length)]] : [];
    case "message":
      return [["Messages in this case", String(w.messages.length)]];
    case "thrown":
      return p ? [["Sentences kept", String(p.cam.sentences.length)], ["Thrown away", String(p.cam.deleted_count)]] : [];
    case "seal":
      return p ? [["Fingerprint of this memo", `${p.cam.cam_hash.slice(0, 12)}…`]] : [];
    case "numbers":
      return p ? [["Sentences kept", String(p.cam.sentences.length)]] : [];
    case "evidence":
      return p ? [["Evidence ids behind them", String(new Set(p.cam.sentences.flatMap((s) => s.ev_ids)).size)]] : [];
    case "gate":
      return p ? [["hard_failed", hard.length > 0 ? "True" : "False"], ["Approve", p.blocking.blocked ? "refused" : "allowed"]] : [];
    default:
      return [];
  }
}
