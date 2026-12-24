// "Delete this case": only while nothing was decided and nothing is running (the server checks both again). The case
// leaves the list; the audit trail keeps a record of who removed it and when.
import { useState } from "react";

import type { CaseDetail } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { ConfirmBox } from "../../components/ConfirmBox";
import { type ApiError, toApiError } from "../../errors";

export interface DeleteClient {
  removeCase(caseId: string): Promise<void>;
}

const BUSY: ReadonlySet<CaseDetail["status"]> = new Set<CaseDetail["status"]>(["QUEUED", "RUNNING", "APPROVED", "REJECTED", "SENT_BACK"]);

export function canDelete(detail: CaseDetail): boolean {
  return !BUSY.has(detail.status) && !detail.last_decision;
}

export function DeleteCase({ detail, client, onDeleted }: { detail: CaseDetail; client: DeleteClient; onDeleted: () => void }) {
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  if (!canDelete(detail)) return null;
  const name = detail.applicant_label ?? detail.case_id;
  return (
    <>
      {!asking && (
        <button type="button" className="linklike delete-link" onClick={() => setAsking(true)}>
          Delete case
        </button>
      )}
      {asking && (
        <ConfirmBox
          title={`Delete ${name}?`}
          yes="Yes, delete it"
          no="Keep it"
          danger
          onNo={() => setAsking(false)}
          onYes={async () => {
            setError(null);
            try {
              await client.removeCase(detail.case_id);
              onDeleted();
            } catch (err: unknown) {
              setError(toApiError(err));
            }
          }}
        >
          <p>The case leaves the list and cannot be opened again. The audit trail keeps a record of who deleted it.</p>
          {error && <ErrorNotice error={error} />}
        </ConfirmBox>
      )}
    </>
  );
}
