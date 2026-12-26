import { describe, expect, it } from "vitest";

import { cutBands } from "./PageCut";

const WIDTH = 100;
/** A white page with lines of ink: [from, to, share of the width], and an optional mark. */
function page(height: number, ink: [number, number, number][], mark?: [number, number]) {
  const data = new Uint8ClampedArray(WIDTH * height * 4).fill(255);
  const paint = (x: number, y: number, rgb: number[]) => rgb.forEach((c, i) => { data[(y * WIDTH + x) * 4 + i] = c; });
  for (const [from, to, share] of ink) for (let y = from; y < to; y += 1) for (let x = 10; x < 10 + share * WIDTH; x += 1) paint(x, y, [0, 0, 0]);
  if (mark) for (let y = mark[0]; y < mark[1]; y += 1) for (const x of [2, 3]) paint(x, y, [232, 87, 42]);
  return cutBands(data, WIDTH, height);
}

describe("the cut around the marked row", () => {
  it("shows the headings and the rows around the mark, and never cuts through words", () => {
    const bands = page(1000, [[100, 110, 0.3], [114, 116, 0.8], [590, 602, 0.3]], [600, 640]);
    expect(bands).toHaveLength(2);
    const [head, rows] = bands!;
    expect(head!.top).toBeLessThan(100);
    expect(head!.top + head!.height).toBeGreaterThanOrEqual(116);
    expect(rows!.top).toBeLessThan(590);
    expect(rows!.top + rows!.height).toBeGreaterThan(640);
  });

  it("is one piece when the row is close to the headings", () => {
    expect(page(1000, [[100, 110, 0.3], [114, 116, 0.8]], [130, 170])).toHaveLength(1);
  });

  it("is nothing when no row is marked, so the whole page is shown", () => {
    expect(page(300, [[100, 110, 0.3]])).toBeNull();
  });
});
