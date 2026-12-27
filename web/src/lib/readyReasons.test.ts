// T-UI-183: an Approve sentence is offered only when the packet shows that it is true. Synthetic data.
import { describe, expect, it } from "vitest";

import type { ObjectionView, ReviewPacket } from "../api/types";
import { readyReasons } from "./readyReasons";

const rule = (rule_id: string, outcome = "PASS", observed_text = "true", threshold_text = "== true") => ({ rule_id, rule_kind: "HARD", outcome, observed_text, threshold_text, ev_ids: [] });
const cover = (observed: string, outcome = "PASS") => rule("POL-DSCR-001", outcome, observed, ">= 1.25");
const packet = (over: object = {}) => ({ findings: [], two_papers: null, policy_results: [cover("1.4431"), rule("POL-KYC-001"), rule("POL-REC-001")], ...over }) as unknown as ReviewPacket;
const objection = (over: object = {}) => ({ code: "CHK_NEAR_LIMIT", severity: "MEDIUM", status: "CLEARED", answer_text: "A contract was shown.", ...over }) as unknown as ObjectionView;
const RULES = "All hard rules passed and income covers the payment.";
const MATCH = "The papers match and no serious flag was found.";
const ANSWERED = "Open points were checked and answered with proof.";
const COVER = "Cover after this loan is above the minimum.";
const approve = (p = packet(), o: ObjectionView[] = [], can = true) => readyReasons(p, o, can).find((g) => g.label === "Approve")?.reasons.map(([, sentence]) => sentence) ?? [];

describe("ready reasons", () => {
  it("a clean case gets the sentences that are true, and nothing about answers", () => {
    expect(approve()).toEqual([RULES, MATCH, COVER]);
    expect(approve(packet(), [objection()])).toEqual([RULES, MATCH, ANSWERED, COVER]);
  });
  it("two payers with a similar name say nothing about the papers", () => {
    expect(approve(packet({ findings: [{ code: "POSSIBLE_SAME_PARTY", severity: "LOW" }] }))).toContain(MATCH);
    expect(approve(packet({ findings: undefined }))).not.toContain(MATCH); // no list of findings proves nothing
  });
  it("a case that cannot be approved gets none, and keeps Reject and Send back", () => {
    expect(approve(packet(), [], false)).toEqual([]);
    expect(readyReasons(packet(), [], false).map((g) => [g.label, g.reasons.length])).toEqual([["Reject", 5], ["Send back", 4]]);
  });
  it.each([
    ["a serious flag", packet({ findings: [{ code: "WINDOW_DRESSING", severity: "HIGH" }] }), []],
    ["papers that differ, even when it is not serious", packet({ findings: [{ code: "GST_BANK_MISMATCH", severity: "LOW" }] }), []],
    ["two papers of one kind", packet({ two_papers: "Two KYC records are here." }), []],
    ["an answered contradiction", packet(), [objection({ code: "CHK_CONTRADICTION" })]],
    ["a GST check that was not made", packet({ policy_results: [cover("1.4431"), rule("POL-KYC-001"), rule("POL-REC-001", "UNKNOWN")] }), []],
  ])("never says that the papers match with %s", (_why, p, objections) => {
    expect(approve(p, objections)).not.toContain(MATCH);
    expect(approve(p, objections)).toContain(RULES);
  });
  it("a cover on the limit passes, but is not above it", () => {
    expect(approve(packet({ policy_results: [cover("1.25")] }))).toEqual([RULES]);
    expect(approve(packet({ policy_results: [] }))).toEqual([]);
  });
  it("an open point is not an answered one", () => {
    expect(approve(packet(), [objection(), objection({ status: "OPEN", answer_text: null })])).not.toContain(ANSWERED);
  });
});
