// What is shown while something is awaited. "page": the logo builds up, for a whole page. "part": its lines light up, for
// a short wait inside a page. It appears only after 300 ms, so a quick answer never flashes, and it delays nothing.
import { useEffect, useState } from "react";

import { Logo } from "./Logo";

export const LOADER_AFTER_MS = 300;

export function Loader({ kind = "part", children }: { kind?: "page" | "part"; children: string }) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setShown(true), LOADER_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, []);
  return (
    <div className={`loader loader-${kind}`} role="status" aria-live="polite">
      {shown && (
        <>
          <Logo size={kind === "page" ? 140 : 56} className="loader-logo" />
          <p>{children}</p>
        </>
      )}
    </div>
  );
}
