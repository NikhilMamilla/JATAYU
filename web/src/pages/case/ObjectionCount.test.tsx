// K3: the count of objections at the top of the memo and of the printed memo. The numbers come from the packet's
// objections; the open objections that block the loan are listed one by one, with no cap.
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ObjectionView } from "../../api/types";
import { ObjectionCount, PrintedObjectionCount, tally } from "./ObjectionCount";
import { many, objection } from "./objectionFixtures";

afterEach(cleanup);

function figures(): Record<string, string> {
  const out: Record<string, string> = {};
  for (const row of document.querySelectorAll(".rs-figures > div")) {
    out[row.querySelector("dt")?.textContent ?? ""] = row.querySelector("dd")?.textContent ?? "";
  }
  return out;
}

describe("tally", () => {
  it("counts every objection in exactly one place", () => {
    const list = [
      ...many(3), // open and blocking
      ...many(2, { blocker_class: "OVERRIDABLE" }), // open, can be answered
      ...many(4, { blocker_class: "OVERRIDABLE", status: "CLEARED", answer_text: "Shown." }),
      ...many(1, { blocker_class: "HARD", status: "SUPERSEDED" }),
    ];
    expect(tally(list)).toEqual({ total: 10, openBlocking: 3, openNotBlocking: 2, answered: 4, replaced: 1 });
  });

  it("is all zero for no objection", () => {
    expect(tally([])).toEqual({ total: 0, openBlocking: 0, openNotBlocking: 0, answered: 0, replaced: 0 });
  });

  it("counts the same code every time it comes, not once", () => {
    expect(tally(many(14)).openBlocking).toBe(14);
  });
});

describe("ObjectionCount", () => {
  it("shows zeros and says that nothing blocks when there is no objection", () => {
    render(<ObjectionCount objections={[]} onEvidence={vi.fn()} />);
    expect(figures()).toEqual({ "All objections": "0", "Open, blocking the loan": "0", "Open, can be answered": "0", "Answered or cleared": "0" });
    expect(screen.getByText("No open objection blocks the loan.")).toBeTruthy();
    expect(document.querySelector(".rs-blocking")).toBeNull();
  });

  it("shows the figures and the one blocking objection with its source", async () => {
    const onEvidence = vi.fn();
    const one = objection({ text: "HARD policy rule POL-DSCR-001 did not pass.", ev_ids: ["ev:AAAAAA:T:p001:r001", "ev:AAAAAA:T:p001:r002"] });
    render(<ObjectionCount objections={[one, objection({ blocker_class: "OVERRIDABLE", status: "CLEARED", answer_text: "Yes." })]} onEvidence={onEvidence} />);
    expect(figures()).toMatchObject({ "All objections": "2", "Open, blocking the loan": "1", "Open, can be answered": "0", "Answered or cleared": "1" });
    const items = within(document.querySelector(".rs-blocking") as HTMLElement).getAllByRole("listitem");
    expect(items).toHaveLength(1);
    expect(items[0]?.textContent).toContain("The hard rule “Cover after the loan” did not pass.");
    await userEvent.click(within(items[0] as HTMLElement).getByRole("button", { name: "2 transactions" }));
    expect(onEvidence).toHaveBeenCalledWith(["ev:AAAAAA:T:p001:r001", "ev:AAAAAA:T:p001:r002"]);
  });

  it("lists all 14 open blocking objections of one code: no cap, no 'and more'", () => {
    render(<ObjectionCount objections={many(14, { text: "Row 3 of the bank statement does not add up." })} onEvidence={vi.fn()} />);
    expect(figures()["All objections"]).toBe("14");
    expect(figures()["Open, blocking the loan"]).toBe("14");
    expect(within(document.querySelector(".rs-blocking") as HTMLElement).getAllByRole("listitem")).toHaveLength(14);
    expect(document.body.textContent).not.toMatch(/and \d+ more/i);
  });

  it("does not list an objection that can be answered or is answered as blocking", () => {
    render(
      <ObjectionCount
        objections={[objection({ blocker_class: "OVERRIDABLE", text: "One buyer brings most of the money." }), objection({ status: "CLEARED", text: "Cleared one." })]}
        onEvidence={vi.fn()}
      />,
    );
    expect(figures()).toMatchObject({ "Open, blocking the loan": "0", "Open, can be answered": "1", "Answered or cleared": "1" });
    expect(document.querySelector(".rs-blocking")).toBeNull();
  });

  it("names the replaced objections only when there are some, so the figures still add up", () => {
    render(<ObjectionCount objections={[...many(1), ...many(2, { status: "SUPERSEDED" })]} onEvidence={vi.fn()} />);
    expect(figures()["Replaced by a newer run"]).toBe("2");
    cleanup();
    render(<ObjectionCount objections={many(1)} onEvidence={vi.fn()} />);
    expect(figures()["Replaced by a newer run"]).toBeUndefined();
  });

  it("renders a sentence from the documents as plain text", () => {
    render(<ObjectionCount objections={[objection({ text: "<b>bold</b> and <script>x</script>" })]} onEvidence={vi.fn()} />);
    expect(document.querySelector(".rs-blocking b")).toBeNull();
    expect(screen.getByText(/<b>bold<\/b>/)).toBeTruthy();
  });
});

describe("PrintedObjectionCount", () => {
  it("prints the figures and every open blocking objection", () => {
    render(<PrintedObjectionCount objections={[...many(14, { text: "Row 3 does not add up." }), ...many(2, { blocker_class: "OVERRIDABLE" })]} />);
    expect(document.querySelectorAll(".printout-blocking li")).toHaveLength(14);
    expect(document.body.textContent).toContain("16 objections: 14 open and blocking the loan, 2 open that can be answered, 0 answered or cleared.");
  });

  it("says in one line that nothing blocks when nothing does", () => {
    render(<PrintedObjectionCount objections={[]} />);
    expect(document.body.textContent).toContain("0 objections: 0 open and blocking the loan, 0 open that can be answered, 0 answered or cleared.");
    expect(document.body.textContent).toContain("No open objection blocks the loan.");
  });
});
