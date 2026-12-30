// A case the agents have not finished: what is here, what is missing, and the one thing to do next.
import { Link } from "react-router-dom";

import type { CaseDetail, WorkflowView } from "../../api/types";
import { DocumentList } from "../../components/DocumentList";
import type { PageClient } from "../../components/PageViewer";
import { missingKinds, NO_APPLICATION, REQUIRED_KINDS } from "../../lib/documents";
import { canRunAgain } from "../RunStart";

export function nextWords(status: CaseDetail["status"], workflow: WorkflowView): { title: string; text: string; button: string } {
  const missing = missingKinds(workflow.documents.map((d) => d.doc_type));
  const have = REQUIRED_KINDS.length - missing.length;
  const names = missing.map((k) => k.name).join(", ");
  if (workflow.documents.length === 0) {
    return {
      title: "Next: add the documents",
      text: `Nothing is uploaded yet. ${REQUIRED_KINDS.length} documents are mandatory: ${names}.`,
      button: "Upload documents",
    };
  }
  if (canRunAgain(status)) {
    return { title: "The documents of this case", text: names ? `Still missing: ${names}.` : "All mandatory documents are here.", button: "Add a document" };
  }
  if (status === "NEEDS_DOCS" && !missing.some((k) => k.type === "BANK_STATEMENT" || k.type === "LOAN_APPLICATION")) {
    return {
      title: "Next: start the analysis again",
      text: `The bank statement is here now. ${names ? `Still missing: ${names}. The agents can work, but the case cannot be approved without it.` : ""}`,
      button: "Go to upload and start",
    };
  }
  if (missing.length === 0) {
    return { title: "Next: start the analysis", text: "All mandatory documents are here.", button: "Go to upload and start" };
  }
  return {
    title: status === "NEEDS_DOCS" ? "Next: add what is missing" : "Next: add the rest",
    text: `${have} of ${REQUIRED_KINDS.length} mandatory documents are here. Missing: ${names}.${have > 0 && missing.some((k) => k.type === "LOAN_APPLICATION") ? ` ${NO_APPLICATION}` : ""}`,
    button: missing.length === 1 ? "Add the missing document" : "Add the missing documents",
  };
}

export function NextStep({
  detail,
  workflow,
  canUpload,
  client,
}: {
  detail: CaseDetail;
  workflow: WorkflowView;
  canUpload: boolean;
  client: Partial<PageClient>;
}) {
  const words = nextWords(detail.status, workflow);
  return (
    <section className="box next-step" aria-labelledby="next-title">
      <div className="next-head">
        <div>
          <h2 id="next-title">{words.title}</h2>
          <p>{words.text}</p>
        </div>
        {canUpload ? (
          <Link className={canRunAgain(detail.status) ? "btn" : "btn btn-main"} to={`/cases/${encodeURIComponent(detail.case_id)}/upload`}>
            {words.button}
          </Link>
        ) : (
          <p className="muted">An officer or an admin adds documents.</p>
        )}
      </div>
      {workflow.documents.length > 0 && <DocumentList documents={workflow.documents} caseId={detail.case_id} client={client} />}
    </section>
  );
}
