// Plain words for the case screen (UI guide v2, page 19): show the words first, keep the code small beside them.
// ruleWords and checkWords are page 19 word for word. ruleValue turns a rule's observed_text and threshold_text into
// plain words; when it cannot, it shows the server's text unchanged. Nothing here computes a financial figure but one: the
// gap of a failed rule is the exact difference of the two stored numbers, worked out on their digits (no floating point).
// Money goes through formatInr, a share is moved two decimal places on its digits.
import type { PolicyResultView } from "../api/types";
import { formatInr } from "./formatInr";

const RULE_WORDS: Record<string, string> = {
  "POL-AMT-001": "Loan amount",
  "POL-TEN-001": "Tenure",
  "POL-DSCR-001": "Cover after the loan",
  "POL-BNC-001": "Cheque bounces",
  "POL-KYC-001": "PAN and name match",
  "POL-UDY-001": "Udyam registration valid",
  "POL-SEC-001": "Business type allowed",
  "POL-RSK-001": "Risk grade available",
  "POL-FRD-001": "Critical fraud flags",
  "POL-VIN-001": "Years in business",
  "POL-BUR-001": "Credit score",
  "POL-BUR-002": "Credit report is recent",
  "POL-REC-001": "GST matches the bank",
  "POL-CSH-001": "Cash share of deposits",
  "POL-CON-001": "Largest single payer",
};

const CHECK_WORDS: Record<string, string> = {
  CHK_POLICY_HARD: "A hard policy rule did not pass",
  CHK_AGENT_FAILED: "Part of the analysis is missing",
  CHK_AGENT_INCONCLUSIVE: "A required figure could not be concluded",
  CHK_CRITICAL_FINDING: "A critical finding needs your attention",
  CHK_SCAN_SIGNAL: "The file scan found something unusual",
  CHK_GST_MISSING: "GST data is missing",
  CHK_MISSING_MONTHS: "A figure covers only part of the period",
  CHK_STALE_BUREAU: "The credit report is too old",
  CHK_NEAR_LIMIT: "A hard rule passed, close to its limit",
  CHK_CONTRADICTION: "Two records disagree",
  CHK_BINDING_NOT_REQUESTED: "The loan is limited by a rule, not the request",
  CHK_FALLBACK_USED: "A step used its backup method",
  CHK_CAM_INSUFFICIENT_EVIDENCE: "A memo sentence had no source",
};

const UNNAMED = "—";

/** The plain words for a policy rule id; an unknown id comes back as itself. */
export function ruleWords(ruleId: string): string {
  return RULE_WORDS[ruleId] ?? (ruleId || UNNAMED);
}

/** The plain words for an objection code; an unknown code comes back as itself. A contradiction that nobody can answer
 *  away is a changed bank statement. */
export function checkWords(code: string, blockerClass?: string): string {
  if (code === "CHK_CONTRADICTION" && blockerClass === "HARD") return "A row of the bank statement does not add up";
  return CHECK_WORDS[code] ?? (code || UNNAMED);
}

const FIGURE_WORDS: Record<string, string> = {
  ABB: "the average bank balance",
  AVG_MONTHLY_TURNOVER: "the money in per month",
  BOUNCE_COUNT: "the number of cheque bounces",
  CASH_DEPOSIT_SHARE: "the share of cash deposits",
  EMI_OUTFLOW: "the loan instalments already paid",
  INFLOW_CONCENTRATION: "the share of the largest payer",
  NET_INFLOW: "money in minus money out",
  TOTAL_INFLOW: "the total money in",
  TOTAL_INFLOW_ADJ: "the money in after the re-count",
  TOTAL_OUTFLOW: "the total money out",
  DSCR: "the cover before this loan",
  DSCR_PROFORMA: "the cover after this loan",
  BANK_TO_GST_RATIO: "the bank against the GST return",
};

const FINDING_WORDS: Record<string, string> = {
  CIRCULAR_TRADING: "money went in a circle",
  ROUND_TRIPPING: "money went out and came back",
  GST_BANK_MISMATCH: "the bank and the GST return do not match",
  KYC_IDENTITY_MISMATCH: "the identity papers do not match",
  UDYAM_INVALID: "the Udyam certificate does not match the business",
  HIDDEN_TEXT: "text that a reader can't see",
  INJECTION_PHRASE: "a sentence that tries to give orders",
  TAMPER_METADATA: "signs that the file was changed",
  ACTIVE_CONTENT: "hidden commands in the file",
};

