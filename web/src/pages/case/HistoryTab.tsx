// History tab: the status changes, oldest first, as the server lists them.
import type { CaseDetail } from "../../api/types";
import { StatusChip } from "../../components/common";
import type { CaseTabProps } from "./types";

export function HistoryTab({ detail }: CaseTabProps) {
  return <StatusHistory detail={detail} />;
}

/** Also shown on its own when there is no review packet yet. */
export function StatusHistory({ detail }: { detail: CaseDetail }) {
  return (
    <>
      <h2>Status history</h2>
      <ol className="timeline">
        {detail.status_history.map((change) => (
          <li key={`${change.status}-${change.at}`}>
            <StatusChip status={change.status} /> {new Date(change.at).toLocaleString("en-IN")}
          </li>
        ))}
      </ol>
    </>
  );
}
