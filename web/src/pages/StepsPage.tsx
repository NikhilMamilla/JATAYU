// Step by step (/cases/:caseId/steps): how the eight agents and the officer handled one case, in order. A read only.
// While the worker has the case it shows the agents at work; afterwards "Watch it again" (?watch=1) replays the run.
import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { WorkflowView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BackLink } from "../components/BackLink";
import { CaseError, ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { LIVE_STATUSES, loadCase } from "./CaseDetailPage";
import { AskButton, AskPanel, starters } from "./AskPanel";
import { EvidencePanel, holdersOf } from "./EvidencePanel";
import { AgentsAtWork } from "./steps/AgentsAtWork";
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
  const [params, setParams] = useSearchParams();
  const [codeOf, setCodeOf] = useState<string | undefined>(undefined);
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
  const caseUrl = `/cases/${encodeURIComponent(detail.case_id)}`;
  const ran = workflow.steps.some((s) => s.state === "DONE");
  const watching = live || (params.get("watch") === "1" && ran);
  const buttons = (
    <>
      {admin && <Link className="btn" to={`${caseUrl}/log`}>Behind the screen</Link>}
      {!live && ran && <Link className="btn" to="?watch=1" onClick={() => setCodeOf(undefined)}>Watch it again</Link>}
      <AskButton onOpen={() => setAsking(true)} />
    </>
  );
  return (
    <>
    <section aria-labelledby="steps-title" className="steps-page" hidden={asking || proof}>
      {error !== null && <ErrorNotice error={error} />}
      {watching ? (
        <AgentsAtWork
          key={live ? "live" : "replay"}
          workflow={workflow}
          packet={packet}
          detail={detail}
          live={live}
          covered={asking || proof}
          admin={admin}
          canDecide={session?.user.role !== "analyst"}
          onEvidence={onEvidence}
          onCode={(agent) => {
            setCodeOf(agent);
            setParams({});
          }}
        >
          {buttons}
        </AgentsAtWork>
      ) : (
        <>
          <div className="case-head">
            <BackLink to={caseUrl}>Back to case</BackLink>
            <h1 id="steps-title" className="steps-title">{detail.applicant_label ?? detail.case_id}, step by step</h1>
            <div className="case-actions">{buttons}</div>
          </div>
          <StepsView workflow={workflow} packet={packet} detail={detail} onEvidence={onEvidence} client={client} {...(admin ? { code: client } : {})} codeOf={codeOf} keys={!proof && !asking} />
        </>
      )}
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
