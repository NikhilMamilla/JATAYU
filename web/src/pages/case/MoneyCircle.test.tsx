// T-UI-90..103: the money circle (UI guide v2, page 15). Props match FindingView.money_circle (MoneyCircleView), plus
// the finding's sentence, which is shown instead of the drawing when the circle cannot be drawn. amount_paise is the
// money that went round in all trips together, not one leg's amount; elapsed_days is one trip, first hop to last.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MoneyCircle, type MoneyCircleParty, backText, circleBoxes, daysText, rupeesText } from "./MoneyCircle";

const SENTENCE = "The check CIRCULAR_TRADING raised a flag covering 6 transactions, listed in the evidence.";

function parties(labels: string[], applicantAt = 0): MoneyCircleParty[] {
  return labels.map((label, i) => ({ label, is_applicant: i === applicantAt }));
}

function draw(list: MoneyCircleParty[], amount_paise: number | string = 5_000_000, elapsed_days = 40, trips: number | null = 1) {
  return render(
    <MoneyCircle parties={list} amount_paise={amount_paise} elapsed_days={elapsed_days} trips={trips} sentence={SENTENCE} />,
  );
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

  it("T-UI-91: the total is said once, on the way back, never as the amount of one step", () => {
    const { container } = draw(parties(["account A", "account B", "account C"]));
    expect(container.querySelectorAll(".money-circle__amount")).toHaveLength(0);
    expect(boxTexts(container, "money-circle__back")).toEqual([
      "₹50,000 went round once and came back to the applicant in 40 days",
    ]);
    expect(container.querySelectorAll(".money-circle__flow")).toHaveLength(3); // two steps and the way back
  });

  it("T-UI-92: a text alternative for screen readers says the whole circle in order", () => {
    draw(parties(["account A", "account B", "account C"]));
    expect(
      screen.getByRole("img", {
        name:
          "Money went from the applicant (account A) to Party B (account B), then to Party C (account C), " +
          "and came back to the applicant. ₹50,000 went round once and came back to the applicant in 40 days.",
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
    expect(container.querySelectorAll(".money-circle__flow")).toHaveLength(n);
    expect(screen.queryByText(SENTENCE)).toBeNull();
  });

  it.each([
    ["more than 5 parties", parties(["a1", "a2", "a3", "a4", "a5", "a6"])],
    ["fewer than 2 parties", parties(["a1"])],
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
    expect(shown).toContain("…");
    expect(shown.endsWith("NAME")).toBe(true);
    expect(shown.length).toBeLessThan(long.length);
    expect(boxTexts(container, "money-circle__title")).toContain(`Party B: ${long}`);
    expect(screen.getByRole("img").getAttribute("aria-label")).toContain(`Party B (${long})`);
  });

  it("T-UI-100: several trips: the total is for all of them, and the days are for one trip", () => {
    const { container } = draw(parties(["a", "b", "c"]), 15_000_000, 40, 3);
    expect(boxTexts(container, "money-circle__back")).toEqual(["₹1,50,000 in all trips (3 trips); one trip took 40 days"]);
    expect(screen.getByRole("img").getAttribute("aria-label")).toContain("₹1,50,000 in all trips (3 trips); one trip took 40 days.");
  });

  it("T-UI-101: trips not known: the total is still called the total, never one step's amount", () => {
    expect(backText("₹50,000", 40, null)).toBe("₹50,000 in all trips; one trip took 40 days");
    expect(backText("₹50,000", 40, undefined)).toBe("₹50,000 in all trips; one trip took 40 days");
    expect(backText("₹50,000", 1, 1)).toBe("₹50,000 went round once and came back to the applicant in 1 day");
    const { container } = draw(parties(["a", "b", "c", "d", "e"]), 123_456_789, 40, null);
    expect(boxTexts(container, "money-circle__back")).toEqual(["₹12,34,567.89 in all trips; one trip took 40 days"]);
  });

  it("T-UI-102: long labels that start alike are shortened in the middle, so the end that tells them apart shows", () => {
    const labels = ["SYN-PARTY-A_circular-A", "SYN-PARTY-B_circular-B", "SYN-PARTY-C_circular-C"];
    const { container } = draw(parties(labels));
    const shown = boxTexts(container, "money-circle__label");
    expect(new Set(shown).size).toBe(3);
    shown.forEach((text, i) => {
      expect(text.startsWith("SYN-")).toBe(true);
      expect(text).toContain("…");
      expect(text.endsWith(`circular-${"ABC"[i]}`)).toBe(true);
    });
    expect(boxTexts(container, "money-circle__title")).toContain("Party B: SYN-PARTY-B_circular-B");
  });

  it("T-UI-103: no party marked as the applicant: still drawn, as Party A, B and C in the order sent", () => {
    const list = [
      { label: "x", is_applicant: false },
      { label: "y", is_applicant: false },
      { label: "z", is_applicant: false },
    ];
    const { container } = draw(list);
    expect(boxTexts(container, "money-circle__name")).toEqual(["Party A", "Party B", "Party C"]);
    expect(boxTexts(container, "money-circle__label")).toEqual(["x", "y", "z"]);
    expect(boxTexts(container, "money-circle__back")).toEqual(["₹50,000 went round once and came back to Party A in 40 days"]);
    expect(screen.getByRole("img").getAttribute("aria-label")).toBe(
      "Money went from Party A (x) to Party B (y), then to Party C (z), and came back to Party A. " +
        "₹50,000 went round once and came back to Party A in 40 days.",
    );
    expect(screen.queryByText(SENTENCE)).toBeNull();
  });

  it("T-UI-99: one day reads as a day; amounts may come as integer-paise strings", () => {
    expect(daysText(1)).toBe("1 day");
    expect(daysText(40)).toBe("40 days");
    const { container } = draw(parties(["a", "b"]), "123456789", 1);
    expect(boxTexts(container, "money-circle__back")).toEqual([
      "₹12,34,567.89 went round once and came back to the applicant in 1 day",
    ]);
    expect(circleBoxes(parties(["a", "b", "c", "d", "e", "f"]))).toBeNull();
    expect(rupeesText(200_000_000)).toBe("₹20,00,000"); // whole rupees as on pages 15 and 16
    expect(rupeesText("200000050")).toBe("₹20,00,000.50"); // paise are never hidden
  });

  // S3: other_sets_fit. True: other payments fit the same circle too, so say so. False: only one set fits. Null or not
  // sent: it could not be checked. In both of those the screen says nothing about it, and never "only one".
  const NOTE = "Other payments also fit this pattern. Ask for the bills.";
  const drawFit = (other_sets_fit: boolean | null | undefined, list = parties(["account A", "account B", "account C"])) =>
    render(<MoneyCircle parties={list} amount_paise={5_000_000} elapsed_days={40} trips={1} other_sets_fit={other_sets_fit} sentence={SENTENCE} />);

  it("T-UI-194: other payments also fit: the circle says so and asks for the bills", () => {
    drawFit(true);
    expect(screen.getByText(NOTE)).toBeTruthy();
    expect(screen.getByRole("img")).toBeTruthy(); // the drawing is still there
  });

  it("T-UI-195: only one set fits: nothing more is said", () => {
    const { container } = drawFit(false);
    expect(screen.queryByText(NOTE)).toBeNull();
    expect(container.textContent).not.toMatch(/other payments|only one|bills/i);
  });

  it("T-UI-196: not checked (null or not sent): nothing is said, and never that only one set fits", () => {
    for (const value of [null, undefined]) {
      const { container, unmount } = drawFit(value);
      expect(screen.queryByText(NOTE)).toBeNull();
      expect(container.textContent).not.toMatch(/other payments|only one|bills/i);
      unmount();
    }
  });

  it("T-UI-197: a circle that cannot be drawn still says that other payments fit", () => {
    drawFit(true, parties(["account A"]));
    expect(screen.getByText(SENTENCE)).toBeTruthy(); // the finding's own sentence instead of the drawing
    expect(screen.getByText(NOTE)).toBeTruthy();
  });
});
