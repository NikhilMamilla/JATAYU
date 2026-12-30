// What is shown while something is awaited. "page": the logo builds up, for a whole page. "part": its lines light up, for
// a short wait inside a page. It appears only after 300 ms, so a quick answer never flashes, and it delays nothing.
// After a refresh index.html already shows the logo, so a loader then follows at once, until the first click or key.
import { useEffect, useState } from "react";

import { Logo } from "./Logo";

export const LOADER_AFTER_MS = 300;

let starting = document.querySelector("#root .boot") !== null;
for (const event of ["pointerdown", "keydown"]) window.addEventListener(event, () => { starting = false; }, { once: true, capture: true });

export function Loader({ kind = "part", size = kind === "page" ? 140 : 56, children }: { kind?: "page" | "part"; size?: number; children: string }) {
  const [started] = useState(starting);
  const [shown, setShown] = useState(starting);
  useEffect(() => {
    const timer = window.setTimeout(() => setShown(true), LOADER_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, []);
  return (
    <div className={`loader loader-${kind}${started ? " loader-started" : ""}`} role="status" aria-live="polite">
      {shown && (
        <>
          <Logo size={size} className="loader-logo" />
          <p>{children}</p>
        </>
      )}
    </div>
  );
}
