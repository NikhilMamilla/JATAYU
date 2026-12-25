// History tab (UI guide v2 page 17): the status changes as the server lists them, oldest first; the newest is marked.
import type { CaseDetail } from "../../api/types";
import { StatusChip } from "../../components/common";
import type { CaseTabProps } from "./types";

export function HistoryTab({ detail }: CaseTabProps) {
  return <StatusHistory detail={detail} />;
}

/** "21 Dec 2026, 2:19 pm". */
export function historyTime(at: string): string {
  return new Date(at).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** Also shown on its own when there is no review packet yet. */
export function StatusHistory({ detail }: { detail: CaseDetail }) {
  const last = detail.status_history.length - 1;
  return (
    <>
      <h2>Status history</h2>
      <ol className="timeline">
        {detail.status_history.map((change, index) => (
          <li
            key={`${change.status}-${change.at}`}
            className={index === last ? "timeline-newest" : undefined}
            aria-current={index === last ? "step" : undefined}
          >
            <StatusChip status={change.status} /> <time dateTime={change.at}>{historyTime(change.at)}</time>
          </li>
        ))}
      </ol>
    </>
  );
}
