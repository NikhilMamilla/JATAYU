// T-UI-163..166: the Memo tab (UI guide v2, page 17): grouped by section in plain words, serif, one source chip per
// sentence. R10: deleted sentences stay visible as deleted. The sentence text stays exact inside ul.list li.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { CamSentenceView, CaseDetail, ReviewPacket } from "../../api/types";
import { MemoTab, sectionWords } from "./MemoTab";

function sentence(sentence_id: string, section: string, text: string, ev_ids: string[] = [], over: Partial<CamSentenceView> = {}) {
  return { sentence_id, section, text, ev_ids, claim_ids: [], status: "OK", ...over } as CamSentenceView;
}

const SENTENCES = [
  sentence("S1", "applicant", "The applicant requested ₹20,00,000.00 over 36 months.", ["ev:A1:F:p001:r001"]),
  sentence("S2", "fraud", "The check CIRCULAR_TRADING raised a flag covering 6 transactions, listed in the evidence.", [
    "ev:2DE144:T:p001:r001",
    "ev:2DE144:T:p001:r002",
  ]),
  sentence("S3", "applicant", "The business is registered under Udyam.", []),
  sentence("S4", "cash_flow", "Circular trading was ruled out.", [], { status: "DELETED_INSUFFICIENT_EVIDENCE" }),
];

function show(over: Partial<ReviewPacket["cam"]> = {}, onEvidence = vi.fn()) {
  const packet = { cam: { sentences: SENTENCES, limitations: [], deleted_count: 0, ...over } } as unknown as ReviewPacket;
  const view = render(<MemoTab packet={packet} detail={{} as CaseDetail} onEvidence={onEvidence} />);
  return { ...view, onEvidence };
}

describe("MemoTab", () => {
  it("T-UI-163: sections in plain words, in the order they first appear; never the raw section key", () => {
    const { container } = show();
    expect(Array.from(container.querySelectorAll(".memo-section h3")).map((h) => h.textContent)).toEqual([
      "Applicant",
      "Fraud checks",
      "Cash flow",
    ]);
    expect(container.textContent).not.toContain("cash_flow");
    expect(sectionWords("credit_risk")).toBe("Credit risk");
    expect(sectionWords("missing")).toBe("Missing information");
    expect(sectionWords("new_section_kind")).toBe("New section kind");
  });

  it("T-UI-164: every sentence keeps its exact text in ul.list li, with one source chip; none cited says so", async () => {
    const { container, onEvidence } = show();
    const items = Array.from(container.querySelectorAll(".memo ul.list li"));
    expect(items).toHaveLength(4);
    const applicant = container.querySelector(".memo-section") as HTMLElement;
    const first = within(applicant).getAllByRole("listitem")[0] as HTMLElement;
    expect(first.querySelector(".memo-text")?.textContent).toBe("The applicant requested ₹20,00,000.00 over 36 months.");
    expect(first.querySelectorAll("button.sourcechip")).toHaveLength(1);
    const fraud = screen.getByText(/raised a flag covering 6 transactions/).closest("li") as HTMLElement;
    expect(fraud.querySelectorAll("button.sourcechip")).toHaveLength(1);
    await userEvent.click(within(fraud).getByRole("button", { name: "2 transactions" }));
    expect(onEvidence).toHaveBeenCalledWith(["ev:2DE144:T:p001:r001", "ev:2DE144:T:p001:r002"]);
    // since K4 the box above the memo also names a sentence that cites nothing: this is the one in the memo itself
    const none = within(applicant).getByText("The business is registered under Udyam.").closest("li") as HTMLElement;
    expect(within(none).getByText("No evidence cited")).toBeTruthy();
  });

  it("T-UI-165: R10: a deleted sentence stays visible as deleted, with the count and the limitations", () => {
    const { container } = show({ deleted_count: 1, limitations: ["GSTIN checksum validation is a production item."] });
    expect(container.querySelector("li del")?.textContent).toBe("Circular trading was ruled out.");
    expect(screen.getByText(/deleted: not enough evidence/)).toBeTruthy();
    expect(screen.getByText("1 sentence(s) were deleted for lack of evidence.")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Limitations" })).toBeTruthy();
    expect(screen.getByText("GSTIN checksum validation is a production item.")).toBeTruthy();
  });

  it("says still open only while it is: waiting, answered, approved and rejected", () => {
    const line = sentence("S8", "objections", "Still open for the officer: records disagree.");
    const page = (status: string, objection: object) => {
      const packet = { cam: { sentences: [line], limitations: [], deleted_count: 0 }, objections: [{ code: "CHK_CONTRADICTION", blocker_class: "OVERRIDABLE", status: "OPEN", ...objection }] } as unknown as ReviewPacket;
      const view = render(<MemoTab packet={packet} detail={{ status } as CaseDetail} onEvidence={vi.fn()} />);
      const text = view.container.textContent ?? "";
      view.unmount();
      return text;
    };
    const answer = { status: "CLEARED", answer_text: "A letter was shown." };
    expect(page("AWAITING_APPROVAL", {})).toContain("Still open for the officer: records disagree.");
    for (const status of ["AWAITING_APPROVAL", "APPROVED"]) expect(page(status, answer)).toContain("Answered in writing by the officer: records disagree.");
    expect(page("REJECTED", {})).toContain("Not answered when the case was rejected: records disagree.");
    for (const text of [page("APPROVED", answer), page("REJECTED", {})]) expect(text.toLowerCase()).not.toContain("still open");
  });

  it("T-UI-166: sentence text from documents stays plain text, never HTML", () => {
    const hostile = sentence("S9", "applicant", "<img src=x onerror=alert(1)> fine", ["ev:A1:F:p001:r001"]);
    const { container } = show({ sentences: [hostile] });
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector(".memo-text")?.textContent).toBe("<img src=x onerror=alert(1)> fine");
  });
});
