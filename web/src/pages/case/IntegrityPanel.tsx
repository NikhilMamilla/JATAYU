// "Document checks": one row for each document, one word for each check. Built from what the case already sends; it
// asks the server only which document an evidence id belongs to. A read only: it decides nothing.
import { useEffect, useMemo, useState } from "react";

import type { ApiClient } from "../../api/client";
import type { BriefView, ReviewPacket, WorkflowView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { holderText } from "../../components/DocumentList";
import { type ApiError, toApiError } from "../../errors";
import { documentName } from "../../lib/documents";
import { Chip, type ChipTone, Loader } from "../../ui";
import { identityIds, type Note, panNote, SHAPE_NOTE, udyamNote } from "./identity";
import { CHECKS, type Cell, checksFor, fileOf, idsToLookUp, type Word } from "./integrity";

const TONE: Record<Word, ChipTone> = { Passed: "pass", "Look at this": "warn", "Could not tell": "neutral", "Not checked": "muted" };
export const FOOTER = "These checks show whether the papers agree with themselves and with each other. They do not prove the papers are genuine.";

type Lookup = { kind: "loading" } | { kind: "ready"; docOfFile: Map<string, string> } | { kind: "error"; error: ApiError };

export function IntegrityPanel({
  caseId,
  workflow,
  packet,
  brief,
  client,
  onEvidence,
}: {
  caseId: string;
  workflow: WorkflowView;
  packet: ReviewPacket | null;
  brief: BriefView | null;
  client: Pick<ApiClient, "getEvidenceList">;
  onEvidence: (ids: string[]) => void;
}) {
  const ids = useMemo(() => (packet ? idsToLookUp(packet.findings, brief?.reuse ?? []).slice(0, 50) : []), [packet, brief]);
  const [lookup, setLookup] = useState<Lookup>({ kind: "loading" });

  useEffect(() => {
    let active = true;
    if (ids.length === 0) {
      setLookup({ kind: "ready", docOfFile: new Map() });
      return;
    }
    setLookup({ kind: "loading" });
    client.getEvidenceList(caseId, ids).then(
      (batch) => {
        const docOfFile = new Map<string, string>();
        for (const item of batch.items) {
          const file = fileOf(item.ev_id);
          if (file) docOfFile.set(file, item.doc_id);
        }
        if (active) setLookup({ kind: "ready", docOfFile });
      },
      (err: unknown) => active && setLookup({ kind: "error", error: toApiError(err) }),
    );
    return () => {
      active = false;
    };
  }, [caseId, client, ids]);

  const body = () => {
    if (workflow.documents.length === 0) return <p className="muted">No document has been added to this case yet.</p>;
    if (packet === null) return <p className="muted">The checks are shown once the agents have read the papers.</p>;
    if (lookup.kind === "loading") return <Loader>Reading which paper each finding is about</Loader>;
    if (lookup.kind === "error") return <ErrorNotice error={lookup.error} />;
    const facts = {
      findings: packet.findings,
      reuse: brief ? brief.reuse : null,
      docOfFile: lookup.docOfFile,
      stepsDone: new Set(workflow.steps.filter((s) => s.state === "DONE").map((s) => s.agent)),
      ofType: workflow.documents.reduce((m, d) => m.set(d.doc_type, (m.get(d.doc_type) ?? 0) + 1), new Map<string, number>()),
      documents: workflow.documents,
      unsure: new Set(packet.metrics.filter((m) => m.status !== "OK").map((m) => m.code)),
    };
    return (
      <>
        <div className="ig-scroll" role="region" aria-label="Table of the document checks" tabIndex={0}>
          <table className="ig-table">
            <caption className="sr-only">Each check for each document</caption>
            <thead>
              <tr>
                <th scope="col">Document</th>
                {CHECKS.map((c) => <th key={c.id} scope="col">{c.name}</th>)}
              </tr>
            </thead>
            <tbody>
              {workflow.documents.map((doc) => {
                const cells = checksFor(doc, facts);
                const kind = documentName(doc.doc_type);
                const holder = holderText(doc);
                const name = holder ? `${kind}: ${holder}` : kind;
                return (
                  <tr key={doc.doc_id}>
                    <th scope="row">
                      {kind}
                      {holder && <span className="ig-holder muted"> {holder}</span>}
                    </th>
                    {CHECKS.map((c) => <td key={c.id}><Check cell={cells[c.id]} label={`${c.name}, ${name}`} onEvidence={onEvidence} /></td>)}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <IdentityNotes caseId={caseId} packet={packet} client={client} onEvidence={onEvidence} />
      </>
    );
  };

  return (
    <section className="box ig-panel" aria-labelledby="ig-title">
      <h2 id="ig-title" className="box-title">Document checks</h2>
      {body()}
      <p className="muted ig-foot">{FOOTER}</p>
    </section>
  );
}

type Notes = { kind: "loading" } | { kind: "ready"; notes: Note[] } | { kind: "error"; error: ApiError };

/** The shape of the PAN and of the Udyam number, from the printed values the credit step cites. Its own read, so a
 * failure here leaves the table above as it is. */
function IdentityNotes({
  caseId,
  packet,
  client,
  onEvidence,
}: {
  caseId: string;
  packet: ReviewPacket;
  client: Pick<ApiClient, "getEvidenceList">;
  onEvidence: (ids: string[]) => void;
}) {
  const ids = useMemo(() => identityIds(packet.metrics), [packet]);
  const [state, setState] = useState<Notes>({ kind: "loading" });

  useEffect(() => {
    let active = true;
    const done = (items: Parameters<typeof panNote>[0]) => active && setState({ kind: "ready", notes: [panNote(items), udyamNote(items)] });
    if (ids.length === 0) {
      done([]);
      return;
    }
    setState({ kind: "loading" });
    client.getEvidenceList(caseId, ids).then(
      (batch) => done(batch.items),
      (err: unknown) => active && setState({ kind: "error", error: toApiError(err) }),
    );
    return () => {
      active = false;
    };
  }, [caseId, client, ids]);

  return (
    <div className="ig-ids">
      <h3 className="ig-ids-title">Shape of the numbers</h3>
      {state.kind === "loading" && <Loader>Reading the PAN and the Udyam number</Loader>}
      {state.kind === "error" && <ErrorNotice error={state.error} />}
      {state.kind === "ready" && (
        <ul className="ig-ids-list">
          {state.notes.map((n) => (
            <li key={n.id}>
              <Check cell={n} label={n.name} onEvidence={onEvidence} />
              <span className="ig-ids-name">{n.name}</span>
              <span className="muted" aria-hidden="true">{n.why}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="muted">{SHAPE_NOTE}</p>
    </div>
  );
}

function Check({ cell, label, onEvidence }: { cell: Cell; label: string; onEvidence: (ids: string[]) => void }) {
  const chip = <Chip tone={TONE[cell.word]}>{cell.word}</Chip>;
  return (
    <span className="ig-cell" title={cell.why}>
      {cell.ev.length > 0 ? (
        <button type="button" className="ig-open" aria-label={`${cell.word}: ${label}. ${cell.why} Show the source.`} onClick={() => onEvidence(cell.ev)}>
          {chip}
        </button>
      ) : (
        chip
      )}
      <span className="sr-only"> {cell.why}</span>
    </span>
  );
}
