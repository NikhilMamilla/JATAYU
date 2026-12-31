// What the Fraud step says when a money circle could not be looked for, or not to the end. Synthetic data.
import { describe, expect, it } from "vitest";

import type { CaseDetail, ReviewPacket, WorkflowView } from "../../api/types";
import { briefOf } from "./brief";

const EV = "ev:112660:T:p001:r005";
const workflow = { documents: [], steps: [], metrics: [], messages: [] } as unknown as WorkflowView;
const detail = {} as CaseDetail;

function found(...findings: { code: string; ev_ids?: string[] }[]): string {
  const packet = {
    findings: findings.map((f) => ({ agent: "fraud", severity: "MEDIUM", ev_ids: [], ...f })),
  } as unknown as ReviewPacket;
  return briefOf("fraud", { workflow, packet, detail })?.found ?? "";
}

describe("the Fraud step without a circle", () => {
  it("with one account it says that circles could not be checked", () => {
    const text = found({ code: "MULTIHOP_NOT_ASSESSABLE" });
    expect(text).toContain("could not check");
    expect(text).toContain("one account holder");
  });

  it("with one account and a pair of payments it asks for both statements, and still says could not check", () => {
    const text = found({ code: "MULTIHOP_NOT_ASSESSABLE", ev_ids: [EV] });
    expect(text).toContain("could not check");
    expect(text).toContain("Ask for the bank statements of both companies.");
  });

  it("when the search stopped at its limit it does not blame a single account", () => {
    const text = found({ code: "CYCLE_SEARCH_TRUNCATED" });
    expect(text).toContain("could not check");
    expect(text).not.toContain("one account");
  });

  it("after a full search it adds nothing", () => {
    expect(found()).not.toContain("check");
  });
});
