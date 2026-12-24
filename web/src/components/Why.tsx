// A short answer to the question a first-time reader asks at this place. Closed until it is asked for.
import type { ReactNode } from "react";

export function Why({ question, children }: { question: string; children: ReactNode }) {
  return (
    <details className="why">
      <summary>{question}</summary>
      <p>{children}</p>
    </details>
  );
}
