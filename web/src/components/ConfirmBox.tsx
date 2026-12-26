// "Are you sure?" for the actions that cannot be taken back. In the page, not a browser pop-up: it says exactly what
// will happen, the safe answer has the focus, and Escape means no.
import { type ReactNode, useEffect, useRef } from "react";

import { SubmitOnceButton } from "../lib/idempotency";

export function ConfirmBox({
  title,
  children,
  yes,
  no = "Not yet",
  danger = false,
  onYes,
  onNo,
}: {
  title: string;
  children: ReactNode;
  yes: string;
  no?: string;
  danger?: boolean;
  onYes: () => Promise<void>;
  onNo: () => void;
}) {
  const noRef = useRef<HTMLButtonElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    noRef.current?.focus();
    boxRef.current?.scrollIntoView?.({ block: "nearest" });
  }, []);
  // Also when the focus has left the box: Escape always means no.
  useEffect(() => {
    const escape = (event: KeyboardEvent) => event.key === "Escape" && onNo();
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [onNo]);
  return (
    <div ref={boxRef} className="confirm" role="alertdialog" aria-label={title}>
      <p className="confirm-title">{title}</p>
      <div className="confirm-text">{children}</div>
      <p className="confirm-note">Press Esc to say no.</p>
      <div className="actions">
        <SubmitOnceButton className={danger ? "btn-solid" : "btn-main"} onSubmit={onYes}>
          {yes}
        </SubmitOnceButton>
        <button type="button" ref={noRef} className="confirm-no" onClick={onNo}>
          {no}
        </button>
      </div>
    </div>
  );
}
