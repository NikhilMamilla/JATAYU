// "Are you sure?" for the two actions that cannot be taken back. In the page, not a browser pop-up: it says exactly what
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
  return (
    <div
      ref={boxRef}
      className="confirm"
      role="alertdialog"
      aria-label={title}
      onKeyDown={(event) => {
        if (event.key === "Escape") onNo();
      }}
    >
      <p className="confirm-title">{title}</p>
      <div className="confirm-text">{children}</div>
      <div className="actions">
        <SubmitOnceButton className={danger ? "btn-danger" : "btn-main"} onSubmit={onYes}>
          {yes}
        </SubmitOnceButton>
        <button type="button" ref={noRef} onClick={onNo}>
          {no}
        </button>
      </div>
    </div>
  );
}
