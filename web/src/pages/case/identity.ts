// The shape of the identity numbers, for the Document checks panel (H5). Read only from the printed values the case
// already cites (the KYC match and Udyam checks of the credit step). No new finding, no score change, no lookup: only
// the shape of each number. The GSTIN check character is not looked at on purpose (our made-up GSTINs do not carry a
// valid one), the same as agents/credit_risk/identity.py.
import type { EvidenceView } from "../../api/types";
import type { Word } from "./integrity";

/** The metrics whose evidence holds the printed PAN, the name and the Udyam number. */
export const IDENTITY_METRICS = ["KYC_MATCH", "UDYAM_VALID"] as const;

/** 4th character of a PAN: the kind of holder (the same table as the credit step's PAN_HOLDER_TYPES). */
export const PAN_HOLDER: Readonly<Record<string, string>> = {
  P: "a person",
  C: "a company",
  H: "a Hindu undivided family",
  F: "a firm or LLP",
  A: "an association of persons",
  T: "a trust",
  B: "a body of individuals",
  L: "a local authority",
  J: "an artificial juridical person",
  G: "the government",
};

/** What a name ending says about the kind of business, and the PAN letter that kind has. Checked in this order. */
const NAME_ENDINGS: readonly { pattern: RegExp; ending: string; letter: string }[] = [
  { pattern: /\b(LLP|LIMITED LIABILITY PARTNERSHIP)$/, ending: "LLP", letter: "F" },
  { pattern: /\b(PRIVATE LIMITED|PVT\.? LTD\.?|LIMITED|LTD\.?)$/, ending: "Limited", letter: "C" },
  { pattern: /\bTRUST$/, ending: "Trust", letter: "T" },
  { pattern: /\bHUF$/, ending: "HUF", letter: "H" },
];

const PAN_SHAPE = /^[A-Z]{5}[0-9]{4}[A-Z]$/;
/** How the server shows a PAN to an analyst: only the last 4 characters (api/masking.py). */
const PAN_MASKED = /^X{6}[0-9]{3}[A-Z]$/;
const UDYAM_SHAPE = /^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$/;
/** Papers whose evidence text for a PAN is the printed value. */
const PAN_PAPERS = ["KYC", "LOAN_APPLICATION", "UDYAM", "BUREAU_REPORT"] as const;

export interface Note {
  id: "pan" | "udyam";
  name: string;
  word: Word;
  why: string;
  ev: string[];
}

type Item = Pick<EvidenceView, "ev_id" | "doc_type" | "field_name" | "text_excerpt">;

/** Trimmed and upper-cased; anything but printable ASCII stays in, so a look-alike letter fails the shape. */
const canonical = (text: string) => text.trim().replace(/[a-z]/g, (c) => c.toUpperCase());

function first(items: readonly Item[], field: string, papers: readonly string[]): Item | undefined {
  for (const paper of papers) {
    const found = items.find((i) => i.field_name === field && i.doc_type === paper && i.text_excerpt.trim() !== "");
    if (found) return found;
  }
  return undefined;
}

export function panNote(items: readonly Item[]): Note {
  const name = "Shape of the PAN";
  const pan = first(items, "pan", PAN_PAPERS);
  if (!pan) return { id: "pan", name, word: "Not checked", why: "No PAN was read from the papers.", ev: [] };
  const ev = [pan.ev_id];
  const value = canonical(pan.text_excerpt);
  if (PAN_MASKED.test(value)) return { id: "pan", name, word: "Not checked", why: "Your role sees only the last 4 characters of the PAN, so its shape is not looked at here.", ev };
  if (!PAN_SHAPE.test(value)) return { id: "pan", name, word: "Look at this", why: "The PAN does not have the shape of a PAN: five letters, four digits and one letter.", ev };
  const letter = value.charAt(3);
  const holder = PAN_HOLDER[letter];
  if (!holder) return { id: "pan", name, word: "Look at this", why: `The 4th letter of the PAN is ${letter}, which no kind of holder has.`, ev };
  const said = `The 4th letter of the PAN is ${letter}, the letter of ${holder}.`;
  const named = first(items, "name", ["KYC"]) ?? first(items, "applicant_name", ["LOAN_APPLICATION"]);
  const upper = named ? canonical(named.text_excerpt).replace(/[\s.]+$/, "") : "";
  const kind = NAME_ENDINGS.find((k) => k.pattern.test(upper));
  if (!named || !kind) return { id: "pan", name, word: "Could not tell", why: `${said} The name does not say what kind of business it is, so we could not tell whether the letter fits.`, ev };
  const both = [...ev, named.ev_id];
  if (kind.letter === letter) return { id: "pan", name, word: "Passed", why: `${said} It fits a name that ends in ${kind.ending}.`, ev: both };
  return { id: "pan", name, word: "Look at this", why: `${said} A name that ends in ${kind.ending} is ${PAN_HOLDER[kind.letter]}, whose PAN has the letter ${kind.letter}.`, ev: both };
}

export function udyamNote(items: readonly Item[]): Note {
  const name = "Shape of the Udyam number";
  const udyam = first(items, "registration_number", ["UDYAM"]);
  if (!udyam) return { id: "udyam", name, word: "Not checked", why: "No Udyam number was read from the papers.", ev: [] };
  const ev = [udyam.ev_id];
  if (UDYAM_SHAPE.test(canonical(udyam.text_excerpt))) return { id: "udyam", name, word: "Passed", why: "The Udyam number has the right shape: UDYAM, two letters, two digits and seven digits.", ev };
  return { id: "udyam", name, word: "Look at this", why: "The Udyam number does not have the shape UDYAM, two letters, two digits and seven digits.", ev };
}

/** The evidence ids to read: those of the identity metrics, at most 50 (one batch). */
export function identityIds(metrics: readonly { code: string; ev_ids: readonly string[] }[]): string[] {
  const ids = metrics.filter((m) => (IDENTITY_METRICS as readonly string[]).includes(m.code)).flatMap((m) => m.ev_ids);
  return [...new Set(ids)].slice(0, 50);
}

export const SHAPE_NOTE = "Only the shape of each number is looked at here, not any government record.";
