// The steps on the left, the chosen step on the right. Next, Back and the arrow keys move through the case in the order
// the agents worked. While a run is going it follows the agent that is working, until the officer picks a step.
import { useEffect, useState } from "react";

import { Icon, type IconName } from "../../ui";
import { AgentBody } from "../engine/AgentBody";
import { AGENT_INFO, sizeText } from "../engine/agents";
import { checkResults } from "../engine/results";
import {
  CashFlowPanel,
  ChallengerPanel,
  FraudPanel,
  IntakePanel,
  MemoPanel,
  OfficerPanel,
  type PanelProps,
  PolicyPanel,
  RiskPanel,
  StructuringPanel,
} from "./panels";
import { briefOf } from "./brief";
import { type CodeClient, CodePanel } from "./CodePanel";
import { buildSteps, resultHidden, type Step } from "./story";

const PANELS: Record<string, (props: PanelProps) => React.JSX.Element> = {
  intake: IntakePanel,
  cash_flow: CashFlowPanel,
  fraud: FraudPanel,
  credit_risk: RiskPanel,
  policy: PolicyPanel,
  structuring: StructuringPanel,
  challenger: ChallengerPanel,
  cam_writer: MemoPanel,
  officer: OfficerPanel,
};

const NOT_YET: Record<string, string> = {
  WORKING: "This agent is working on the case now.",
  WAITING: "This agent starts when the ones before it are done.",
  NOT_RUN: "This agent did not run, because the case stopped before it.",
};

const WAIT = "This agent is done. What it found is shown when all eight are done.";
const NO_PACKET =
  "This agent is done, but there is no loan proposal in this case, so there is nothing to review. That happens when the loan application is missing or cannot be read.";

function mark(step: Step, index: number): React.ReactNode {
  if (step.state === "WORKING" && step.id !== "officer") return <Icon name="loader-circle" />;
  if (step.state !== "DONE") return index + 1;
  const icon: IconName = step.tone === "bad" ? "x" : step.tone === "warn" ? "triangle-alert" : "check";
  return <Icon name={icon} />;
}

/** The keys move the story only when nothing else is using them. */
function typing(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));
}

/** `codeOf`: the agent whose code is open first, when the page is opened from the replay. */
export function StepsView({ workflow, packet, detail, onEvidence, client, code, codeOf, keys = false }: PanelProps & { keys?: boolean; code?: CodeClient; codeOf?: string | undefined }) {
  const steps = buildSteps(workflow, packet, detail);
  const working = steps.findIndex((s) => s.state === "WORKING" && s.id !== "officer");
  const [picked, setPicked] = useState<number | null>(() => (codeOf ? steps.findIndex((s) => s.id === codeOf) : null));
  const [showCode, setShowCode] = useState(codeOf !== undefined);
  const last = steps.length - 1;
  const at = Math.min(picked ?? Math.max(working, 0), last);
  const step = steps[at];

  useEffect(() => {
    if (!keys) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.altKey || event.ctrlKey || event.metaKey || typing(event.target)) return;
      if (event.key === "ArrowRight") setPicked(Math.min(at + 1, last));
      if (event.key === "ArrowLeft") setPicked(Math.max(at - 1, 0));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [keys, at, last]);

  if (step === undefined) return null;
  const Panel = PANELS[step.id];
  const open = step.state === "DONE" || step.id === "officer" || (step.id === "intake" && step.state !== "NOT_RUN");
  const next = steps[at + 1];
  const hidden = step.state === "DONE" && resultHidden(step.id, packet);
  const brief = open && !hidden ? briefOf(step.id, { workflow, packet, detail }) : null;
  const info = AGENT_INFO.find((a) => a.id === step.id);
  return (
    <div className="steps">
      <ol className="steps-rail" aria-label="Steps">
        {steps.map((s, i) => (
          <li key={s.id} className={`steps-item steps-${s.state.toLowerCase()} steps-tone-${s.tone}`}>
            <button type="button" aria-current={i === at ? "step" : undefined} onClick={() => setPicked(i)}>
              <span className="steps-mark" aria-hidden="true">
                {mark(s, i)}
              </span>
              <span className="steps-name">{s.name}</span>
              <span className="steps-result">{s.result}</span>
            </button>
          </li>
        ))}
      </ol>
      <section className="step" aria-labelledby="step-title">
        <div className="step-top">
          <h2 id="step-title">{step.name}</h2>
          <p className="step-count">
            Step {at + 1} of {steps.length}
          </p>
          <div className="step-nav">
            <button type="button" disabled={at === 0} onClick={() => setPicked(at - 1)}>
              Back
            </button>
            {next && (
              <button type="button" className="btn-main" onClick={() => setPicked(at + 1)}>
                Next: {next.name} <Icon name="chevron-right" />
              </button>
            )}
          </div>
        </div>
        {code && (
          <div className="step-view step-view-admin" role="group" aria-label="What to show">
            <span className="step-view-tag">For the admin</span>
            <button type="button" aria-pressed={!showCode} onClick={() => setShowCode(false)}>Result</button>
            <button type="button" aria-pressed={showCode} onClick={() => setShowCode(true)}>Idea and code</button>
          </div>
        )}
        {code && showCode && <CodePanel key={`code ${step.id}`} client={code} agent={step.id} workflow={workflow} packet={packet} />}
        {!showCode && brief && (
          <dl className="step-brief">
            <div>
              <dt>Looked at</dt>
              <dd>{brief.looked}</dd>
            </div>
            <div className="step-brief-found">
              <dt>Found</dt>
              <dd>{brief.found}</dd>
            </div>
            <div>
              <dt>Next</dt>
              <dd>{brief.next}</dd>
            </div>
          </dl>
        )}
        <div className="step-body" key={step.id} hidden={showCode}>
          {hidden ? (
            <p className="step-lead">{detail.status === "AWAITING_APPROVAL" ? NO_PACKET : WAIT}</p>
          ) : open && Panel ? (
            <Panel workflow={workflow} packet={packet} detail={detail} onEvidence={onEvidence} client={client} />
          ) : (
            <p className="step-lead">{NOT_YET[step.state]}</p>
          )}
          {info && (
            <details className="step-how">
              <summary>How this agent works: {sizeText(info)}</summary>
              <AgentBody info={info} results={checkResults(step.id, workflow, packet)} />
            </details>
          )}
        </div>
      </section>
    </div>
  );
}
