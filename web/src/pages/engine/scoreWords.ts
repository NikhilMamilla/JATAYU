// Plain words for the scorecard: factor names, caps, and each band in the unit of its figure. A band is shown with the
// limits the server sent; nothing is scored here.
import type { EngineBand } from "../../api/types";
import { rupeesText } from "../case/MoneyCircle";

const FACTORS: Record<string, string> = {
  BUREAU_SCORE_F: "Credit score",
  DPD30_12M_F: "Late payments, last year",
  DPD90_24M_F: "Long delays, two years",
  UTILISATION_F: "Credit limit in use",
  ENQUIRIES_F: "Recent loan enquiries",
  VINTAGE_F: "Years in business",
  ABB_F: "Average bank balance",
  BOUNCE_F: "Cheque bounces",
  CASH_SHARE_F: "Cash deposits",
  DSCR_F: "Cash against debt",
  BANK_GST_F: "Bank against GST",
  MONTHS_COVERED_F: "Months of bank rows",
};

export const CAPS: Record<string, string> = {
  CAP_CRITICAL_FRAUD: "a critical fraud flag",
  CAP_HIGH_FRAUD: "a serious fraud flag",
  CAP_KYC_MISMATCH: "a KYC mismatch",
};

/** The card for new businesses uses the same factors with a TF_ in front. */
export function factorWords(code: string): string {
  return FACTORS[code.replace(/^TF_/, "")] ?? code;
}

type Unit = "count" | "share" | "money" | "months" | "ratio" | "score";
const UNITS: Record<string, Unit> = {
  BUREAU_SCORE_F: "score",
  DPD30_12M_F: "count",
  DPD90_24M_F: "count",
  UTILISATION_F: "share",
  ENQUIRIES_F: "count",
  VINTAGE_F: "months",
  ABB_F: "money",
  BOUNCE_F: "count",
  CASH_SHARE_F: "share",
  DSCR_F: "ratio",
  BANK_GST_F: "ratio",
  MONTHS_COVERED_F: "months",
};

function limit(text: string, unit: Unit | undefined): string {
  if (!/^\d+(\.\d+)?$/.test(text)) return text;
  if (unit === "money") return rupeesText(text);
  if (unit === "share" && /^\d+00$/.test(text)) return `${text.slice(0, -2)}%`;
  if (unit === "months") return `${text} months`;
  if (unit === "ratio") return `${text}×`;
  return text;
}

/** Bands run from `from` up to, but not including, `to`. Whole counts are shown as counts ("1 to 2"). */
export function bandWords(factor: string, band: EngineBand): string {
  const unit = UNITS[factor.replace(/^TF_/, "")];
  const from = band.from_text ?? null;
  const to = band.to_text ?? null;
  if (unit === "count" && (from === null || /^\d+$/.test(from)) && (to === null || /^\d+$/.test(to))) {
    const low = Number(from ?? 0);
    if (to === null) return `${low} or more`;
    const high = Number(to) - 1;
    return low === high ? (low === 0 ? "none" : `${low}`) : `${low} to ${high}`;
  }
  if (from === null) return to === null ? "any" : `under ${limit(to, unit)}`;
  if (to === null) return `${limit(from, unit)} or more`;
  return `${limit(from, unit)} to under ${limit(to, unit)}`;
}
