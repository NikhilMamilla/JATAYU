// The list, the desk and the replay say why a case is blocked in one short line. A hard rule that could not be checked is
// never said to have failed there either (the banner, the memo and the objections are in case/notChecked.test.tsx).
import { describe, expect, it } from "vitest";

import { verdictOf } from "../pages/steps/replay";
import { packetOutcome } from "./outcome";

const FAIL = { rule_id: "POL-FRD-001", rule_kind: "HARD", outcome: "FAIL" };
const UNK = { rule_id: "POL-BNC-001", rule_kind: "HARD", outcome: "UNKNOWN" };
const packet = (policy_results: unknown[]) =>
  ({ policy_results, findings: [], objections: [], proposal: { risk_grade: "E", binding_constraint: "REQUESTED" }, blocking: { blocked: true, open_hard: 1, open_overridable: 0 } }) as never;
const detail = { status: "AWAITING_APPROVAL" } as never;

describe("why a case is blocked, in one line", () => {
  it("only failed", () => {
    expect(packetOutcome(packet([FAIL])).why).toBe("A hard rule did not pass: Critical fraud flags.");
    expect(verdictOf(detail, packet([FAIL])).words).toBe("Cannot approve: a hard rule did not pass");
  });
  it("only not checked", () => {
    expect(packetOutcome(packet([UNK])).why).toBe("A hard rule could not be checked: Cheque bounces.");
    expect(verdictOf(detail, packet([UNK])).words).toBe("Cannot approve: a hard rule could not be checked");
  });
  it("both: the short line names the one that failed, the replay counts each kind", () => {
    expect(packetOutcome(packet([UNK, FAIL])).why).toBe("A hard rule did not pass: Critical fraud flags.");
    expect(verdictOf(detail, packet([UNK, FAIL])).words).toBe("Cannot approve: 1 hard rule did not pass. 1 could not be checked");
  });
});
