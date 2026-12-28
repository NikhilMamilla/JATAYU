// K4: how much of the memo points to evidence. "n of m factual sentences point to a source in the documents", then the
// ones that do not, each with its reason. It counts sentences that cite a place in the papers; it does not say that a
// sentence is true, so it never says "verified". A sentence that says information is missing ("Not available: ...") has
// no source by design: the writer allows that only when every fact behind it is missing. It is shown as missing, apart
// from the count, and never as unsupported. A deleted sentence is one the writer left out for lack of evidence.
// Text from the documents is rendered as plain text.
import type { CamSentenceView } from "../../api/types";
import { Box, Chip } from "../../ui";

export interface Uncited {
  sentence: CamSentenceView;
  /** DELETED: the writer left it out of the memo. KEPT: it is in the memo, and cites nothing. */
  why: "DELETED" | "KEPT";
}

export interface Coverage {
  /** Factual sentences that cite at least one source. */
  pointing: number;
  /** Factual sentences: those that cite a source, those the writer left out for lack of one, and any other without one. */
  factual: number;
  /** Factual sentences that do not point to a source. */
  uncited: Uncited[];
  /** Kept, no source, because they say that information is missing. Not factual. */
  missing: CamSentenceView[];
}

export const CAVEAT = "A source is a place in the papers. This count does not say that a sentence is true.";
/** The memo writer's template for "this could not be stated" (agents/cam_writer/planner.py, CLAIM_MISSING_EVIDENCE). */
const NOT_AVAILABLE = "Not available:";

/** Only that fixed template is missing information. Any other sentence without a source is counted as a fact with none,
 * so a fault in the writer shows up here instead of being hidden as "missing". */
export function coverage(sentences: readonly CamSentenceView[]): Coverage {
  const uncited: Uncited[] = [];
  const missing: CamSentenceView[] = [];
  let pointing = 0;
  for (const s of sentences) {
    if (s.status === "DELETED_INSUFFICIENT_EVIDENCE") uncited.push({ sentence: s, why: "DELETED" });
    else if (s.ev_ids.length > 0) pointing += 1;
    else if (s.text.startsWith(NOT_AVAILABLE)) missing.push(s);
    else uncited.push({ sentence: s, why: "KEPT" });
  }
  return { pointing, factual: pointing + uncited.length, uncited, missing };
}

function headline(c: Coverage): string {
  if (c.factual === 0) return "The memo has no factual sentence yet.";
  return `${c.pointing} of ${c.factual} factual ${c.factual === 1 ? "sentence points" : "sentences point"} to a source in the documents.`;
}

const REASON: Record<Uncited["why"], string> = {
  DELETED: "Left out of the memo: not enough evidence.",
  KEPT: "Kept in the memo, but no source is cited.",
};

/** `text`: the sentence as the memo shows it now (a line about an objection follows what is true today). */
export function EvidenceCoverage({
  sentences,
  sectionName,
  text,
}: {
  sentences: readonly CamSentenceView[];
  sectionName: (section: string) => string;
  text: (sentence: CamSentenceView) => string;
}) {
  if (sentences.length === 0) return null;
  const c = coverage(sentences);
  return (
    <div className="rs-coverage">
      <Box title="What the memo points to">
        <p className="rs-headline">{headline(c)}</p>
        {c.uncited.length > 0 && (
          <>
            <h3 className="rs-subtitle">Do not point to a source</h3>
            <ul className="rs-list rs-uncited">
              {c.uncited.map(({ sentence, why }) => (
                <li key={sentence.sentence_id}>
                  <Chip tone="stop" icon="x">
                    No source
                  </Chip>
                  <span className="rs-text">
                    {text(sentence)}{" "}
                    <span className="muted">
                      {sectionName(sentence.section)}. {REASON[why]}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
        {c.missing.length > 0 && (
          <>
            <h3 className="rs-subtitle">Say that information is missing</h3>
            <ul className="rs-list rs-missing">
              {c.missing.map((s) => (
                <li key={s.sentence_id}>
                  <Chip tone="warn" icon="circle-help">
                    Missing
                  </Chip>
                  <span className="rs-text">{text(s)}</span>
                </li>
              ))}
            </ul>
          </>
        )}
        <p className="muted rs-note">{CAVEAT}</p>
      </Box>
    </div>
  );
}
