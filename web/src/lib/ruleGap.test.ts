// K5: how far a failed rule is from passing. Only for a FAIL on a numeric limit with a stored value; exact on digits.
import { describe, expect, it } from "vitest";

import { ruleGap } from "./words";

const fail = (rule_id: string, observed_text: string, threshold_text: string, outcome: "FAIL" | "PASS" | "UNKNOWN" = "FAIL") => ({
  rule_id,
  outcome,
  observed_text,
  threshold_text,
});

describe("ruleGap", () => {
  it("a maximum rule says how far over the limit", () => {
    expect(ruleGap(fail("POL-AMT-001", "600000000", "LTE 500000000"))).toBe("Over the limit by ₹10,00,000");
    expect(ruleGap(fail("POL-TEN-001", "72", "LTE 60"))).toBe("Over the limit by 12 months");
    expect(ruleGap(fail("POL-BUR-002", "120", "LTE 90"))).toBe("Over the limit by 30 days");
    expect(ruleGap(fail("POL-BNC-001", "5", "LTE 3"))).toBe("Over the limit by 2");
  });

  it("a minimum rule says how far short of the limit", () => {
    expect(ruleGap(fail("POL-DSCR-001", "1.19", "GTE 1.25"))).toBe("Short of the limit by 0.06");
    expect(ruleGap(fail("POL-DSCR-001", "1.19", ">= 1.25"))).toBe("Short of the limit by 0.06");
    expect(ruleGap(fail("POL-VIN-001", "20", "GTE 24"))).toBe("Short of the limit by 4 months");
    expect(ruleGap(fail("POL-BUR-001", "600", "GTE 650"))).toBe("Short of the limit by 50");
  });

  it("a share is a gap in percentage points, and one point is singular", () => {
    expect(ruleGap(fail("POL-CSH-001", "0.45", "LTE 0.40"))).toBe("Over the limit by 5 percentage points");
    expect(ruleGap(fail("POL-CSH-001", "0.41", "LTE 0.40"))).toBe("Over the limit by 1 percentage point");
    expect(ruleGap(fail("POL-CON-001", "0.625", "LTE 0.5"))).toBe("Over the limit by 12.5 percentage points");
  });

  it("is exact: no rounding and no floating point", () => {
    expect(ruleGap(fail("POL-DSCR-001", "1.0000000001", "GTE 1.25"))).toBe("Short of the limit by 0.2499999999");
    expect(ruleGap(fail("POL-DSCR-001", "-0.4", "GTE 1.25"))).toBe("Short of the limit by 1.65");
    expect(ruleGap(fail("POL-AMT-001", "500000001", "LTE 500000000"))).toBe("Over the limit by ₹0.01");
  });

  it("shows nothing when a figure is missing or is not a number", () => {
    for (const observed of ["unknown", "", "  ", "invalid", "True", "abc", "1,5"]) {
      expect(ruleGap(fail("POL-DSCR-001", observed, "GTE 1.25")), observed).toBeNull();
    }
    expect(ruleGap(fail("POL-DSCR-001", "1.19", ""))).toBeNull(); // no limit
    expect(ruleGap(fail("POL-DSCR-001", "1.19", "GTE abc"))).toBeNull();
  });

  it("shows nothing for a rule that passed or was not checked", () => {
    expect(ruleGap(fail("POL-DSCR-001", "1.19", "GTE 1.25", "PASS"))).toBeNull();
    expect(ruleGap(fail("POL-DSCR-001", "1.19", "GTE 1.25", "UNKNOWN"))).toBeNull();
  });

  it("shows nothing for a rule without a number to measure", () => {
    expect(ruleGap(fail("POL-KYC-001", "false", "IS_TRUE"))).toBeNull();
    expect(ruleGap(fail("POL-REC-001", "True", "IS_FALSE"))).toBeNull();
    expect(ruleGap(fail("POL-SEC-001", "CRYPTO", "NOT_IN [ARMS, CRYPTO]"))).toBeNull();
    expect(ruleGap(fail("POL-FRD-001", "1", "EQ 0"))).toBeNull();
  });

  it("shows nothing when the figure is not past the limit, whatever the outcome says", () => {
    expect(ruleGap(fail("POL-DSCR-001", "1.25", "GTE 1.25"))).toBeNull();
    expect(ruleGap(fail("POL-TEN-001", "60", "LTE 60"))).toBeNull();
    expect(ruleGap(fail("POL-TEN-001", "36", "LTE 60"))).toBeNull();
  });

  it("only states the distance: no advice and no word about paying money out", () => {
    const words = [
      ruleGap(fail("POL-AMT-001", "600000000", "LTE 500000000")),
      ruleGap(fail("POL-DSCR-001", "1.19", "GTE 1.25")),
      ruleGap(fail("POL-CSH-001", "0.45", "LTE 0.40")),
    ].join(" ");
    expect(words).not.toMatch(/should|reduce|increase|lower|raise|change|try|must|pay|disburs/i);
  });
});
