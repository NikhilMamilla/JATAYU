// Two columns that almost end on the same line look like a mistake, so then the shorter one is made as long as the other.
// When one side is much longer, both keep their own height and stay at the top.
import { type RefObject, useLayoutEffect } from "react";

/** The biggest difference that is evened out, in pixels. */
export const CLOSE = 140;

export function isClose(heights: readonly number[]): boolean {
  if (heights.length < 2) return false;
  const gap = Math.max(...heights) - Math.min(...heights);
  return gap > 0 && gap <= CLOSE;
}

/** Puts the class "level" on the grid while its columns end close to each other. */
export function useLevel(grid: RefObject<HTMLElement | null>): void {
  useLayoutEffect(() => {
    const el = grid.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const measure = () => {
      el.classList.remove("level"); // each column's own height
      const columns = [...el.children].map((c) => c.getBoundingClientRect()).filter((r) => r.height > 0);
      const beside = columns.length > 1 && columns.every((r) => Math.abs(r.top - (columns[0]?.top ?? 0)) < 2);
      if (beside && isClose(columns.map((r) => r.height))) el.classList.add("level");
    };
    const watch = new ResizeObserver(measure);
    for (const c of el.children) watch.observe(c);
    measure();
    return () => watch.disconnect();
  });
}
