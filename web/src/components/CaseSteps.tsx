// The top row of a new case: the way back, and where the officer is in the four steps from a name to a decision.
import { Icon } from "../ui";
import { BackLink } from "./BackLink";

const STEPS = ["Name the business", "Add the documents", "Agents read and check", "You decide"];

export function CaseSteps({ now, to, back }: { now: 1 | 2 | 3 | 4; to?: string; back?: string }) {
  return (
    <div className="case-steps">
      <BackLink to={to}>{back}</BackLink>
      <ol>
        {STEPS.map((name, i) => (
          <li key={name} className={i + 1 < now ? "step-done" : i + 1 === now ? "step-now" : undefined} aria-current={i + 1 === now ? "step" : undefined}>
            <span className="step-mark">{i + 1 < now ? <Icon name="check" /> : i + 1}</span>
            {name}
            {i + 1 < now && <span className="sr-only"> (done)</span>}
          </li>
        ))}
      </ol>
    </div>
  );
}
