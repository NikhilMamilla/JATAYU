// The numbered list of sources at the end of the printed memo. Each source gets one number, also when it is used again.
// Many rows of one paper become one line with the first and the last day; a finding keeps every row of its own.
import type { EvidenceView } from "../../api/types";
import { documentName } from "../../lib/documents";
import { longDate, sourceLine } from "../EvidencePanel";

/** More rows than this from one paper are one line, except for a finding. */
const JOIN_ABOVE = 3;

export function numberSources(views: ReadonlyMap<string, EvidenceView>) {
  const texts = new Map<string, string>(); // what makes a source the same one -> its line, in the order of the numbers
  const numberOf = (key: string, text: string) => {
    if (!texts.has(key)) texts.set(key, text);
    return [...texts.keys()].indexOf(key) + 1;
  };
  return {
    numbers(evIds: readonly string[], everyRow = false): number[] {
      const rows = new Map<string, EvidenceView[]>();
      const out: number[] = [];
      for (const id of evIds) {
        const view = views.get(id);
        if (view?.kind === "T") rows.set(view.doc_id, [...(rows.get(view.doc_id) ?? []), view]);
      }
      const joined = new Set([...rows].filter(([, list]) => !everyRow && list.length > JOIN_ABOVE).map(([doc]) => doc));
      for (const id of evIds) {
        const view = views.get(id);
        if (!view) out.push(numberOf(id, `A source that could not be read (${id})`));
        else if (view.kind === "T" && joined.has(view.doc_id)) {
          const list = rows.get(view.doc_id) ?? [];
          const days = list.flatMap((v) => (v.txn_date ? [v.txn_date] : [])).sort();
          const paper = view.doc_type ? documentName(view.doc_type) : "Bank statement";
          const span = days[0] ? ` from ${longDate(days[0])} to ${longDate(days[days.length - 1] ?? days[0])}` : "";
          out.push(numberOf(`${view.doc_id}|${list.map((v) => v.ev_id).sort().join(" ")}`, `${paper}, ${list.length} rows${span}`));
        } else {
          const line = sourceLine(view) ?? `Page ${view.page}, row ${view.row}`;
          const text = view.kind === "T" && view.doc_type ? `${line}, ${documentName(view.doc_type).toLowerCase()}` : line;
          out.push(numberOf(view.kind === "T" ? id : `${view.doc_id}|${text}`, text));
        }
      }
      return [...new Set(out)];
    },
    list: () => [...texts.values()],
  };
}
