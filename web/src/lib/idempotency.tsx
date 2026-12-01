// Safety helpers for state-changing actions (used by the decision screen in Week 2/3).
// - useIdempotencyKey: ONE key per decision attempt, reused on every retry of that attempt,
//   replaced only when the attempt is finished or abandoned (reset). The server then returns the
//   original result for a repeat instead of acting twice.
// - SubmitOnceButton: disables itself on the first click until the action settles (R-UI-02),
//   so a double click can never send two requests.
import { useCallback, useRef, useState, type ReactNode } from "react";

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

export function useIdempotencyKey(): { key: string; reset: () => void } {
  const keyRef = useRef<string | null>(null);
  const [, setVersion] = useState(0);
  if (keyRef.current === null) keyRef.current = newIdempotencyKey();
  const reset = useCallback(() => {
    keyRef.current = newIdempotencyKey();
    setVersion((v) => v + 1);
  }, []);
  return { key: keyRef.current, reset };
}

interface SubmitOnceButtonProps {
  onSubmit: () => Promise<unknown>;
  children: ReactNode;
  disabled?: boolean;
  className?: string;
}

export function SubmitOnceButton({ onSubmit, children, disabled = false, className }: SubmitOnceButtonProps) {
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);

  const handleClick = useCallback(async () => {
    if (inFlight.current) return; // a second click before React re-renders is ignored too
    inFlight.current = true;
    setBusy(true);
    try {
      await onSubmit();
    } catch {
      // the caller shows the error; the button just becomes usable again
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }, [onSubmit]);

  return (
    <button type="button" className={className} disabled={disabled || busy} aria-busy={busy} onClick={handleClick}>
      {children}
    </button>
  );
}
