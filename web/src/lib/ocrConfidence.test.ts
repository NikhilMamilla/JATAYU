// T-UI-15: OCR confidence is shown as plain facts (CCR-001 Addendum D.2): no comparison with any cut-off.
import { describe, expect, it } from "vitest";

import { describeLowOcrConfidence, FLAGGED_PAGES_NOTE } from "./ocrConfidence";

const COMPARISON_WORDS = /threshold|below|above|under|over|less than|more than|exceed|cut-?off|minimum|limit|too low/i;

describe("OCR confidence wording (T-UI-15)", () => {
  it("states the two numbers as facts, with the neutral note", () => {
    expect(describeLowOcrConfidence({ pages_low: 2, min_confidence_pct: 74 })).toEqual([
      "Lowest page confidence: 74%",
      "Pages flagged for review: 2",
      "A page can also be flagged when its dates or balances do not add up, whatever its confidence.",
    ]);
  });

  it("gives the same wording when the lowest confidence is high but pages are still flagged", () => {
    const lines = describeLowOcrConfidence({ pages_low: 1, min_confidence_pct: 92 });
    expect(lines[0]).toBe("Lowest page confidence: 92%");
    expect(lines[1]).toBe("Pages flagged for review: 1");
    expect(lines[2]).toBe(FLAGGED_PAGES_NOTE);
  });

  it.each([
    { pages_low: 0, min_confidence_pct: 0 },
    { pages_low: 3, min_confidence_pct: 69 },
    { pages_low: 3, min_confidence_pct: 70 },
    { pages_low: 12, min_confidence_pct: 100 },
  ])("never uses comparison words (%j)", (params) => {
    for (const line of describeLowOcrConfidence(params)) {
      expect(line).not.toMatch(COMPARISON_WORDS);
    }
  });

  it.each([
    { pages_low: -1, min_confidence_pct: 74 },
    { pages_low: 1.5, min_confidence_pct: 74 },
    { pages_low: 2, min_confidence_pct: 101 },
    { pages_low: 2, min_confidence_pct: Number.NaN },
  ])("shows an impossible value as not available (%j)", (params) => {
    const lines = describeLowOcrConfidence(params);
    expect(lines.slice(0, 2).some((line) => line.endsWith("not available"))).toBe(true);
  });
});
