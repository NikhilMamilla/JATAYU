import { type ReactNode, useRef } from "react";

import { useLevel } from "../lib/useLevel";

/** Two sides of a page: each starts at the top at its own height, and they are evened out only when they almost match. */
export function Columns({ className, children }: { className: string; children: ReactNode }) {
  const grid = useRef<HTMLDivElement>(null);
  useLevel(grid);
  return <div className={className} ref={grid}>{children}</div>;
}
