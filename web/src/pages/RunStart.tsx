// "Run the analysis again" on the case page: shown only from INTERRUPTED (the worker stopped and the sweeper gave the
// job up, hardening item 30) and AGENT_FAILED. It calls POST /cases/{id}/runs, which queues a job; the worker runs it.
// The server checks the state again and refuses with E-API-008. Starting a run never approves anything.
import { useCallback, useState } from "react";
import { Link } from "react-router-dom";

import type { CaseStatus, RunStarted, WorkflowStep } from "../api/types";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { NO_APPLICATION } from "../lib/documents";
import { SubmitOnceButton, useIdempotencyKey } from "../lib/idempotency";

/** Narrower than the server's own list (which also has DRAFT, UPLOADED, NEEDS_DOCS and SENT_BACK): this button is a retry. */
export const RUN_AGAIN_FROM: ReadonlySet<CaseStatus> = new Set<CaseStatus>(["INTERRUPTED", "AGENT_FAILED"]);

export function canRunAgain(status: CaseStatus): boolean {
  return RUN_AGAIN_FROM.has(status);
}

/** Why the run ended early, in one line and one sentence. */
const ENDED: Partial<Record<CaseStatus, [title: string, text: string]>> = {
  INTERRUPTED: ["The analysis stopped before it finished.", "Nothing was decided. Your files are safe. You can run it again."],
  AGENT_FAILED: ["The analysis failed.", "Nothing was decided. Your files are safe. You can run it again."],
};

/** The seven parts of a run, each with the agents that do it. */
const PARTS: [name: string, agents: string[]][] = [
  ["Reading the papers", ["intake"]],
  ["Money in and out", ["cash_flow"]],
  ["Looking for fraud", ["fraud"]],
  ["Grade", ["credit_risk"]],
  ["The rules", ["policy"]],
  ["Loan size", ["structuring"]],
  ["Objections and memo", ["challenger", "cam_writer"]],
];

/** The run that is going now, as the server last told it: the page asks again every few seconds. */
export function RunGoing({ caseId, queued = false, line, steps, every }: { caseId: string; queued?: boolean; line: string; steps: readonly WorkflowStep[]; every: number }) {
  return (
    <section className="run-going" aria-labelledby="run-going-title">
      <div className="run-card run-card-warn">
        <div>
          <p className="run-card-small" role="status">{line}</p>
          <h2 id="run-going-title" className="run-card-title">{queued ? "The agents start in a moment." : "The agents are working."}</h2>
          <p>This page updates itself every {every} seconds. You can leave it and come back.</p>
        </div>
        <Link className="btn btn-main" to={`/cases/${encodeURIComponent(caseId)}/steps`}>Watch the agents work</Link>
      </div>
      {steps.length > 0 && (
        <ol className="run-parts" aria-label="How far the run is">
          {PARTS.map(([name, agents], i) => {
            const states = agents.map((a) => steps.find((s) => s.agent === a)?.state ?? "WAITING");
            const state = states.every((s) => s === "DONE") ? "Done" : states.some((s) => s === "WORKING" || s === "DONE") ? "Working" : "Waiting";
            return <li key={name} className={`run-part-${state.toLowerCase()}`}><strong>{i + 1}</strong><span>{name}</span><small>{state}</small></li>;
          })}
        </ol>
      )}
    </section>
  );
}

interface RunStartProps {
  caseId: string;
  status: CaseStatus;
  runNo?: number | null | undefined;
  /** Is a loan application here? Null when the documents could not be loaded. */
  application: boolean | null;
  client: { startRun: (caseId: string, idempotencyKey: string) => Promise<RunStarted> };
  /** Called once the server has queued the new run. */
  onStarted: (run: RunStarted) => void;
}

export function RunStart({ caseId, status, runNo, application, client, onStarted }: RunStartProps) {
  // One key per attempt: kept for a retry after a lost answer, replaced after a success or a refusal.
  const { key, reset } = useIdempotencyKey();
  const [error, setError] = useState<ApiError | null>(null);

  const start = useCallback(async () => {
    setError(null);
    try {
      const run = await client.startRun(caseId, key);
      reset();
      onStarted(run);
    } catch (err: unknown) {
      const apiError = toApiError(err);
      if (!apiError.retryable) reset();
      setError(apiError);
    }
  }, [caseId, client, key, onStarted, reset]);

  // Shown only when the case can be run again; otherwise it would take space above the decision banner.
  const [title, text] = ENDED[status] ?? [];
  if (!canRunAgain(status)) return null;
  return (
    <section className="run-again" aria-labelledby="run-again-title">
      <div className="run-card run-card-stop">
        <div>
          {runNo ? <p className="run-card-small">Run {runNo}</p> : null}
          <h2 id="run-again-title" className="run-card-title">{title}</h2>
          <p>{text}</p>
          {!application && <p><strong>{application === null ? "The documents of this case did not load. Reload the page." : NO_APPLICATION}</strong></p>}
        </div>
        <SubmitOnceButton className="btn-main" disabled={!application} onSubmit={start}>
          Run the analysis again
        </SubmitOnceButton>
      </div>
      {error && <ErrorNotice error={error} />}
    </section>
  );
}
