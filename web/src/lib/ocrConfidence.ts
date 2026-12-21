// Wording for the LOW_OCR_CONFIDENCE finding's params (`pages_low`, `min_confidence_pct`; contracts findings.py).
// CCR-001 Addendum D.2 (decided Fri 4 Dec 2026): a page flagged by the date or balance check is counted in `pages_low`
// even when its OCR confidence is high, so `min_confidence_pct` can be 70 or more. The numbers are therefore shown as
// plain facts, never compared with a cut-off. Not used on a screen yet: no API answer carries these params today (the
// upload answer has no page confidence; docs/architecture/web/web_design.md section 10).

export type LowOcrConfidenceParams = {
  pages_low: number;
  min_confidence_pct: number;
};

export const FLAGGED_PAGES_NOTE =
  "A page can also be flagged when its dates or balances do not add up, whatever its confidence.";

function wholeNumberText(value: number, suffix = ""): string {
  return Number.isSafeInteger(value) && value >= 0 ? `${value}${suffix}` : "not available";
}

/** The lines shown for one document's LOW_OCR_CONFIDENCE finding: two facts and one neutral note. */
export function describeLowOcrConfidence(params: LowOcrConfidenceParams): string[] {
  const pct = Number.isSafeInteger(params.min_confidence_pct) && params.min_confidence_pct <= 100;
  return [
    `Lowest page confidence: ${pct ? wholeNumberText(params.min_confidence_pct, "%") : "not available"}`,
    `Pages flagged for review: ${wholeNumberText(params.pages_low)}`,
    FLAGGED_PAGES_NOTE,
  ];
}
