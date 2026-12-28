// A hard rule that failed "did not pass". A hard rule that could not be checked (outcome UNKNOWN) "could not be
// checked". Three cases for every place: only failed, only not checked, and both.
import { describe, expect, it } from "vitest";

import { hardStopClause, hardStopSentence } from "./ruleOutcome";
import { objectionSentence } from "./words";

const failed = { rule_id: "POL-FRD-001", outcome: "FAIL" } as const;
const unchecked = { rule_id: "POL-BNC-001", outcome: "UNKNOWN" } as const;
const text = "HARD policy rule POL-BNC-001 did not pass.";

describe("hardStopSentence", () => {
  it("only failed: did not pass", () => {
    expect(hardStopSentence([failed])).toBe("A hard rule did not pass: Critical fraud flags.");
    expect(hardStopSentence([failed, { ...failed, rule_id: "POL-GST-001" }])).toMatch(/^2 hard rules did not pass: Critical fraud flags, /);
  });
  it("only not checked: could not be checked, never did not pass", () => {
    expect(hardStopSentence([unchecked])).toBe("A hard rule could not be checked: Cheque bounces.");
    expect(hardStopSentence([unchecked, unchecked])).toBe("2 hard rules could not be checked: Cheque bounces, Cheque bounces.");
    expect(hardStopSentence([unchecked])).not.toContain("did not pass");
  });
  it("both: each kind with its own count and names", () => {
    expect(hardStopSentence([failed, unchecked])).toBe("1 hard rule did not pass: Critical fraud flags. 1 could not be checked: Cheque bounces.");
    expect(hardStopSentence([unchecked, failed])).toBe("1 hard rule did not pass: Critical fraud flags. 1 could not be checked: Cheque bounces.");
  });
  it("without names, for a short line", () => {
    expect(hardStopSentence([failed], false)).toBe("A hard rule did not pass.");
    expect(hardStopSentence([unchecked], false)).toBe("A hard rule could not be checked.");
    expect(hardStopSentence([failed, unchecked], false)).toBe("1 hard rule did not pass. 1 could not be checked.");
  });
  it("a clause starts with a small letter", () => {
    expect(hardStopClause([unchecked])).toBe("a hard rule could not be checked: Cheque bounces.");
  });
});

describe("objectionSentence with the policy results", () => {
  it("a rule that failed: did not pass", () => {
    expect(objectionSentence(text, [{ rule_id: "POL-BNC-001", outcome: "FAIL" }])).toBe("The hard rule “Cheque bounces” did not pass.");
  });
  it("a rule that could not be checked: could not be checked", () => {
    expect(objectionSentence(text, [{ rule_id: "POL-BNC-001", outcome: "UNKNOWN" }])).toBe("The hard rule “Cheque bounces” could not be checked.");
  });
  it("only that rule's own outcome counts", () => {
    const rules = [{ rule_id: "POL-FRD-001", outcome: "UNKNOWN" }, { rule_id: "POL-BNC-001", outcome: "FAIL" }];
    expect(objectionSentence(text, rules)).toBe("The hard rule “Cheque bounces” did not pass.");
  });
  it("without the results, or with no result for the rule, the stored words stay", () => {
    expect(objectionSentence(text)).toBe("The hard rule “Cheque bounces” did not pass.");
    expect(objectionSentence(text, [])).toBe("The hard rule “Cheque bounces” did not pass.");
  });
});
