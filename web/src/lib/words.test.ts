// T-UI-110..121: plain words for rules and objections (UI guide v2, page 19) and rule values in plain words.
import { describe, expect, it } from "vitest";

import type { PolicyResultView } from "../api/types";
import { checkWords, objectionSentence, ruleValue, ruleWords } from "./words";

// Page 19, word for word. The 15 rule ids are those of config/policy/lending_policy_v1.yaml.
const RULES: [string, string][] = [
  ["POL-AMT-001", "Loan amount"],
  ["POL-TEN-001", "Tenure"],
  ["POL-DSCR-001", "Cover after the loan"],
  ["POL-BNC-001", "Cheque bounces"],
  ["POL-KYC-001", "PAN and name match"],
  ["POL-UDY-001", "Udyam registration valid"],
  ["POL-SEC-001", "Business type allowed"],
  ["POL-RSK-001", "Risk grade available"],
  ["POL-FRD-001", "Critical fraud flags"],
  ["POL-VIN-001", "Years in business"],
  ["POL-BUR-001", "Credit score"],
  ["POL-BUR-002", "Credit report is recent"],
  ["POL-REC-001", "GST matches the bank"],
  ["POL-CSH-001", "Cash share of deposits"],
  ["POL-CON-001", "Largest single payer"],
];

// Page 19, word for word. The 13 codes are the CHK codes of saakshya/contracts/codes.py.
const CHECKS: [string, string][] = [
  ["CHK_POLICY_HARD", "A hard policy rule did not pass"],
  ["CHK_AGENT_FAILED", "Part of the analysis is missing"],
  ["CHK_AGENT_INCONCLUSIVE", "A required figure could not be concluded"],
  ["CHK_CRITICAL_FINDING", "A critical finding needs your attention"],
  ["CHK_SCAN_SIGNAL", "The file scan found something unusual"],
  ["CHK_GST_MISSING", "GST data is missing"],
  ["CHK_MISSING_MONTHS", "A figure covers only part of the period"],
  ["CHK_STALE_BUREAU", "The credit report is too old"],
  ["CHK_NEAR_LIMIT", "A hard rule passed, close to its limit"],
  ["CHK_CONTRADICTION", "Two records disagree"],
  ["CHK_BINDING_NOT_REQUESTED", "The loan is limited by a rule, not the request"],
  ["CHK_FALLBACK_USED", "A step used its backup method"],
  ["CHK_CAM_INSUFFICIENT_EVIDENCE", "A memo sentence had no source"],
];

function result(rule_id: string, observed_text: string, threshold_text: string): PolicyResultView {
  return { rule_id, observed_text, threshold_text, outcome: "PASS", rule_kind: "HARD", ev_ids: [] };
}

describe("ruleWords and checkWords", () => {
  it.each(RULES)("T-UI-110: %s says %s", (id, words) => {
    expect(ruleWords(id)).toBe(words);
  });

  it.each(CHECKS)("T-UI-111: %s says %s", (code, words) => {
    expect(checkWords(code)).toBe(words);
  });

  it("T-UI-112: an unknown id or code comes back as itself, never as an empty string", () => {
    expect(ruleWords("POL-NEW-009")).toBe("POL-NEW-009");
    expect(checkWords("CHK_SOMETHING_NEW")).toBe("CHK_SOMETHING_NEW");
    expect(ruleWords("")).not.toBe("");
    expect(checkWords("")).not.toBe("");
  });
});

