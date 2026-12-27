// Settings, the lending parts: the rules, the score and the agents, as the server reads them from the files the worker
// decides with. View only. "Try a new limit" is worked out by the server with the same policy code, and saves nothing.
import { useEffect, useState } from "react";

import type { EngineView, LimitsView } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { ErrorNotice } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { ruleValue, ruleWords } from "../../lib/words";
import { Loader } from "../../ui";
import { CAPS, factorWords } from "../engine/scoreWords";
import { Badge, Card, Head, Row } from "./parts";

const LOCKS = [
  "A person approves every loan.",
  "No money is ever sent.",
  "A failed hard rule blocks the loan.",
  "Every decision is written to the audit trail.",
  "Every fraud flag names its transaction rows.",
];

const limitOf = (rule_id: string, threshold_text: string) => ruleValue({ rule_id, observed_text: "", threshold_text }).limit;

function TryLimit() {
  const { client } = useAuth();
  const [limits, setLimits] = useState<LimitsView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [at, setAt] = useState(0);
  const [step, setStep] = useState(0);
  useEffect(() => {
    let active = true;
    client.getLimits().then((view) => active && setLimits(view), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client]);
  const rule = limits?.rules[at];
  const now = rule?.tries[0];
  const failing = rule?.tries[step]?.newly_failing ?? [];
  return (
    <Card title="Try a new limit, without changing anything">
      {error ? <ErrorNotice error={error} /> : !limits || !rule || !now ? <div className="set-try"><Loader kind="page">Working it out…</Loader></div> : (
        <div className="set-try">
          <Row title="Rule" text="Choose a rule to test.">
            <div className="set-seg" role="group" aria-label="Rule">
              {limits.rules.map((r, i) => <button key={r.rule_id} type="button" aria-pressed={i === at} onClick={() => { setAt(i); setStep(0); }}>{ruleWords(r.rule_id)}</button>)}
            </div>
          </Row>
          <Row title="New limit" text={`In use now: ${limitOf(rule.rule_id, now.threshold_text)}.`}>
            <div className="set-seg" role="group" aria-label="New limit">
              {rule.tries.map((t, i) => <button key={t.threshold_text} type="button" aria-pressed={i === step} onClick={() => setStep(i)}>{limitOf(rule.rule_id, t.threshold_text).replace(/ or (more|less)$/, "")}</button>)}
            </div>
          </Row>
          <div className="set-result" role="status">
            <b>{failing.length === 0 ? "No case here would newly fail this rule." : `${failing.length} of ${rule.cases} ${rule.cases === 1 ? "case" : "cases"} would newly fail this rule.`}</b>
            <p>{failing.map((c) => `${c.name} (${c.case_id})`).join(", ")}</p>
          </div>
          <footer><p>This is a test only. The rules in use stay as they are.</p></footer>
        </div>
      )}
    </Card>
  );
}

const made = (engine: EngineView) => (engine.synthetic ? " · made-up values" : "");

export function RulesPane({ engine, admin }: { engine: EngineView; admin: boolean }) {
  const rules = [...engine.rules].sort((a, b) => a.rule_kind.localeCompare(b.rule_kind));
  return (
    <>
      <Head title="Lending rules" side={<Badge>Policy version {engine.policy_version}{made(engine)}</Badge>}>The limits the code enforces. Changed only by a new, reviewed policy version.</Head>
      <Card title="Nobody can turn these off, not even an admin">
        <ul className="set-locks">{LOCKS.map((text) => <li key={text}><Badge tone="lock">Locked</Badge>{text}</li>)}</ul>
      </Card>
      {admin && <TryLimit />}
      <Card title={`All ${rules.length} rules`}>
        <table>
          <thead><tr><th scope="col">Rule</th><th scope="col">Limit</th><th scope="col">Kind</th><th scope="col">Policy clause</th></tr></thead>
          <tbody>
            {rules.map((r) => (
              <tr key={r.rule_id}>
                <td>{ruleWords(r.rule_id)}</td>
                <td>{limitOf(r.rule_id, r.threshold_text)}</td>
                <td>{r.rule_kind === "HARD" ? <Badge tone="stop">Hard</Badge> : <Badge>Soft</Badge>}</td>
                <td className="mono">{r.clause_ref}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}

export function ScorePane({ engine }: { engine: EngineView }) {
  const factors = engine.cards.find((c) => c.card_id === "standard")?.factors ?? [];
  const most = Math.max(1, ...factors.map((f) => f.max_points));
  return (
    <>
      <Head title="Risk score" side={<Badge>Scorecard {engine.scorecard_version}{made(engine)}</Badge>}>How the {factors.reduce((sum, f) => sum + f.max_points, 0)} points are shared. View only.</Head>
      <Card title="Points">
        <dl className="set-bars">
          {factors.map((f) => <div key={f.factor_code}><dt>{factorWords(f.factor_code)}</dt><dd><i aria-hidden="true"><em style={{ width: `${(f.max_points * 100) / most}%` }} /></i><b>{f.max_points}</b></dd></div>)}
        </dl>
      </Card>
      <Card title="Grades">
        <dl className="set-grades">
          {engine.grades.map((g, i) => {
            const above = engine.grades[i - 1];
            return <div key={g.grade}><dt>{g.grade}</dt><dd>{!above ? `${g.min_points} and above` : g.min_points === 0 ? `below ${above.min_points}` : `${g.min_points} to ${above.min_points - 1}`}</dd></div>;
          })}
        </dl>
      </Card>
      <Card title="Limits that override points">
        {engine.caps.map((c) => <Row key={c.cap_code} title={(CAPS[c.cap_code] ?? c.cap_code).replace(/^./, (x) => x.toUpperCase())} text={c.capped_at === engine.grades.at(-1)?.grade ? `Grade is held at ${c.capped_at}.` : `Grade can be ${c.capped_at} at best.`}><Badge tone="lock">Locked</Badge></Row>)}
      </Card>
    </>
  );
}

const JOBS = (rules: number): [string, string][] => [
  ["Intake", "Reads the papers"],
  ["Cash flow", "Works out money in and out"],
  ["Fraud", "Looks for circles and fake money"],
  ["Credit risk", "Gives the grade"],
  ["Policy", `Checks the ${rules} rules`],
  ["Structuring", "Sizes the loan"],
  ["Challenger", "Argues against the answer"],
  ["Memo writer", "Writes the memo"],
];

export function AgentsPane({ engine }: { engine: EngineView }) {
  return (
    <>
      <Head title="Agents">All of them are needed, so none can be turned off.</Head>
      <Card title="What each one does">
        <table>
          <thead><tr><th scope="col">Agent</th><th scope="col">Job</th><th scope="col">State</th></tr></thead>
          <tbody>{JOBS(engine.rules.length).map(([name, job]) => <tr key={name}><td><b>{name}</b></td><td>{job}</td><td><Badge tone="pass">Always on</Badge></td></tr>)}</tbody>
        </table>
      </Card>
    </>
  );
}
