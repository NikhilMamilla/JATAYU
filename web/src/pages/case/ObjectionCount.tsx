// K3: how many objections there are, and which of them block the loan. A memo that folds ten objections of one kind
// into one sentence must not hide how many there are. The numbers are counted from the objections of the packet; the
// open ones that block the loan are listed one by one, with no cap and no "and 3 more". Sentences from the documents
// are rendered as plain text.
import type { ObjectionView, PolicyResultView } from "../../api/types";
import { objectionSentence } from "../../lib/words";
import { Box, SourceChip } from "../../ui";
import { evidenceWord } from "../EvidencePanel";

export interface Tally {
  total: number;
  /** Open, and of the class that only leads to reject or send back ("Blocks the loan" in the objections tab). */
  openBlocking: number;
  /** Open, and an officer can answer it. */
  openNotBlocking: number;
  /** Answered, so cleared. */
  answered: number;
  /** Replaced by the objections of a newer run: still counted, so the four numbers add up to the total. */
  replaced: number;
}

export const NONE_BLOCKS = "No open objection blocks the loan.";

/** Every objection is counted in exactly one place. */
export function tally(objections: readonly ObjectionView[]): Tally {
  const out: Tally = { total: objections.length, openBlocking: 0, openNotBlocking: 0, answered: 0, replaced: 0 };
  for (const o of objections) {
    if (o.status === "OPEN") {
      if (o.blocker_class === "HARD") out.openBlocking += 1;
      else out.openNotBlocking += 1;
    } else if (o.status === "CLEARED") out.answered += 1;
    else out.replaced += 1;
  }
  return out;
}

/** The open objections that block the loan, in the order the packet has them. */
export function openBlocking(objections: readonly ObjectionView[]): ObjectionView[] {
  return objections.filter((o) => o.status === "OPEN" && o.blocker_class === "HARD");
}

export function ObjectionCount({ objections, onEvidence, rules }: { objections: readonly ObjectionView[]; onEvidence: (evIds: string[]) => void; rules?: readonly PolicyResultView[] }) {
  const t = tally(objections);
  const blocking = openBlocking(objections);
  const figures: [string, number][] = [
    ["All objections", t.total],
    ["Open, blocking the loan", t.openBlocking],
    ["Open, can be answered", t.openNotBlocking],
    ["Answered or cleared", t.answered],
  ];
  if (t.replaced > 0) figures.push(["Replaced by a newer run", t.replaced]);
  return (
    <div className="rs-count">
      <Box title="Objections">
        <dl className="figures rs-figures">
          {figures.map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        {blocking.length === 0 ? (
          <p className="rs-none">{NONE_BLOCKS}</p>
        ) : (
          <>
            <h3 className="rs-subtitle">Open and blocking the loan</h3>
            <ul className="rs-list rs-blocking">
              {blocking.map((o) => (
                <li key={o.objection_id}>
                  <span className="rs-text">{objectionSentence(o.text, rules)}</span>
                  <SourceChip evIds={o.ev_ids} noun={evidenceWord(o.ev_ids)} onOpen={onEvidence} />
                </li>
              ))}
            </ul>
          </>
        )}
      </Box>
    </div>
  );
}

/** The same count on the printed paper: one line of numbers, then every open objection that blocks the loan. */
export function PrintedObjectionCount({ objections, rules }: { objections: readonly ObjectionView[]; rules?: readonly PolicyResultView[] }) {
  const t = tally(objections);
  const blocking = openBlocking(objections);
  const replaced = t.replaced > 0 ? `, ${t.replaced} replaced by a newer run` : "";
  return (
    <section className="printout-count" aria-label="Objections counted">
      <p>
        <strong>
          {t.total} {t.total === 1 ? "objection" : "objections"}
        </strong>
        : {t.openBlocking} open and blocking the loan, {t.openNotBlocking} open that can be answered, {t.answered} answered or cleared
        {replaced}.
      </p>
      {blocking.length === 0 ? (
        <p>{NONE_BLOCKS}</p>
      ) : (
        <ol className="printout-blocking printout-objections">
          {blocking.map((o) => (
            <li key={o.objection_id}>{objectionSentence(o.text, rules)}</li>
          ))}
        </ol>
      )}
    </section>
  );
}