/** One objection's own sentence with its codes in words. A sentence it does not know comes back unchanged. */
export function objectionSentence(text: string, rules?: readonly { rule_id: string; outcome: string }[]): string {
  let m = /^HARD policy rule (POL-[A-Z]+-\d+)(?: \([^)]*\))? did not pass\.$/.exec(text);
  if (m) {
    // The stored text says "did not pass" for a rule that failed and for one that could not be checked. The outcome
    // in the policy results tells which: a rule that is UNKNOWN was never checked.
    const id = m[1] ?? "";
    const outcome = rules?.find((r) => r.rule_id === id)?.outcome;
    return outcome === "UNKNOWN" ? `The hard rule “${ruleWords(id)}” could not be checked.` : `The hard rule “${ruleWords(id)}” did not pass.`;
  }
  m = /^HARD rule (POL-[A-Z]+-\d+) passed close to its limit\.$/.exec(text);
  if (m) return `The hard rule “${ruleWords(m[1] ?? "")}” passed, but only just. Is there enough room?`;
  m = /^An open CRITICAL finding ([A-Z_]+) needs an officer's attention\.$/.exec(text);
  if (m) return `A critical finding is open: ${FINDING_WORDS[m[1] ?? ""] ?? m[1]}.`;
  m = /^Finding ([A-Z_]+) contradicts a document or another figure\.$/.exec(text);
  if (m && FINDING_WORDS[m[1] ?? ""]) return `Two records disagree: ${FINDING_WORDS[m[1] ?? ""]}.`;
  m = /^A document scan found ([A-Z_]+); an officer must review the document before approval\.$/.exec(text);
  if (m && FINDING_WORDS[m[1] ?? ""]) return `The file check found ${FINDING_WORDS[m[1] ?? ""]}. Look at the document, then write what you found.`;
  m = /^Metric ([A-Z_]+) was computed on part of the period only\.$/.exec(text);
  if (m) return `Only part of the year is known for ${FIGURE_WORDS[m[1] ?? ""] ?? m[1]}.`;
  m = /^Mandatory metric ([A-Z_]+) could not be concluded\.$/.exec(text);
  if (m) return `A needed figure is not known: ${FIGURE_WORDS[m[1] ?? ""] ?? m[1]}.`;
  return text;
}

// How each rule's fact is measured (config/policy/lending_policy_v1.yaml). `yes`: a yes-or-no fact whose rule words
// are the good case ("GST matches the bank"), so IS_FALSE on a mismatch fact reads as "Yes" when there is none.
type Unit = "paise" | "months" | "days" | "number" | "share" | "yes" | "code";

const RULE_UNITS: Record<string, Unit> = {
  "POL-AMT-001": "paise",
  "POL-TEN-001": "months",
  "POL-DSCR-001": "number",
  "POL-BNC-001": "number",
  "POL-KYC-001": "yes",
  "POL-UDY-001": "yes",
  "POL-SEC-001": "code",
  "POL-RSK-001": "yes",
  "POL-FRD-001": "number",
  "POL-VIN-001": "months",
  "POL-BUR-001": "number",
  "POL-BUR-002": "days",
  "POL-REC-001": "yes",
  "POL-CSH-001": "share",
  "POL-CON-001": "share",
};

type Op = "LTE" | "GTE" | "LT" | "GT" | "EQ" | "IN" | "NOT_IN" | "BETWEEN" | "IS_TRUE" | "IS_FALSE";

const OPS = new Set<string>(["LTE", "GTE", "LT", "GT", "EQ", "IN", "NOT_IN", "BETWEEN", "IS_TRUE", "IS_FALSE"]);
const SYMBOLS: Record<string, Op> = { ">=": "GTE", "<=": "LTE", "<": "LT", ">": "GT", "=": "EQ" };

const NUMBER = /^-?\d+(\.\d+)?$/;
const DIGITS = /^\d+$/;

interface Threshold {
  op: Op;
  arg: string;
}

