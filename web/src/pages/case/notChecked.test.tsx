// A hard rule that could not be checked is not said to have failed: the banner, the objection count, the objection
// card and the red flags use the outcome in the policy results. Only failed, only not checked, and both.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { PolicyResultView } from "../../api/types";
import { bannerWord } from "./DecisionBanner";
import { ObjectionCount } from "./ObjectionCount";
import { objection } from "./objectionFixtures";
import { ObjectionLine } from "./parts";
import { redFlags } from "./RedFlags";
import type { Decision } from "../useDecision";

afterEach(cleanup);

const rule = (rule_id: string, outcome: "FAIL" | "UNKNOWN") =>
  ({ rule_id, rule_kind: "HARD", outcome, observed_text: "x", threshold_text: "y", ev_ids: [] }) as unknown as PolicyResultView;
const FAIL = rule("POL-FRD-001", "FAIL");
const UNK = rule("POL-BNC-001", "UNKNOWN");
const stored = (id: string) => objection({ text: `HARD policy rule ${id} did not pass.`, code: "CHK_POLICY_HARD_X" });

describe("the banner", () => {
  const line = (blocks: PolicyResultView[]) => bannerWord(true, { hardBlocks: blocks as unknown as Decision["hardBlocks"], blocked: true }, "AWAITING_APPROVAL").line;
  it("only failed", () => expect(line([FAIL])).toBe("A hard rule did not pass: Critical fraud flags."));
  it("only not checked", () => expect(line([UNK])).toBe("A hard rule could not be checked: Cheque bounces."));
  it("both", () => expect(line([FAIL, UNK])).toBe("1 hard rule did not pass: Critical fraud flags. 1 could not be checked: Cheque bounces."));
});

describe("an objection that quotes the rule", () => {
  const card = (id: string, rules: PolicyResultView[]) => {
    render(<ObjectionLine objection={stored(id)} onEvidence={vi.fn()} rules={rules} />);
    return document.querySelector(".objection-text")?.textContent;
  };
  it("only failed", () => expect(card("POL-FRD-001", [FAIL, UNK])).toBe("The hard rule “Critical fraud flags” did not pass."));
  it("only not checked", () => expect(card("POL-BNC-001", [UNK])).toBe("The hard rule “Cheque bounces” could not be checked."));
  it("both rules in one packet: each line has its own words", () => {
    expect(card("POL-BNC-001", [FAIL, UNK])).toBe("The hard rule “Cheque bounces” could not be checked.");
    cleanup();
    expect(card("POL-FRD-001", [FAIL, UNK])).toBe("The hard rule “Critical fraud flags” did not pass.");
  });
});

describe("the objection count lists the objections that block the loan", () => {
  const list = (rules: PolicyResultView[]) => {
    render(<ObjectionCount objections={[stored("POL-FRD-001"), stored("POL-BNC-001")]} onEvidence={vi.fn()} rules={rules} />);
    return document.body.textContent ?? "";
  };
  it("only failed", () => {
    const t = list([FAIL, rule("POL-BNC-001", "FAIL")]);
    expect(t).toContain("The hard rule “Cheque bounces” did not pass.");
    expect(t).not.toContain("could not be checked");
  });
  it("only not checked", () => {
    const t = list([rule("POL-FRD-001", "UNKNOWN"), UNK]);
    expect(t).toContain("The hard rule “Cheque bounces” could not be checked.");
    expect(t).not.toContain("did not pass");
  });
  it("both", () => {
    const t = list([FAIL, UNK]);
    expect(t).toContain("The hard rule “Critical fraud flags” did not pass.");
    expect(t).toContain("The hard rule “Cheque bounces” could not be checked.");
  });
});

describe("the red flags", () => {
  it("name a rule that could not be checked as 'Not checked', and say so in the objection too", () => {
    const flags = redFlags({ policy_results: [FAIL, UNK], objections: [objection({ text: "HARD policy rule POL-BNC-001 did not pass.", code: "OTHER_CODE" })], findings: [], documents: null });
    expect(flags.find((f) => f.key === "rule-POL-BNC-001")?.word).toBe("Not checked");
    expect(flags.find((f) => f.key === "rule-POL-FRD-001")?.word).toBe("Failed");
    expect(flags.find((f) => f.tier === 2)?.text).toBe("The hard rule “Cheque bounces” could not be checked.");
  });
});
