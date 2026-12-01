// T-UI-14: nothing in the UI source may name or suggest moving money out. The words are assembled from
// pieces so this file does not trip its own check.
import { describe, expect, it } from "vitest";

const sources = import.meta.glob("./**/*.{ts,tsx,css}", { query: "?raw", import: "default", eager: true }) as Record<
  string,
  string
>;
const forbidden = new RegExp(["dis" + "burs", "pay" + "out", "pay" + " out", "release" + " funds"].join("|"), "i");

describe("no disbursal wording in web/src (T-UI-14)", () => {
  it("scans every source file", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(10);
    const offenders = Object.entries(sources)
      .filter(([, text]) => forbidden.test(text))
      .map(([path]) => path);
    expect(offenders).toEqual([]);
  });
});
