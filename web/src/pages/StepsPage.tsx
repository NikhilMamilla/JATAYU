// Step by step (/cases/:caseId/steps): how the eight agents and the officer handled one case, in order. A read only.
// It refreshes while the worker has the case, so an officer can watch the agents work.
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { WorkflowView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BackLink } from "../components/BackLink";
import { CaseError, ErrorNotice, StatusChip } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { LIVE_STATUSES, loadCase } from "./CaseDetailPage";
import { AskButton, AskPanel, starters } from "./AskPanel";
import { EvidencePanel, holdersOf } from "./EvidencePanel";
import { StepsView } from "./steps/StepsView";
import { Loader } from "../ui";

export const STEPS_POLL_MS = 1500;

type Loaded = Awaited<ReturnType<typeof loadCase>> & { workflow: WorkflowView };

export async function loadSteps(
  client: Pick<ApiClient, "getCase" | "getReview" | "getWorkflow">,
  caseId: string,
): Promise<Loaded> {
  // The steps first: a run that ends between the calls then still counts as going, and is read once more.
  const workflow = await client.getWorkflow(caseId);
  return { ...(await loadCase(client, caseId)), workflow };
}

export function StepsPage() {
  const { caseId = "" } = useParams();
  const { client, session } = useAuth();
  const admin = session?.user.role === "admin";
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [evidenceIds, setEvidenceIds] = useState<string[]>([]);
  const [asking, setAsking] = useState(false);
  const onEvidence = useCallback((ids: string[]) => setEvidenceIds(ids), []);

  const live = loaded === null || LIVE_STATUSES.has(loaded.workflow.status);
  useEffect(() => {
    if (!live || error !== null) return;
    let active = true;
    const timer = window.setTimeout(
      () => {
        loadSteps(client, caseId)
          .then((next) => active && setLoaded(next))
          .catch((err: unknown) => active && setError(toApiError(err)));
      },
      loaded === null ? 0 : STEPS_POLL_MS,
    );
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [client, caseId, loaded, live, error]);

  const back = (
    <BackLink to={`/cases/${encodeURIComponent(caseId)}`}>{loaded?.detail.applicant_label ?? "The case"}</BackLink>
  );
  if (error !== null && loaded === null) {
    return (
      <section>
        <BackLink />
        <CaseError error={error} />
      </section>
    );
  }
  if (loaded === null) return <Loader kind="page">Loading the steps…</Loader>;
  const { detail, packet, workflow } = loaded;
  const proof = evidenceIds.length > 0;
  return (
    <>
    <section aria-labelledby="steps-title" className="steps-page" hidden={asking || proof}>
      {back}
      <div className="steps-head">
        <h1 id="steps-title">
          {detail.applicant_label ?? detail.case_id}, {live ? "the agents at work" : "step by step"}
        </h1>
        <StatusChip status={detail.status} />
        {admin && <Link className="steps-log" to={`/cases/${encodeURIComponent(detail.case_id)}/log`}>Behind the screen</Link>}
        <AskButton onOpen={() => setAsking(true)} />
      </div>
      {error !== null && <ErrorNotice error={error} />}
      <StepsView workflow={workflow} packet={packet} detail={detail} onEvidence={onEvidence} client={client} {...(admin ? { code: client } : {})} keys={!proof && !asking} />
    </section>
    {asking && (
      <AskPanel detail={detail} client={client} questions={starters(detail.status, packet?.blocking.blocked ?? false, packet !== null)} onEvidence={onEvidence} onClose={() => setAsking(false)} hidden={proof} />
    )}
    {proof && (
      <EvidencePanel
        key={evidenceIds.join(" ")}
        client={client}
        caseId={detail.case_id}
        evIds={evidenceIds}
        onClose={() => setEvidenceIds([])}
        backTo={detail.applicant_label ?? detail.case_id}
        findings={packet?.findings ?? []}
        holders={holdersOf(workflow.documents)}
      />
    )}
    </>
  );
}
