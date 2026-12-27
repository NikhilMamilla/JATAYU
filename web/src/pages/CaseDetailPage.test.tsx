// T-UI-34: after a stale refusal the reloaded packet also updates the page header's case version (W2-RS-03 browser
// run, Mon 7 Dec: the header said "version 4" while the packet and the binding values said 5).
import { describe, expect, it, vi } from "vitest";

import type { CaseDetail, ReviewPacket } from "../api/types";
import { ApiError } from "../errors";
import { type CaseDetailState, loadCase, missingParts, noPacketMessage, withFreshPacket } from "./CaseDetailPage";

const detail = { case_id: "CASE-C001", case_version: 4, status: "AWAITING_APPROVAL" } as unknown as CaseDetail;
const oldPacket = { case_id: "CASE-C001", case_version: 4, run_no: 1 } as unknown as ReviewPacket;
const fresh = { case_id: "CASE-C001", case_version: 5, run_no: 1 } as unknown as ReviewPacket;

describe("case detail page", () => {
  it("T-UI-34: a reloaded packet replaces the old one and the header version follows it", () => {
    const next = withFreshPacket({ kind: "ready", detail, packet: oldPacket }, fresh);
    expect(next.kind).toBe("ready");
    if (next.kind !== "ready") return;
    expect(next.packet).toBe(fresh);
    expect(next.detail.case_version).toBe(5);
    expect(next.detail.case_id).toBe("CASE-C001");
  });

  it("T-UI-34: nothing changes while the page is loading or shows an error", () => {
    const loading: CaseDetailState = { kind: "loading" };
    expect(withFreshPacket(loading, fresh)).toBe(loading);
  });
});

// T-UI-35: R-RS-04 (agreed Tue 8 Dec). With no review packet the server names what is missing; the page says it in
// words, and the decision panel (the only place Approve exists) is not rendered without a packet.
describe("no review packet", () => {
  const noPacket = (details: Record<string, string>) => new ApiError("E-API-008", 409, false, "req-1", details);

  it("T-UI-35: reads the missing parts the server names", () => {
    expect(missingParts(noPacket({ status: "AWAITING_APPROVAL", missing: "LOAN_PROPOSAL,CAM_VERSION" }))).toEqual([
      "LOAN_PROPOSAL",
      "CAM_VERSION",
    ]);
    expect(missingParts(noPacket({ status: "DRAFT" }))).toEqual([]);
  });

  it("T-UI-35: says why in words, for each reason", () => {
    const noLoan = "The agents could not work out a loan from these documents, so there is nothing to approve.";
    expect(noPacketMessage(["LOAN_PROPOSAL", "CAM_VERSION"])).toBe(noLoan);
    expect(noPacketMessage(["CAM_VERSION"])).toBe(noLoan);
    expect(noPacketMessage(["RUN"])).toMatch(/^No agent has worked on this case yet\./);
    expect(noPacketMessage([])).toBe("The agents have not finished this case yet.");
    expect(noPacketMessage(["LOAN_PROPOSAL"], "INTERRUPTED")).toMatch(/did not finish/); // not the fault of the documents
    expect(noPacketMessage(["RUN"], "RUNNING")).toMatch(/^The agents are working/);
    expect(noPacketMessage(["LOAN_PROPOSAL"], "NEEDS_DOCS")).toMatch(/bank statement is missing/);
    expect(noPacketMessage(["LOAN_PROPOSAL"], "NEEDS_DOCS", true)).toMatch(/It has been added since/);
    expect(noPacketMessage(["LOAN_PROPOSAL"], "NEEDS_DOCS", true, false)).toMatch(/no loan application that the agents could read/);
  });
});

it.each(["DRAFT", "NEEDS_DOCS"])("T-UI-186: a case in %s is not asked for a packet it cannot have", async (status) => {
  const getReview = vi.fn();
  const got = await loadCase({ getCase: vi.fn().mockResolvedValue({ status }), getReview } as unknown as Parameters<typeof loadCase>[0], "CASE-C001");
  expect(getReview).not.toHaveBeenCalled();
  expect(got.packet).toBeNull();
});
