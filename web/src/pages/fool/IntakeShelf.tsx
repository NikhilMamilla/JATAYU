// The files on Intake's desk, one card each. Everything on a card is what the server read from that file.
import { documentName } from "../../lib/documents";
import { ErrorNotice } from "../../components/common";
import { Icon } from "../../ui";
import type { Paper, Role } from "./intake";
import { usable } from "./intake";

const WARN: [RegExp, string][] = [
  [/^HIDDEN_TEXT/, "Holds text people can't see"],
  [/^INJECTION/, "Holds a sentence that gives the system an order"],
  [/^(ACTIVE|EMBEDDED|JAVASCRIPT|LAUNCH|OPEN)/, "Holds a script or another file"],
  [/^SCAN_INCOMPLETE/, "Not every part could be scanned"],
];
/** The warnings in words, each once. A kind without words here is some other sign that the file was changed. */
export function warningWords(kinds: readonly string[]): string[] {
  return [...new Set(kinds.map((k) => WARN.find(([is]) => is.test(k))?.[1] ?? "Looks changed after it was made"))];
}

const STATE: Record<Paper["state"], string> = { waiting: "Waiting", reading: "Intake is reading it", read: "Read", sending: "Going into the case", sent: "In the case", "left out": "Left out" };

function Kind({ p }: { p: Paper }) {
  const f = p.found;
  if (!f) return null;
  if (f.error_code) return <p className="paper-kind">{f.error_code === "E-UPL-003" ? "Locked with a password" : "Can't be opened as a PDF"}</p>;
  if (!usable(p)) return <p className="paper-kind">Not sure what this is{f.doc_type !== "UNKNOWN" && `. The nearest is ${documentName(f.doc_type).toLowerCase()}, with ${f.points} points`}</p>;
  return (
    <>
      <p className="paper-kind">{documentName(f.doc_type)}</p>
      <p className="paper-why">
        {f.points} points{f.next_best ? `. Next: ${documentName(f.next_best)}, ${f.next_points}` : ", nothing else fits"}
      </p>
      {f.name && <p className="paper-name">{f.name}</p>}
      {f.period && <p className="paper-why">{f.period.join(" to ")}</p>}
      {warningWords(f.warnings).map((w) => <p key={w} className="paper-warn"><Icon name="triangle-alert" /> {w}</p>)}
    </>
  );
}

/** `form`: the form the IFSC boxes belong to, so that they are checked when it is sent. */
export function IntakeShelf({ papers, form, onRole, onIfsc, onRemove }: { papers: readonly Paper[]; form?: string; onRole?: (id: number, role: Role) => void; onIfsc?: (id: number, ifsc: string) => void; onRemove?: (id: number) => void }) {
  if (papers.length === 0) return null;
  const read = papers.filter((p) => p.found).length;
  return (
    <section className="fool-box shelf" aria-labelledby="shelf-title">
      <h2 id="shelf-title">Intake: {read} of {papers.length} files read</h2>
      <p className="muted">Nobody told it what these files are. It reads each one and decides.</p>
      <ul>
        {papers.map((p) => (
          <li key={p.id} className={`paper paper-${p.state.replace(" ", "-")}${p.found && !usable(p) ? " paper-unsure" : ""}${p.found?.warnings.length ? " paper-warned" : ""}`}>
            <p className="paper-file"><Icon name="file-text" /> <span>{p.fileName}</span></p>
            <Kind p={p} />
            {p.error && <ErrorNotice error={p.error} />}
            {onRole && p.found?.doc_type === "BANK_STATEMENT" && usable(p) && (
              <label>Whose account is it?
                <select value={p.role ?? "APPLICANT"} onChange={(e) => onRole(p.id, e.target.value as Role)}>
                  <option value="APPLICANT">The business itself</option><option value="PROMOTER">Its owner</option><option value="RELATED_ENTITY">A company it deals with</option><option value="OTHER">Somebody else</option>
                </select>
              </label>
            )}
            {onIfsc && p.found?.doc_type === "BANK_STATEMENT" && usable(p) && !p.found.ifsc && (
              <label>Bank IFSC, if you know it<input form={form} value={p.ifsc ?? ""} maxLength={11} placeholder="HDFC0001234" pattern="[A-Za-z]{4}0[A-Za-z0-9]{6}" title="Four letters, a zero, then six letters or digits" onChange={(e) => onIfsc(p.id, e.target.value)} /></label>
            )}
            <p className="paper-state">
              {(p.state === "reading" || p.state === "sending") && <Icon name="loader-circle" />} {p.found && !usable(p) && p.state === "read" ? "Will be left out" : STATE[p.state]}
              {onRemove && <button type="button" className="linklike" onClick={() => onRemove(p.id)}>Remove</button>}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
