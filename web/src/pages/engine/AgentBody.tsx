// One agent explained: what it is given, every check it runs, what it hands on, what happens when something is missing,
// and how far it is from real files. Used by "How it works", and by each step of a case with that case's results.
import { Chip, type ChipTone, type IconName } from "../../ui";
import { type AgentInfo, READINESS, type Readiness } from "./agents";

export type CheckResult = "found" | "noticed" | "clear" | "open" | "objected" | "quiet";

const RESULT: Record<CheckResult, [string, ChipTone, IconName]> = {
  found: ["Found", "stop", "triangle-alert"],
  noticed: ["Found", "warn", "triangle-alert"],
  clear: ["Nothing found", "pass", "check"],
  objected: ["Objected", "stop", "triangle-alert"],
  quiet: ["No objection", "neutral", "check"],
  open: ["Could not check", "warn", "circle-help"],
};
const READY_TONE: Record<Readiness, ChipTone> = { ready: "pass", partly: "warn", next: "muted" };

export function ReadyChip({ state }: { state: Readiness }) {
  return <Chip tone={READY_TONE[state]}>{READINESS[state]}</Chip>;
}

export function AgentBody({ info, results }: { info: AgentInfo; results?: Record<string, CheckResult> }) {
  return (
    <div className="agent-body">
      <div className="agent-flow">
        <section>
          <h3>It is given</h3>
          <ul>
            {info.gets.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
        </section>
        <section>
          <h3>It hands on</h3>
          <ul>
            {info.gives.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
        </section>
        <section>
          <h3>If something is missing</h3>
          <p>{info.missing}</p>
        </section>
      </div>
      <h3>What it checks</h3>
      <ul className="agent-checks">
        {info.checks.map((c) => {
          const result = c.code === undefined ? undefined : results?.[c.code];
          return (
            <li key={c.name}>
              <p className="agent-check-name">
                {c.name}
                {result && (
                  <Chip tone={RESULT[result][1]} icon={RESULT[result][2]}>
                    {RESULT[result][0]}
                  </Chip>
                )}
              </p>
              <p>{c.how}</p>
            </li>
          );
        })}
      </ul>
      <p className="agent-today">
        <ReadyChip state={info.today} /> {info.todayText}
      </p>
    </div>
  );
}
