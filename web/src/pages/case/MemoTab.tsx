// Memo tab: the credit appraisal memo as today. R10: every sentence shows its evidence chips; deleted sentences are
// shown as deleted, never hidden.
import type { CaseTabProps } from "./types";
import { EvidenceChip } from "./parts";

export function MemoTab({ packet, onEvidence }: CaseTabProps) {
  const { cam } = packet;
  return (
    <>
      <h2>Credit appraisal memo (summary)</h2>
      <ul className="list">
        {cam.sentences.map((sentence) =>
          sentence.status === "DELETED_INSUFFICIENT_EVIDENCE" ? (
            <li key={sentence.sentence_id} className="muted">
              <strong>{sentence.section}:</strong> <del>{sentence.text}</del> (deleted: not enough evidence)
            </li>
          ) : (
            <li key={sentence.sentence_id}>
              <strong>{sentence.section}:</strong> {sentence.text}{" "}
              {sentence.ev_ids.length === 0 ? (
                <span className="tag">No evidence cited</span>
              ) : (
                sentence.ev_ids.map((ev) => <EvidenceChip key={ev} ev={ev} onOpen={onEvidence} />)
              )}
            </li>
          ),
        )}
      </ul>
      {cam.deleted_count > 0 && (
        <p className="muted">{cam.deleted_count} sentence(s) were deleted for lack of evidence.</p>
      )}
      {cam.limitations.length > 0 && (
        <>
          <h3>Limitations</h3>
          <ul className="list">
            {cam.limitations.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}
