// The memo is written once, before the officer answers or decides. Its line "Still open" must not outlive the answer.
import { describe, expect, it } from "vitest";

import type { ObjectionView } from "../api/types";
import { memoLine, saysMore } from "./memoLine";

const LINE = "Still open for the officer: records disagree.";
const objection = (over: Partial<ObjectionView> = {}) =>
  ({ objection_id: "O1", code: "CHK_CONTRADICTION", blocker_class: "OVERRIDABLE", status: "OPEN", answer_text: null, ev_ids: [], text: "", ...over }) as ObjectionView;
const answered = objection({ status: "CLEARED", answer_text: "The seller sent a letter." });

describe("a memo line about an objection", () => {
  it("stays as written while the case waits and the objection is open", () => {
    expect(memoLine(LINE, [objection()], "AWAITING_APPROVAL")).toBe(LINE);
    expect(memoLine(LINE, [answered, objection({ objection_id: "O2" })], "AWAITING_APPROVAL")).toBe(LINE);
  });
  it("says answered once every objection of this kind is answered, also after the approval", () => {
    for (const status of ["AWAITING_APPROVAL", "APPROVED", "REJECTED"] as const)
      expect(memoLine(LINE, [answered, objection({ code: "CHK_SCAN_SIGNAL" })], status)).toBe("Answered in writing by the officer: records disagree.");
  });
  it("says that it was not answered when the case was rejected or sent back", () => {
    expect(memoLine(LINE, [objection()], "REJECTED")).toBe("Not answered when the case was rejected: records disagree.");
    expect(memoLine(LINE, [objection()], "SENT_BACK")).toBe("Not answered when the case was sent back: records disagree.");
  });
  it("keeps a changed statement apart from records that disagree", () => {
    const line = "Still open for the officer: a row of the bank statement does not add up, so the statement can't be trusted.";
    expect(memoLine(line, [answered, objection({ blocker_class: "HARD" })], "AWAITING_APPROVAL")).toBe(line);
    expect(memoLine(LINE, [answered, objection({ blocker_class: "HARD" })], "AWAITING_APPROVAL")).toContain("Answered in writing");
  });
  it("never claims an answer it can't see, and never says still open on a decided case", () => {
    const other = "Still open for the officer: something new.";
    expect(memoLine(other, [objection(), answered], "AWAITING_APPROVAL")).toBe(other);
    expect(memoLine(other, [], "AWAITING_APPROVAL")).toBe(other);
    expect(memoLine(other, [], "APPROVED")).toBe("Raised before the case was approved: something new.");
    expect(memoLine(LINE, [objection({ status: "CLEARED" })], "AWAITING_APPROVAL")).toBe("No longer open: records disagree.");
  });
  it("leaves every other line alone", () => {
    expect(memoLine("The risk grade is A.", [], "APPROVED")).toBe("The risk grade is A.");
    expect(saysMore([LINE], [answered], "APPROVED")).toBe(true);
    expect(saysMore([LINE], [objection()], "AWAITING_APPROVAL")).toBe(false);
  });
});