/** "LTE 500000000", "IS_TRUE", "NOT_IN [A, B]", ">= 1.25" or a bare number; null for anything else. */
function parseThreshold(text: string): Threshold | null {
  const t = text.trim();
  if (NUMBER.test(t)) return { op: "EQ", arg: t };
  const symbol = /^(>=|<=|<|>|=)\s*(.+)$/.exec(t);
  if (symbol) {
    const op = SYMBOLS[symbol[1] ?? ""];
    return op ? { op, arg: (symbol[2] ?? "").trim() } : null;
  }
  const named = /^([A-Z_]+)(?:\s+(.*))?$/.exec(t);
  if (!named || !OPS.has(named[1] ?? "")) return null;
  return { op: named[1] as Op, arg: (named[2] ?? "").trim() };
}

function listItems(arg: string): string[] | null {
  const m = /^\[(.*)\]$/.exec(arg);
  if (!m) return null;
  const items = (m[1] ?? "").split(",").map((s) => s.trim()).filter(Boolean);
  return items.length > 0 ? items : null;
}

function joinOr(items: string[]): string {
  return items.length <= 1 ? items.join("") : `${items.slice(0, -1).join(", ")} or ${items[items.length - 1]}`;
}

function codeWords(code: string): string {
  return code.toLowerCase().replace(/_/g, " ");
}