describe("ruleValue", () => {
  it("T-UI-113: money in whole rupees, Indian grouping", () => {
    expect(ruleValue(result("POL-AMT-001", "200000000", "LTE 500000000"))).toEqual({
      value: "₹20,00,000",
      limit: "₹50,00,000 or less",
    });
    expect(ruleValue(result("POL-AMT-001", "200000050", "LTE 500000000")).value).toBe("₹20,00,000.50");
  });

  it("T-UI-114: months and days carry their unit", () => {
    expect(ruleValue(result("POL-TEN-001", "36", "LTE 60"))).toEqual({ value: "36 months", limit: "60 months or less" });
    expect(ruleValue(result("POL-VIN-001", "1", "GTE 24"))).toEqual({ value: "1 month", limit: "24 months or more" });
    expect(ruleValue(result("POL-BUR-002", "30", "LTE 90"))).toEqual({ value: "30 days", limit: "90 days or less" });
  });

  it("T-UI-115: plain numbers and counts", () => {
    expect(ruleValue(result("POL-DSCR-001", "1.32", "GTE 1.25"))).toEqual({ value: "1.32", limit: "1.25 or more" });
    expect(ruleValue(result("POL-FRD-001", "1", "EQ 0"))).toEqual({ value: "1", limit: "0" });
    expect(ruleValue(result("POL-BNC-001", "0", "LTE 3"))).toEqual({ value: "0", limit: "3 or less" });
    expect(ruleValue(result("POL-BUR-001", "720", "GTE 650"))).toEqual({ value: "720", limit: "650 or more" });
  });

  it("T-UI-116: shares are percentages, worked out on the digits, not in floating point", () => {
    expect(ruleValue(result("POL-CON-001", "0.18", "LTE 0.50"))).toEqual({ value: "18%", limit: "50% or less" });
    expect(ruleValue(result("POL-CSH-001", "0.255", "LTE 0.40"))).toEqual({ value: "25.5%", limit: "40% or less" });
    expect(ruleValue(result("POL-CSH-001", "1", "LTE 0.40")).value).toBe("100%");
    expect(ruleValue(result("POL-CSH-001", "0.07", "LTE 0.40")).value).toBe("7%");
  });

  it("T-UI-117: yes-or-no rules read as the words say; GST matches the bank turns the mismatch fact round", () => {
    expect(ruleValue(result("POL-KYC-001", "true", "IS_TRUE"))).toEqual({ value: "Yes", limit: "Yes" });
    expect(ruleValue(result("POL-UDY-001", "false", "IS_TRUE"))).toEqual({ value: "No", limit: "Yes" });
    expect(ruleValue(result("POL-REC-001", "true", "IS_FALSE"))).toEqual({ value: "No", limit: "Yes" });
    expect(ruleValue(result("POL-REC-001", "false", "IS_FALSE"))).toEqual({ value: "Yes", limit: "Yes" });
  });

  it("T-UI-118: the sector rule names the excluded business types in plain words", () => {
    expect(
      ruleValue(result("POL-SEC-001", "TEXTILES", "NOT_IN [ARMS, CRYPTO, GAMBLING, SPECULATIVE_TRADING]")),
    ).toEqual({ value: "Textiles", limit: "Not arms, crypto, gambling or speculative trading" });
  });

  it("T-UI-119: a fact the server could not get shows a dash; one it could not read shows the server's text", () => {
    expect(ruleValue(result("POL-CON-001", "unknown", "LTE 0.50"))).toEqual({ value: "—", limit: "50% or less" });
    expect(ruleValue(result("POL-DSCR-001", "invalid", "GTE 1.25")).value).toBe("invalid");
    expect(ruleValue(result("POL-DSCR-001", "", "GTE 1.25")).value).toBe("—");
  });

  it("T-UI-120: text it cannot turn into words is shown as the server sent it", () => {
    expect(ruleValue(result("POL-FRD-001", "1 critical finding", "0"))).toEqual({ value: "1 critical finding", limit: "0" });
    expect(ruleValue(result("POL-AMT-001", "12.5", "LTE lots")).value).toBe("12.5");
    expect(ruleValue(result("POL-AMT-001", "12.5", "LTE lots")).limit).toBe("LTE lots");
    expect(ruleValue(result("POL-TEN-001", "36", "BETWEEN [12, 60]")).limit).toBe("12 to 60 months");
    expect(ruleValue(result("POL-TEN-001", "36", "SOMETHING 60")).limit).toBe("SOMETHING 60");
  });

  it("T-UI-121: the older symbol form and an unknown rule still read in plain words", () => {
    expect(ruleValue(result("POL-DSCR-001", "1.62", ">= 1.25")).limit).toBe("1.25 or more");
    expect(ruleValue(result("POL-BNC-001", "0", "<= 3")).limit).toBe("3 or less");
    expect(ruleValue(result("POL-NEW-009", "5", "GT 3"))).toEqual({ value: "5", limit: "more than 3" });
    expect(ruleValue(result("POL-NEW-009", "true", "IS_FALSE"))).toEqual({ value: "Yes", limit: "No" });
  });
});

describe("objections about papers", () => {
  it("T-UI-184: shows the officer words, never a finding code", () => {
    expect(objectionSentence("A document scan found HIDDEN_TEXT; an officer must review the document before approval.")).toBe(
      "The file check found text that a reader can't see. Look at the document, then write what you found.",
    );
    expect(objectionSentence("Finding KYC_IDENTITY_MISMATCH contradicts a document or another figure.")).toBe("Two records disagree: the identity papers do not match.");
    for (const code of ["HIDDEN_TEXT", "TAMPER_METADATA", "ACTIVE_CONTENT", "INJECTION_PHRASE"])
      expect(objectionSentence(`A document scan found ${code}; an officer must review the document before approval.`)).not.toContain(code);
    expect(objectionSentence("Finding SOMETHING_NEW contradicts a document or another figure.")).toContain("SOMETHING_NEW"); // unknown stays as it is
  });
});
