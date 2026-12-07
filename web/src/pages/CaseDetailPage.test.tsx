// T-UI-34: after a stale refusal the reloaded packet also updates the page header's case version (W2-RS-03 browser
// run, Mon 7 Dec: the header said "version 4" while the packet and the binding values said 5).
import { describe, expect, it } from "vitest";

import type { CaseDetail, ReviewPacket } from "../api/types";
import { type CaseDetailState, withFreshPacket } from "./CaseDetailPage";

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