function capital(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "0.255" -> "25.5%": the decimal point moves two places on the digits; no floating point. */
function percent(share: string): string | null {
  if (!/^\d+(\.\d+)?$/.test(share)) return null;
  const [whole = "", fraction = ""] = share.split(".");
  const padded = `${fraction}00`;
  const head = `${whole}${padded.slice(0, 2)}`.replace(/^0+(?=\d)/, "");
  const tail = padded.slice(2).replace(/0+$/, "");
  return tail ? `${head}.${tail}%` : `${head}%`;
}

function plural(n: string, one: string, many: string): string {
  return `${n} ${n === "1" ? one : many}`;
}

/** One number in the rule's unit, or null when the text is not a number of that kind. */
function amount(text: string, unit: Unit | undefined): string | null {
  if (unit === "paise") return DIGITS.test(text) ? formatInr(text).replace(/\.00$/, "") : null;
  if (unit === "months") return DIGITS.test(text) ? plural(text, "month", "months") : null;
  if (unit === "days") return DIGITS.test(text) ? plural(text, "day", "days") : null;
  if (unit === "share") return percent(text);
  return NUMBER.test(text) ? text : null;
}

function limitWords(t: Threshold, unit: Unit | undefined): string | null {
  switch (t.op) {
    case "IS_TRUE":
      return "Yes";
    case "IS_FALSE":
      return unit === "yes" ? "Yes" : "No";
    case "IN":
    case "NOT_IN": {
      const items = listItems(t.arg);
      if (!items) return null;
      const words = joinOr(items.map(codeWords));
      return t.op === "IN" ? `One of ${words}` : `Not ${words}`;
    }
    case "BETWEEN": {
      const items = listItems(t.arg);
      if (!items || items.length !== 2) return null;
      const [low = "", high = ""] = items;
      if (unit === "months" || unit === "days") {
        return DIGITS.test(low) && DIGITS.test(high) ? `${low} to ${high} ${unit}` : null;
      }
      const a = amount(low, unit);
      const b = amount(high, unit);
      return a && b ? `${a} to ${b}` : null;
    }
    default: {
      const n = amount(t.arg, unit);
      if (n === null) return null;
      if (t.op === "LTE") return `${n} or less`;
      if (t.op === "GTE") return `${n} or more`;
      if (t.op === "LT") return `less than ${n}`;
      if (t.op === "GT") return `more than ${n}`;
      return n;
    }
  }
}

function valueWords(text: string, unit: Unit | undefined, t: Threshold | null): string | null {
  if (text === "true" || text === "false") {
    const holds = text === "true";
    const turned = unit === "yes" && t?.op === "IS_FALSE" ? !holds : holds;
    return turned ? "Yes" : "No";
  }
  if (unit === "code") return /^[A-Z][A-Z0-9_]*$/.test(text) ? capital(codeWords(text)) : null;
  return amount(text, unit);
}

/** A rule's observed value and limit in plain words, for the Rules table. Never an empty string. */
export function ruleValue(result: Pick<PolicyResultView, "rule_id" | "observed_text" | "threshold_text">): {
  value: string;
  limit: string;
} {
  const unit = RULE_UNITS[result.rule_id];
  const threshold = parseThreshold(result.threshold_text);
  const observed = result.observed_text.trim();
  const value =
    observed === "" || observed === "unknown"
      ? UNNAMED
      : (valueWords(observed, unit, threshold) ?? result.observed_text);
  const limit = (threshold && limitWords(threshold, unit)) ?? (result.threshold_text || UNNAMED);
  return { value, limit };
}

/** Exact `a - b` for two plain decimal texts, as a decimal text ("0" when equal); null when either is not a plain number.
 * Done on scaled whole numbers, never on floating point. */
function difference(a: string, b: string): string | null {
  if (!NUMBER.test(a) || !NUMBER.test(b)) return null;
  const split = (t: string) => {
    const negative = t.startsWith("-");
    const [whole = "", fraction = ""] = (negative ? t.slice(1) : t).split(".");
    return { negative, whole, fraction };
  };
  const x = split(a);
  const y = split(b);
  const digits = Math.max(x.fraction.length, y.fraction.length);
  const scaled = (n: ReturnType<typeof split>) => {
    const v = BigInt(`${n.whole}${n.fraction.padEnd(digits, "0")}`);
    return n.negative ? -v : v;
  };
  const diff = scaled(x) - scaled(y);
  const text = (diff < 0n ? -diff : diff).toString().padStart(digits + 1, "0");
  const whole = text.slice(0, text.length - digits);
  const fraction = text.slice(text.length - digits).replace(/0+$/, "");
  const body = fraction ? `${whole}.${fraction}` : whole;
  return diff < 0n ? `-${body}` : body;
}

/** How far a failed rule is from passing, in the rule's own unit: "Over the limit by ₹2,00,000" for a maximum,
 * "Short of the limit by 0.06" for a minimum. Only for a FAIL on a rule that has a number for a limit and a number for a
 * value; null otherwise (a pass, a rule not checked, a yes-or-no or list rule, a missing value). It states the distance
 * and never says what to change. */
export function ruleGap(
  result: Pick<PolicyResultView, "rule_id" | "outcome" | "observed_text" | "threshold_text">,
): string | null {
  if (result.outcome !== "FAIL") return null;
  const unit = RULE_UNITS[result.rule_id];
  if (unit !== "paise" && unit !== "months" && unit !== "days" && unit !== "number" && unit !== "share") return null;
  const t = parseThreshold(result.threshold_text);
  if (!t || !NUMBER.test(t.arg)) return null;
  const maximum = t.op === "LTE" || t.op === "LT";
  const minimum = t.op === "GTE" || t.op === "GT";
  if (!maximum && !minimum) return null;
  const observed = result.observed_text.trim();
  const diff = maximum ? difference(observed, t.arg) : difference(t.arg, observed);
  if (diff === null || diff.startsWith("-") || /^0(\.0+)?$/.test(diff)) return null; // not actually over: show nothing
  let how: string | null;
  if (unit === "paise") how = DIGITS.test(diff) ? formatInr(diff).replace(/\.00$/, "") : null;
  else if (unit === "months") how = DIGITS.test(diff) ? plural(diff, "month", "months") : null;
  else if (unit === "days") how = DIGITS.test(diff) ? plural(diff, "day", "days") : null;
  else if (unit === "share") {
    const points = percent(diff)?.replace(/%$/, "") ?? null;
    how = points === null ? null : `${points} percentage ${points === "1" ? "point" : "points"}`;
  } else how = diff;
  return how === null ? null : `${maximum ? "Over" : "Short of"} the limit by ${how}`;
}

const MONTHS_OF: Record<string, string> = { "1": "April to June", "2": "July to September", "3": "October to December", "4": "January to March" };

/** A finding's sentence with basis points as percent and a quarter as its months. Any other sentence is unchanged. */
export function findingSentence(text: string): string {
  return text
    .replace(/(\d+) bp apart, tolerance (\d+) bp \((BANK_ABOVE_GST|BANK_BELOW_GST)\)/, (_, gap: string, limit: string, way: string) => `${Number(gap) / 100}% apart, and only ${Number(limit) / 100}% is allowed. The bank shows ${way === "BANK_ABOVE_GST" ? "more" : "less"} than the GST return`)
    .replace(/\bFY(\d{4})-(\d{2})-Q([1-4])\b/, (_, year: string, _next: string, q: string) => `${MONTHS_OF[q]} ${q === "4" ? Number(year) + 1 : year}`);
}
