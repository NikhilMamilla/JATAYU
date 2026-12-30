// T-UI-190..192: what a narrow screen must not cut off. jsdom has no layout, so these hold the rules that do it; the
// sizes were measured in a real browser at 320 to 1920 px (docs/audit/UI_UX_AUDIT.md).
import { expect, it } from "vitest";

const css = Object.values(import.meta.glob("./*.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>).join("\n");
const pages = import.meta.glob("../pages/**/*.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;

it("T-UI-190: a wide table scrolls in its own box, before one word covers the next or the page moves", () => {
  expect(css).toMatch(/\.ig-table \{ min-width: \d{3}px;/);
  expect(css).toMatch(/\.ig-scroll \{ position: relative; overflow-x: auto; \}/); // relative: or the page scrolls too
  expect(css).toMatch(/\.sanctions-table \{ position: relative; overflow-x: auto; \}/);
});

it("T-UI-191: on a phone each amount has the whole width, so no digit is cut off", () => {
  expect(css).toMatch(/max-width: 480px\) \{ \.figures, \.figures-two \{ grid-template-columns: 1fr; \}/);
});

it("T-UI-192: a box that scrolls sideways can be reached with the keyboard", () => {
  const source = Object.values(pages).join("\n");
  for (const box of ['<div className="ig-scroll"', '<div className="res-scroll"', '<article className="printout']) {
    const tags = source.split(box).slice(1).map((rest) => rest.slice(0, rest.indexOf(">")));
    expect(tags.length).toBeGreaterThan(0);
    for (const tag of tags) expect(tag).toContain("tabIndex={0}");
  }
});
