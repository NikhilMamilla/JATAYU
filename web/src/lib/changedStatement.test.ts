// A changed bank statement blocks the loan with every rule passed: no screen may say that a rule failed.
import { describe, expect, it } from "vitest";

import type { ReviewPacket } from "../api/types";
import { packetOutcome } from "./outcome";
import { checkWords } from "./words";

const packet = {
  policy_results: [{ rule_id: "POL-DSCR-001", rule_kind: "HARD", outcome: "PASS" }],
  findings: [{ code: "BALANCE_BREAK", agent: "intake", severity: "HIGH" }],
  objections: [{ code: "CHK_CONTRADICTION", blocker_class: "HARD", status: "OPEN" }],
  proposal: { risk_grade: "A" },
  blocking: { blocked: true, open_objections: 1, open_hard: 1 },
} as unknown as ReviewPacket;

describe("a changed bank statement", () => {
  it("is the reason in the case list", () => {
    expect(packetOutcome(packet)).toMatchObject({ word: "Blocked", why: "A row of the bank statement does not add up." });
  });

  it("has words of its own, only when it blocks", () => {
    expect(checkWords("CHK_CONTRADICTION", "HARD")).toBe("A row of the bank statement does not add up");
    expect(checkWords("CHK_CONTRADICTION", "OVERRIDABLE")).toBe("Two records disagree");
  });
});
