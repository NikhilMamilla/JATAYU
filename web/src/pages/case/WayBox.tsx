// "What would make this a yes?": only for a person who decides, while the case is open. The sentences and the sums come
// from the server. Never put them into a letter or a printed memo: they would teach a cheat what to change.
import { useEffect, useState } from "react";

import type { ApiClient } from "../../api/client";
import type { WayView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { SourceChip } from "../../ui";
import { evidenceWord } from "../EvidencePanel";

const KIND: Record<WayView["steps"][number]["kind"], string> = {
  PAPER: "Must be settled",
  STUCK: "A paper alone does not settle it",
  ANSWER: "Needs your answer",
  LOAN: "Try another loan",
  NICE: "Good to have",
};

export function WayBox({ caseId, client, onEvidence }: { caseId: string; client: Pick<ApiClient, "getWay">; onEvidence: (ids: string[]) => void }) {
  const [way, setWay] = useState<WayView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let active = true;
    client.getWay(caseId).then((w) => active && setWay(w), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client, caseId]);
  if (error) return <ErrorNotice error={error} />;
  if (!way) return null;
  return (
    <section className="box tools-way" aria-labelledby="way-title">
      <h2 id="way-title" className="box-title">What would make this a yes?</h2>
      <p className="tools-way-head">{way.headline}</p>
      {way.steps.length > 0 && (
        <ol className="tools-asks">
          {way.steps.map((s) => (
            <li key={s.text}>
              <strong>{KIND[s.kind]}: <span>{s.text}</span></strong>
              <span className="muted">{s.todo} Who: {s.who === "you" ? "you" : "the customer"}. {s.ev_ids.length > 0 && <SourceChip evIds={s.ev_ids} noun={evidenceWord(s.ev_ids)} onOpen={onEvidence} />}</span>
            </li>
          ))}
        </ol>
      )}
      {way.then && <p>{way.then}</p>}
      {way.moved.length > 0 && (
        <>
          <h3>What moved the grade</h3>
          <ul className="tools-links">{way.moved.map((m) => <li key={m}>{m}</li>)}</ul>
        </>
      )}
      <p className="muted">This is a calculation, not a promise. It is for you only: do not send it to the customer.</p>
    </section>
  );
}
