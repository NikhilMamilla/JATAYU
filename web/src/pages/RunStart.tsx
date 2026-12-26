// "Run the analysis again" on the case page: shown only from INTERRUPTED (the worker stopped and the sweeper gave the
// job up, hardening item 30) and AGENT_FAILED. It calls POST /cases/{id}/runs, which queues a job; the worker runs it.
// The server checks the state again and refuses with E-API-008. Starting a run never approves anything.
import { useCallback, useState } from "react";

import type { CaseStatus, RunStarted } from "../api/types";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { SubmitOnceButton, useIdempotencyKey } from "../lib/idempotency";

/** Narrower than the server's own list (which also has DRAFT, UPLOADED, NEEDS_DOCS and SENT_BACK): this button is a retry. */
export const RUN_AGAIN_FROM: ReadonlySet<CaseStatus> = new Set<CaseStatus>(["INTERRUPTED", "AGENT_FAILED"]);

export function canRunAgain(status: CaseStatus): boolean {
  return RUN_AGAIN_FROM.has(status);
}

function explain(status: CaseStatus): string {
  if (status === "INTERRUPTED") return "The last analysis stopped before it finished. Nothing was decided. You can run it again.";
  return "The last analysis failed. You can run it again.";
}

interface RunStartProps {
  caseId: string;
  status: CaseStatus;
  client: { startRun: (caseId: string, idempotencyKey: string) => Promise<RunStarted> };
  /** Called once the server has queued the new run. */
  onStarted: (run: RunStarted) => void;
}

export function RunStart({ caseId, status, client, onStarted }: RunStartProps) {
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
  if (!canRunAgain(status)) return null;
  return (
    <div className={status === "INTERRUPTED" ? "warn run-again" : "run-again"}>
      <p className={status === "INTERRUPTED" ? undefined : "muted"}>{explain(status)}</p>
      <SubmitOnceButton onSubmit={start}>
        Run the analysis again
      </SubmitOnceButton>
      {error && <ErrorNotice error={error} />}
    </div>
  );
}
