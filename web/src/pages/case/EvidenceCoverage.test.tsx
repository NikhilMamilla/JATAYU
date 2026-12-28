// K4: how much of the memo points to evidence. "n of m factual sentences point to a source in the documents", then the
// ones that do not, each with its reason. A sentence that says information is missing is shown as missing, not as
// unsupported. The words are "point to a source", never "verified".
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { CamSentenceView } from "../../api/types";
import { coverage, EvidenceCoverage } from "./EvidenceCoverage";
import { sectionWords } from "./MemoTab";

afterEach(cleanup);

let n = 0;
function sentence(over: Partial<CamSentenceView> = {}): CamSentenceView {
  n += 1;
  return { sentence_id: `S${n}`, section: "cash_flow", text: `Sentence number ${n}.`, ev_ids: [`ev:AAAAAA:T:p001:r${String(n).padStart(3, "0")}`], claim_ids: [`C${n}`], status: "OK", ...over } as CamSentenceView;
}
const missing = (text = "Not available: the figure for the rule “Cheque bounces”.") => sentence({ section: "missing", text, ev_ids: [] });
const deleted = (text: string) => sentence({ text, ev_ids: [], status: "DELETED_INSUFFICIENT_EVIDENCE" });

const kept = (text: string) => sentence({ text, ev_ids: [] }); // a fact with no source: the writer should never make one
const show = (sentences: CamSentenceView[]) => render(<EvidenceCoverage sentences={sentences} sectionName={sectionWords} text={(s) => s.text} />);

describe("coverage", () => {
  it("counts a sentence with a source as pointing, a deleted one as not pointing, and leaves missing information out of the factual ones", () => {
    const c = coverage([sentence(), sentence(), deleted("Gone."), missing(), missing()]);
    expect(c.pointing).toBe(2);
    expect(c.factual).toBe(3);
    expect(c.uncited.map((u) => u.why)).toEqual(["DELETED"]);
    expect(c.missing).toHaveLength(2);
  });

  it("is all zero for no sentence", () => {
    expect(coverage([])).toEqual({ pointing: 0, factual: 0, uncited: [], missing: [] });
  });
});

describe("EvidenceCoverage", () => {
  it("says n of m factual sentences point to a source in the documents", () => {
    show([sentence(), sentence(), sentence(), deleted("Circular trading was ruled out.")]);
    expect(screen.getByText("3 of 4 factual sentences point to a source in the documents.")).toBeTruthy();
  });

  it("says 1 of 1 in the singular", () => {
    show([sentence()]);
    expect(screen.getByText("1 of 1 factual sentence points to a source in the documents.")).toBeTruthy();
  });

  it("lists a sentence that does not point to a source with its reason and its section", () => {
    show([sentence(), deleted("Circular trading was ruled out.")]);
    const list = document.querySelector(".rs-uncited") as HTMLElement;
    const item = within(list).getByRole("listitem");
    expect(item.textContent).toContain("Circular trading was ruled out.");
    expect(item.textContent).toContain("Left out of the memo: not enough evidence.");
    expect(item.textContent).toContain("Cash flow");
  });

  it("shows information that is missing as missing, not as unsupported, and not in the count", () => {
    show([sentence(), sentence(), missing(), missing("Not available: a way to follow money through other parties.")]);
    expect(screen.getByText("2 of 2 factual sentences point to a source in the documents.")).toBeTruthy();
    const list = document.querySelector(".rs-missing") as HTMLElement;
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]?.textContent).toMatch(/^Missing/);
    expect(items[0]?.textContent).toContain("the figure for the rule");
    expect(document.querySelector(".rs-uncited")).toBeNull();
    expect(document.body.textContent).not.toMatch(/not enough evidence|unsupported/i);
  });

  it("does not hide a fact that has no source behind the word missing", () => {
    show([sentence(), kept("The business is registered under Udyam."), missing()]);
    expect(screen.getByText("1 of 2 factual sentences point to a source in the documents.")).toBeTruthy();
    const item = within(document.querySelector(".rs-uncited") as HTMLElement).getByRole("listitem");
    expect(item.textContent).toContain("The business is registered under Udyam.");
    expect(item.textContent).toContain("Kept in the memo, but no source is cited.");
    expect(within(document.querySelector(".rs-missing") as HTMLElement).getAllByRole("listitem")).toHaveLength(1);
  });

  it("shows a line as the memo shows it now", () => {
    render(<EvidenceCoverage sentences={[deleted("Still open for the officer: records disagree.")]} sectionName={sectionWords} text={() => "Answered in writing by the officer: records disagree."} />);
    expect(screen.getByText(/Answered in writing by the officer/)).toBeTruthy();
    expect(document.body.textContent).not.toContain("Still open");
  });

  it("lists every sentence of both kinds, with no cap", () => {
    show([...Array.from({ length: 12 }, () => deleted("Gone.")), ...Array.from({ length: 9 }, () => missing())]);
    expect(document.querySelectorAll(".rs-uncited li")).toHaveLength(12);
    expect(document.querySelectorAll(".rs-missing li")).toHaveLength(9);
    expect(screen.getByText("0 of 12 factual sentences point to a source in the documents.")).toBeTruthy();
  });

  it("does not claim a source makes a sentence true: it says point to a source, never verified", () => {
    show([sentence(), deleted("Gone."), missing()]);
    expect(document.body.textContent).not.toMatch(/verif/i);
    expect(screen.getByText("A source is a place in the papers. This count does not say that a sentence is true.")).toBeTruthy();
  });

  it("says there is no factual sentence when the memo has only missing information", () => {
    show([missing()]);
    expect(screen.getByText("The memo has no factual sentence yet.")).toBeTruthy();
    expect(document.body.textContent).not.toContain("0 of 0");
  });

  it("shows nothing for a memo with no sentence at all", () => {
    const { container } = show([]);
    expect(container.firstChild).toBeNull();
  });

  it("renders text from the documents as plain text", () => {
    show([deleted("<b>bold</b> <script>x</script>")]);
    expect(document.querySelector(".rs-uncited b")).toBeNull();
    expect(screen.getByText(/<b>bold<\/b>/)).toBeTruthy();
  });
});
