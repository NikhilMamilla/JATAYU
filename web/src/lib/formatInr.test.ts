// T-UI-01: the one money formatter.
import { describe, expect, it } from "vitest";

import { formatInr, formatInrOrDash } from "./formatInr";

describe("formatInr (T-UI-01)", () => {
  it.each([
    [0, "₹0.00"],
    [1, "₹0.01"],
    [99, "₹0.99"],
    [100, "₹1.00"],
    [99_999, "₹999.99"],
    [100_000, "₹1,000.00"],
    [12_345_678, "₹1,23,456.78"],
    [123_456_789, "₹12,34,567.89"],
    [1_000_000_000, "₹1,00,00,000.00"],
    [-150, "-₹1.50"],
    [-12_345_678, "-₹1,23,456.78"],
    ["250000000", "₹25,00,000.00"],
    ["-0", "₹0.00"],
    ["900719925474099312", "₹9,00,71,99,25,47,40,993.12"],
    [10n ** 17n, "₹1,00,00,00,00,00,00,000.00"],
  ])("%s paise -> %s", (input, expected) => {
    expect(formatInr(input)).toBe(expected);
  });

  it.each([1.5, Number.NaN, Number.POSITIVE_INFINITY, 2 ** 53])("rejects non-integer or unsafe number %s", (input) => {
    expect(() => formatInr(input)).toThrow(RangeError);
  });

  it.each(["", "12.50", "1e5", " 12", "12 ", "₹12", "abc", "--1"])("rejects non-digit string %j", (input) => {
    expect(() => formatInr(input)).toThrow(RangeError);
  });

  it("shows an unknown amount as a dash", () => {
    expect(formatInrOrDash(null)).toBe("—");
    expect(formatInrOrDash(undefined)).toBe("—");
    expect(formatInrOrDash(100)).toBe("₹1.00");
  });
});
