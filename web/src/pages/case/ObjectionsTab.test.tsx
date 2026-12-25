// T-UI-167..171, 173: the Objections tab (UI guide v2, pages 12, 17, 19): hard first; the same code grouped ("3 of
// these") and opening to the single ones; every objection keeps its own answer, never a bulk answer; a hard one has
// no answer box. The decision object is a stand-in with the fields the tab reads from useDecision.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import type { CaseDetail, ObjectionView, ReviewPacket } from "../../api/types";
import type { Decision } from "../useDecision";
import { ObjectionsTab } from "./ObjectionsTab";

function objection(objection_id: string, over: Partial<ObjectionView> = {}): ObjectionView {
  return {
    objection_id,
    code: "CHK_NEAR_LIMIT",
    severity: "MEDIUM",
    blocker_class: "OVERRIDABLE",
    status: "OPEN",
    owner_agent: "challenger",
    text: `A hard rule passed, but close to its limit (${objection_id}).`,
    ev_ids: [`ev:2DE144:T:p001:r00${objection_id.slice(-1)}`],
    answer_text: null,
    answered_by: null,
    answered_at: null,
    ...over,
  };
}

const HARD = objection("H1", {
  code: "CHK_POLICY_HARD",
  severity: "CRITICAL",
  blocker_class: "HARD",
  text: "A hard policy rule did not pass: critical fraud flags.",
});
const MONTHS = ["M1", "M2", "M3"].map((id) =>
  objection(id, { code: "CHK_MISSING_MONTHS", text: `A figure was computed on part of the period only (${id}).` }),
);
const NEAR = objection("N1");

function Screen({ objections, answer }: { objections: ObjectionView[]; answer: (id: string) => Promise<void> }) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const decision = {
    objections,
    drafts,
    setDraft: (id: string, text: string) => setDrafts((d) => ({ ...d, [id]: text })),
    answer,
    answerErrors: {},
    locked: false,
  } as unknown as Decision;
  const packet = { objections } as unknown as ReviewPacket;
  return <ObjectionsTab packet={packet} detail={{} as CaseDetail} onEvidence={() => undefined} decision={decision} />;
}

function show(objections: ObjectionView[]) {
  const answer = vi.fn(async () => undefined);
  const view = render(<Screen objections={objections} answer={answer} />);
  return { ...view, answer };
}

function cards(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(".objections > li"));
}

describe("ObjectionsTab", () => {
  it("T-UI-167: hard first, whatever order the server sent; the words first and the code small", () => {
    const { container } = show([NEAR, ...MONTHS, HARD]);
    const first = cards(container)[0] as HTMLElement;
    expect(first.textContent).toContain("Blocks the loan");
    expect(first.textContent).toContain("Critical severity");
    expect(first.querySelector("code.objection-code")?.textContent).toBe("CHK_POLICY_HARD");
    expect(first.querySelector(".objection-text")?.textContent).toBe("A hard policy rule did not pass: critical fraud flags.");
    expect(cards(container)).toHaveLength(3); // the hard one, the group of three, the single near-limit one
  });

  it("T-UI-168: the same code is one card ('3 of these') that opens to the single objections", async () => {
    const { container } = show([NEAR, ...MONTHS, HARD]);
    const group = cards(container).find((li) => li.textContent?.includes("3 of these")) as HTMLElement;
    expect(within(group).getByText("A figure covers only part of the period")).toBeTruthy();
    expect(group.querySelector("code.objection-code")?.textContent).toBe("CHK_MISSING_MONTHS");
    expect(group.querySelectorAll("textarea")).toHaveLength(0);
    const open = within(group).getByRole("button", { name: "See all 3" });
    expect(open.getAttribute("aria-expanded")).toBe("false");
    await userEvent.click(open);
    expect(within(group).getByRole("button", { name: "Hide them" }).getAttribute("aria-expanded")).toBe("true");
    const singles = Array.from(group.querySelectorAll<HTMLElement>("ul.list > li"));
    expect(singles.map((li) => li.querySelector(".objection-text")?.textContent)).toEqual(MONTHS.map((o) => o.text));
    expect(singles.map((li) => li.querySelector("textarea")?.id)).toEqual(["answer-M1", "answer-M2", "answer-M3"]);
  });

  it("T-UI-169: every objection keeps its own answer: one box and one button each, no answer for all", async () => {
    const { container, answer } = show([...MONTHS, NEAR]);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "See all 3" }));
    await user.type(container.querySelector("#answer-M2") as HTMLTextAreaElement, "Checked month two in the statement.");
    expect((container.querySelector("#answer-M1") as HTMLTextAreaElement).value).toBe("");
    expect((container.querySelector("#answer-M2") as HTMLTextAreaElement).value).toBe("Checked month two in the statement.");
    const buttons = screen.getAllByRole("button", { name: "Answer objection" });
    expect(buttons).toHaveLength(4);
    expect(screen.queryByRole("button", { name: /all/i })).toBeNull(); // no "answer all", and the group shows "Hide them"
    const m2 = container.querySelector("#answer-M2")?.closest("li") as HTMLElement;
    await user.click(within(m2).getByRole("button", { name: "Answer objection" }));
    expect(answer).toHaveBeenCalledTimes(1);
    expect(answer).toHaveBeenCalledWith("M2");
  });

  it("T-UI-170: a hard objection has no answer box and says it can only lead to reject or send back", () => {
    const { container } = show([HARD, NEAR]);
    const hard = cards(container)[0] as HTMLElement;
    expect(hard.querySelector("textarea")).toBeNull();
    expect(within(hard).getByText("Can only lead to reject or send back.")).toBeTruthy();
    expect(hard.querySelector(".chip-tone-solid")?.textContent).toBe("Blocks the loan");
    expect(container.querySelector("#answer-N1")).not.toBeNull();
  });

  it("T-UI-171: an answered objection shows its answer and no box; with no decision possible it is a list only", () => {
    const answered = objection("N2", { status: "CLEARED", answer_text: "Checked with the applicant in person." });
    const { container, unmount } = show([answered]);
    expect(screen.getByText("Answer: Checked with the applicant in person.")).toBeTruthy();
    expect(container.querySelector("textarea")).toBeNull();
    expect(cards(container)[0]?.textContent).toContain("Answered");
    unmount();
    const packet = { objections: [NEAR, HARD] } as unknown as ReviewPacket;
    const list = render(<ObjectionsTab packet={packet} detail={{} as CaseDetail} onEvidence={() => undefined} decision={null} />);
    expect(list.container.querySelector("textarea")).toBeNull();
    expect(cards(list.container).map((li) => li.querySelector("code.objection-code")?.textContent)).toEqual([
      "CHK_POLICY_HARD",
      "CHK_NEAR_LIMIT",
    ]);
  });
});

describe("ObjectionsTab polish", () => {
  it("T-UI-173: the Overridable badge is amber with its triangle icon, as in the decision panel; Hard stays solid", () => {
    const { container } = show([HARD, NEAR]);
    const [hard, near] = cards(container);
    const badge = near?.querySelector(".objection-head .chip") as HTMLElement;
    expect(badge.textContent).toBe("Needs an answer");
    expect(badge.classList.contains("chip-tone-warn")).toBe(true);
    expect(badge.querySelector("svg.icon")).not.toBeNull();
    expect(hard?.querySelector(".objection-head .chip")?.classList.contains("chip-tone-solid")).toBe(true);
  });
});
