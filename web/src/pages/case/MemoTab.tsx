// Memo tab (UI guide v2, page 17): the credit appraisal memo grouped by section in plain words, in a serif face, with
// one source chip on each sentence. R10: a sentence with no source says "No evidence cited"; a deleted sentence stays
// visible as deleted, never hidden. Each sentence keeps its exact text inside ul.list li, as plain text (R11).
import type { ReactNode } from "react";

import type { CamSentenceView, ObjectionView } from "../../api/types";
import { MEMO_LATER, memoLine, saysMore } from "../../lib/memoLine";
import { SourceChip } from "../../ui";
import { evidenceWord } from "../EvidencePanel";
import { EvidenceCoverage } from "./EvidenceCoverage";
import { ObjectionCount } from "./ObjectionCount";
import type { CaseTabProps } from "./types";

/** The memo writer's section keys (agents/cam_writer/claims.py) in words; "Fraud checks" as on page 17. */
const SECTION_WORDS: Record<string, string> = {
  applicant: "Applicant",
  cash_flow: "Cash flow",
  fraud: "Fraud checks",
  credit_risk: "Credit risk",
  policy: "Policy",
  proposal: "Proposed loan",
  objections: "Objections",
  missing: "Missing information",
};

/** A section key in words; an unknown key reads as a sentence ("new_section" becomes "New section"). */
export function sectionWords(section: string): string {
  const known = SECTION_WORDS[section];
  if (known) return known;
  const spaced = section.replace(/_/g, " ").trim();
  return spaced ? spaced.charAt(0).toUpperCase() + spaced.slice(1) : "Other";
}

/** Sentences grouped by section, sections in the order they first appear, sentences in the server's order. */
function bySection(sentences: readonly CamSentenceView[]): [string, CamSentenceView[]][] {
  const groups = new Map<string, CamSentenceView[]>();
  for (const s of sentences) {
    const list = groups.get(s.section);
    if (list) list.push(s);
    else groups.set(s.section, [s]);
  }
  return [...groups.entries()];
}

/** `objections`: the ones on this screen, which can be newer than the packet's while an answer has just been typed. */
export function MemoTab({ packet, detail, onEvidence, print, objections }: CaseTabProps & { print?: ReactNode; objections?: readonly ObjectionView[] }) {
  const { cam } = packet;
  const now = (s: CamSentenceView) => memoLine(s.text, packet.objections ?? [], detail.status);
  return (
    <div className="memo">
      <div className="card-head">
        <h2>Credit appraisal memo (summary)</h2>
        {cam.sentences.some((s) => s.status === "OK") && print}
      </div>
      <ObjectionCount objections={objections ?? packet.objections ?? []} onEvidence={onEvidence} rules={packet.policy_results} />
      <EvidenceCoverage sentences={cam.sentences} sectionName={sectionWords} text={(s) => now(s)} />
      {!cam.sentences.some((s) => s.status === "OK") && <p className="muted">There is no memo yet, so there is nothing to print.</p>}
      {saysMore(cam.sentences.map((s) => s.text), packet.objections ?? [], detail.status) && <p className="muted">{MEMO_LATER}</p>}
      {bySection(cam.sentences).map(([section, sentences]) => (
        <section key={section} className="memo-section" aria-label={sectionWords(section)}>
          <h3>{sectionWords(section)}</h3>
          <ul className="list">
            {sentences.map((sentence) => (
              <MemoSentence key={sentence.sentence_id} sentence={sentence} text={now(sentence)} onEvidence={onEvidence} />
            ))}
          </ul>
        </section>
      ))}
      {cam.deleted_count > 0 && (
        <p className="muted">{cam.deleted_count} sentence(s) were deleted for lack of evidence.</p>
      )}
      {cam.limitations.length > 0 && (
        <section className="memo-section memo-limits" aria-label="Limitations">
          <h3>Limitations</h3>
          <ul className="list">
            {cam.limitations.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function MemoSentence({ sentence, text, onEvidence }: { sentence: CamSentenceView; text: string; onEvidence: (evIds: string[]) => void }) {
  if (sentence.status === "DELETED_INSUFFICIENT_EVIDENCE") {
    return (
      <li className="memo-deleted muted">
        <del className="memo-text">{sentence.text}</del> <span>(deleted: not enough evidence)</span>
      </li>
    );
  }
  return (
    <li>
      <span className="memo-text">{text}</span>{" "}
      {sentence.ev_ids.length === 0 ? (
        <span className="tag">No evidence cited</span>
      ) : (
        <SourceChip evIds={sentence.ev_ids} noun={evidenceWord(sentence.ev_ids)} onOpen={onEvidence} />
      )}
    </li>
  );
}
