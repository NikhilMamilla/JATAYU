// T-UI-90..100: the money circle (UI guide v2, page 15). Props match FindingView.money_circle, plus the finding's
// sentence, which is shown instead of the drawing when the circle cannot be drawn.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MoneyCircle, type MoneyCircleParty, circleBoxes, daysText, rupeesText } from "./MoneyCircle";

const SENTENCE = "The check CIRCULAR_TRADING raised a flag covering 6 transactions, listed in the evidence.";

function parties(labels: string[], applicantAt = 0): MoneyCircleParty[] {
  return labels.map((label, i) => ({ label, is_applicant: i === applicantAt }));
}

function draw(list: MoneyCircleParty[], amount_paise: number | string = 5_000_000, elapsed_days = 40) {
  return render(<MoneyCircle parties={list} amount_paise={amount_paise} elapsed_days={elapsed_days} sentence={SENTENCE} />);
}

function boxTexts(container: HTMLElement, cls: string): string[] {
  return Array.from(container.querySelectorAll(`.${cls}`)).map((n) => n.textContent ?? "");
}

describe("MoneyCircle", () => {
  it("T-UI-90: scenario B: the applicant, Party B and Party C, each with its label small below", () => {
    const { container } = draw(parties(["account A", "account B", "account C"]));
    expect(boxTexts(container, "money-circle__name")).toEqual(["The applicant", "Party B", "Party C"]);
    expect(boxTexts(container, "money-circle__label")).toEqual(["account A", "account B", "account C"]);
  });

  it("T-UI-91: the amount on each step and the way back with the days in all", () => {
    const { container } = draw(parties(["account A", "account B", "account C"]));
    expect(boxTexts(container, "money-circle__amount")).toEqual(["₹50,000", "₹50,000"]);
    expect(boxTexts(container, "money-circle__back")).toEqual([
      "₹50,000 back to the applicant, 40 days in all",
    ]);
    expect(container.querySelectorAll(".money-circle__flow")).toHaveLength(3); // two steps and the way back
  });

  it("T-UI-92: a text alternative for screen readers says the whole circle in order", () => {
    draw(parties(["account A", "account B", "account C"]));
    expect(
      screen.getByRole("img", {
        name:
          "Money went from the applicant (account A) to Party B (account B), then to Party C (account C), " +
          "and came back to the applicant: ₹50,000 at each step, 40 days in all.",
      }),
    ).toBeTruthy();
  });

  it("T-UI-93: the circle starts at the applicant wherever it is in the list; the others are lettered in order", () => {
    const { container } = draw(parties(["party two", "party three", "the business"], 2));
    expect(boxTexts(container, "money-circle__name")).toEqual(["The applicant", "Party B", "Party C"]);
    expect(boxTexts(container, "money-circle__label")).toEqual(["the business", "party two", "party three"]);
  });

  it.each([2, 3, 4, 5])("T-UI-94: %i parties are drawn, one box each", (n) => {
    const labels = Array.from({ length: n }, (_, i) => `account ${i + 1}`);
    const { container } = draw(parties(labels));
    const names = boxTexts(container, "money-circle__name");
    expect(names).toEqual(["The applicant", ...["Party B", "Party C", "Party D", "Party E"].slice(0, n - 1)]);
    expect(container.querySelectorAll(".money-circle__box")).toHaveLength(n);
    expect(container.querySelectorAll(".money-circle__amount")).toHaveLength(n - 1);
    expect(screen.queryByText(SENTENCE)).toBeNull();
  });

  it.each([
    ["more than 5 parties", parties(["a1", "a2", "a3", "a4", "a5", "a6"])],
    ["fewer than 2 parties", parties(["a1"])],
    ["no applicant", [{ label: "x", is_applicant: false }, { label: "y", is_applicant: false }]],
    ["two applicants", [{ label: "x", is_applicant: true }, { label: "y", is_applicant: true }]],
  ])("T-UI-95: %s: the finding's sentence is shown instead of the drawing", (_case, list) => {
    const { container } = draw(list);
    expect(screen.getByText(SENTENCE)).toBeTruthy();
    expect(container.querySelector("svg")).toBeNull();
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("T-UI-96: labels from the documents stay plain text, never HTML", () => {
    const { container } = draw(parties(["<b>bold</b>", "<img src=x>"]));
    expect(boxTexts(container, "money-circle__label")).toEqual(["<b>bold</b>", "<img src=x>"]);
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
  });

  it("T-UI-97: colour comes from class names (token names in summary.css), never a colour attribute", () => {
    const { container } = draw(parties(["account A", "account B", "account C"]));
    expect(container.querySelectorAll("[fill], [stroke], [style], [color]")).toHaveLength(0);
  });

  it("T-UI-98: a long label is shortened in its box; the full label stays in the box title and the text alternative", () => {
    const long = "SYN-PARTY-B_circular-B-0001-LONG-NAME";
    const { container } = draw(parties(["account A", long, "account C"]));
    const shown = boxTexts(container, "money-circle__label")[1] ?? "";
    expect(shown.endsWith("…")).toBe(true);
    expect(shown.length).toBeLessThan(long.length);
    expect(boxTexts(container, "money-circle__title")).toContain(`Party B: ${long}`);
    expect(screen.getByRole("img").getAttribute("aria-label")).toContain(`Party B (${long})`);
  });

  it("T-UI-100: an amount too wide for the gap between boxes sits above the boxes, never over them", () => {
    const top = (c: HTMLElement, sel: string) => Number(c.querySelector(sel)?.getAttribute("y"));
    const wide = draw(parties(["a", "b", "c", "d", "e"]), 123_456_789);
    expect(top(wide.container, ".money-circle__amount")).toBeLessThan(top(wide.container, ".money-circle__box"));
    wide.unmount();
    const narrow = draw(parties(["a", "b", "c"]), 5_000_000);
    expect(top(narrow.container, ".money-circle__amount")).toBeGreaterThan(top(narrow.container, ".money-circle__box"));
  });

  it("T-UI-99: one day reads as a day; amounts may come as integer-paise strings", () => {
    expect(daysText(1)).toBe("1 day");
    expect(daysText(40)).toBe("40 days");
    const { container } = draw(parties(["a", "b"]), "123456789", 1);
    expect(boxTexts(container, "money-circle__back")).toEqual(["₹12,34,567.89 back to the applicant, 1 day in all"]);
    expect(circleBoxes(parties(["a", "b", "c", "d", "e", "f"]))).toBeNull();
    expect(rupeesText(200_000_000)).toBe("₹20,00,000"); // whole rupees as on pages 15 and 16
    expect(rupeesText("200000050")).toBe("₹20,00,000.50"); // paise are never hidden
  });
});
