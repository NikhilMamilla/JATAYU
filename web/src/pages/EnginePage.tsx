// How it works (/engine): the eight agents one by one, every way a case can end, and how far each document is from real
// files. The 15 rules, the score and the rates are read from the server, which loads the files the worker decides with.
import { type ReactNode, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { EngineCard, EngineView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { OPTIONAL_KINDS, REQUIRED_KINDS } from "../lib/documents";
import { ruleValue, ruleWords } from "../lib/words";
import { Chip, Icon, panelId, tabId, Tabs, Loader, type TabItem } from "../ui";
import { rupeesText } from "./case/MoneyCircle";
import { rateText } from "./case/SummaryTab";
import { AgentBody } from "./engine/AgentBody";
import { AGENT_INFO, OUTCOMES, sizeText, WORDS } from "./engine/agents";
import { bandWords, CAPS, factorWords } from "./engine/scoreWords";

const TONE = { good: ["Goes ahead", "check"], warn: ["Needs a look", "triangle-alert"], bad: ["Stopped", "x"] } as const;

function RuleTable({ engine }: { engine: EngineView }) {
  const rules = [...engine.rules].sort((a, b) => a.rule_kind.localeCompare(b.rule_kind));
  return (
    <table className="engine-table">
      <caption>The {rules.length} rules, as they are set now</caption>
      <thead>
        <tr>
          <th scope="col">Rule</th>
          <th scope="col">Limit</th>
          <th scope="col">Kind</th>
          <th scope="col">Why it exists</th>
        </tr>
      </thead>
      <tbody>
        {rules.map((r) => (
          <tr key={r.rule_id}>
            <th scope="row">
              {ruleWords(r.rule_id)} <span className="mono">{r.rule_id}</span>
            </th>
            <td>{ruleValue({ rule_id: r.rule_id, observed_text: "", threshold_text: r.threshold_text }).limit}</td>
            <td>{r.rule_kind === "HARD" ? <Chip tone="stop">Hard</Chip> : <Chip>Soft</Chip>}</td>
            <td>{r.reason}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ScoreTable({ card, title }: { card: EngineCard; title: string }) {
  return (
    <table className="engine-table">
      <caption>{title}</caption>
      <thead>
        <tr>
          <th scope="col">Factor</th>
          <th scope="col">Most points</th>
          <th scope="col">How the points are given</th>
        </tr>
      </thead>
      <tbody>
        {card.factors.map((f) => (
          <tr key={f.factor_code}>
            <th scope="row">{factorWords(f.factor_code)}</th>
            <td className="mono">{f.max_points}</td>
            <td>
              <ul className="engine-bands">
                {f.bands.map((b) => (
                  <li key={`${b.from_text ?? ""}-${b.to_text ?? ""}`} className={b.points === f.max_points ? "engine-best" : ""}>
                    {bandWords(f.factor_code, b)} <strong>{b.points}</strong>
                  </li>
                ))}
              </ul>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Grades({ engine }: { engine: EngineView }) {
  return (
    <>
      <h3>Points become a grade, and the grade sets the rate</h3>
      <dl className="engine-grades">
        {engine.grades.map((g) => (
          <div key={g.grade}>
            <dt>{g.grade}</dt>
            <dd>{g.min_points === 0 ? "below that" : `${g.min_points} points or more`}</dd>
            <dd>{rateText(engine.rate_bps_by_grade[g.grade] ?? 0)}</dd>
          </div>
        ))}
      </dl>
      <p>
        {engine.caps.map((c) => `With ${CAPS[c.cap_code] ?? c.cap_code}, the grade is ${c.capped_at} at best.`).join(" ")} At
        least {engine.min_scored_weight_pct}% of the points must have data, or there is no grade.
      </p>
    </>
  );
}

function Settings({ id, engine }: { id: string; engine: EngineView }) {
  if (id === "policy") return <RuleTable engine={engine} />;
  if (id === "credit_risk") {
    return (
      <>
        <Grades engine={engine} />
        {engine.cards.map((card) => (
          <ScoreTable
            key={card.card_id}
            card={card}
            title={card.card_id === "standard" ? "The score, 100 points" : `The card for new businesses, ${card.best_grade} at best`}
          />
        ))}
      </>
    );
  }
  if (id === "structuring") {
    return (
      <table className="engine-table engine-small">
        <caption>The numbers it works with</caption>
        <thead><tr><th scope="col">Setting</th><th scope="col">Value</th></tr></thead>
        <tbody>
          <tr><th scope="row">Allowed times</th><td>{engine.tenures_months.join(", ")} months</td></tr>
          <tr><th scope="row">Smallest loan</th><td>{rupeesText(engine.min_loan_paise)}</td></tr>
          <tr><th scope="row">Rates by grade</th><td>{engine.grades.map((g) => `${g.grade} ${rateText(engine.rate_bps_by_grade[g.grade] ?? 0)}`).join(", ")}</td></tr>
        </tbody>
      </table>
    );
  }
  return null;
}

function Agents({ engine }: { engine: EngineView }) {
  const [at, setAt] = useState(0);
  const info = AGENT_INFO[at];
  if (info === undefined) return null;
  return (
    <>
      <ol className="engine-rail" aria-label="Agents">
        {AGENT_INFO.map((a, i) => (
          <li key={a.id}>
            <button type="button" aria-current={i === at ? "step" : undefined} onClick={() => setAt(i)}>
              <i aria-hidden="true">{i + 1}</i>
              <strong>{a.name}</strong>
              <small>{a.id === "policy" ? `${engine.rules.length} rules` : sizeText(a)}</small>
            </button>
          </li>
        ))}
        <li>
          <div className="engine-officer">
            <i aria-hidden="true">{AGENT_INFO.length + 1}</i>
            <strong>The officer</strong>
            <small>Only a person can approve</small>
          </div>
        </li>
      </ol>
      <p className="engine-hint">Press an agent to read it. Fraud can ask Cash flow to count again, and Policy checks twice: before the loan is sized and after.</p>
      <section className="engine-agent" aria-labelledby="agent-title">
        <header>
          <h2 id="agent-title">{info.name}</h2>
          <p>{info.question}</p>
        </header>
        <div className={info.checks.length % 3 === 0 ? "engine-thirds" : undefined}><AgentBody info={info} /></div>
        <div className="engine-settings">
          <Settings id={info.id} engine={engine} />
        </div>
      </section>
    </>
  );
}

function Outcomes() {
  return (
    <table className="engine-table engine-out">
      <caption className="sr-only">What can happen to a case, and what the system does</caption>
      <thead>
        <tr>
          <th scope="col">When</th>
          <th scope="col">What happens</th>
          <th scope="col">Outcome</th>
          <th scope="col">See it in</th>
        </tr>
      </thead>
      <tbody>
        {OUTCOMES.map((o) => (
          <tr key={o.when}>
            <th scope="row">
              {o.when}
            </th>
            <td>{o.then}</td>
            <td><span className={`engine-mark engine-${o.tone}`}><Icon name={TONE[o.tone][1]} size={18} /> {o.outcome ?? TONE[o.tone][0]}</span></td>
            <td>{o.example ?? "Covered by our tests"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Documents() {
  return (
    <>
      <p className="engine-lead">
        {REQUIRED_KINDS.length} documents are mandatory and {OPTIONAL_KINDS.length} are optional. We found this out by testing: we
        took one document at a time out of a good case and ran the agents again.
      </p>
      <table className="engine-table engine-docs">
        <caption className="sr-only">Every document, and why we ask for it</caption>
        <thead>
          <tr>
            <th scope="col">Document</th>
            <th scope="col">Needed?</th>
            <th scope="col">What it tells us</th>
            <th scope="col">Without it</th>
            <th scope="col">From an upload today</th>
          </tr>
        </thead>
        <tbody>
          {[...REQUIRED_KINDS, ...OPTIONAL_KINDS].map((d) => (
            <tr key={d.type}>
              <th scope="row">{d.name}</th>
              <td>{d.required ? <Chip>Mandatory</Chip> : <Chip tone="muted">Optional</Chip>}</td>
              <td>{d.tells}</td>
              <td>{d.without}</td>
              <td>{d.uploads}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="engine-note">
        Only Intake deals with layouts. The agents after it work on rows and figures, so a new layout changes one reader and
        nothing else. We drew every file here ourselves; no real bank's file has been tried yet, and scans and photos are not
        read. The limits, points and rates are our own, not a bank's.
      </p>
    </>
  );
}

function Words() {
  return (
    <table className="engine-table engine-words">
      <caption className="sr-only">Words you will meet</caption>
      <thead><tr><th scope="col">Word</th><th scope="col">What it means</th></tr></thead>
      <tbody>
        {WORDS.map(([word, meaning]) => (
          <tr key={word}>
            <th scope="row">{word}</th>
            <td>{meaning}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const TABS: TabItem[] = [
  { id: "agents", icon: "network", label: "The eight agents" },
  { id: "documents", icon: "file-text", label: "The documents", count: REQUIRED_KINDS.length + OPTIONAL_KINDS.length },
  { id: "outcomes", icon: "branch", label: "Every way a case can go", count: OUTCOMES.length },
  { id: "words", icon: "book", label: "Words" },
];

export function EnginePage() {
  const { client } = useAuth();
  const [engine, setEngine] = useState<EngineView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [tab, setTab] = useState("agents");
  useEffect(() => {
    let active = true;
    client
      .getEngine()
      .then((view) => active && setEngine(view))
      .catch((err: unknown) => active && setError(toApiError(err)));
    return () => {
      active = false;
    };
  }, [client]);

  if (error !== null) return <ErrorNotice error={error} />;
  if (engine === null) return <Loader kind="page">Reading the rules…</Loader>;
  const panels: Record<string, ReactNode> = { agents: <Agents engine={engine} />, documents: <Documents />, outcomes: <Outcomes />, words: <Words /> };
  return (
    <section aria-labelledby="engine-title" className="engine">
      <div className="page-head fool-head">
        <h1 id="engine-title">How it works</h1>
        <p>Eight agents work in order, and each figure keeps its source. What cannot be checked is reported, never guessed.</p>
        <p>
          <Link to="/results">Test results: what our checks caught and what they missed</Link>
        </p>
      </div>
      <Tabs tabs={TABS} active={tab} onChange={setTab} label="How it works" />
      {TABS.map((t) => (
        <div key={t.id} id={panelId(t.id)} role="tabpanel" aria-labelledby={tabId(t.id)} hidden={t.id !== tab} className="engine-panel">
          {panels[t.id]}
        </div>
      ))}
    </section>
  );
}
