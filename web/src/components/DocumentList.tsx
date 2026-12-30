// The documents of one case, once, the same on the case page and in the Intake step: what an approval needs, what is
// optional, what is here, whose account a bank statement is, and a View button. Counts are counts of what the server
// lists; whether a file could be read is the server's word.
import { useState } from "react";

import type { WorkflowView } from "../api/types";
import { PAGES_REFUSED, usePagePictures } from "../auth/pagePictures";
import { DOCUMENT_KINDS, type DocumentKind, OPTIONAL_KINDS, REQUIRED_KINDS } from "../lib/documents";
import { titleName } from "../lib/names";
import { Icon } from "../ui";
import { type PageClient, PageViewer, type Viewed } from "./PageViewer";
import { Why } from "./Why";

export type CaseDocument = WorkflowView["documents"][number];

const READ: Record<string, string> = {
  PARTIAL: "Read, but not all of it could be checked",
  NEEDS_PASSWORD: "Needs a password",
  REJECTED: "Refused by the safety check",
};

/** "The business's own", "Kavya Agencies": whose account a bank statement is. */
export function holderText(d: CaseDocument): string | null {
  if (d.doc_type !== "BANK_STATEMENT" || !d.holder_role) return null;
  if (d.holder_role === "APPLICANT") return "the business's own";
  const name = d.holder_label ? titleName(d.holder_label) : "another party";
  return d.holder_role === "PROMOTER" ? `the owner, ${name}` : name;
}

export function readText(d: CaseDocument, kind: string): string | null {
  if (d.read_status === "FAILED") return `Could not be read. Check that the right file was chosen: this must be the ${/^[A-Z][a-z]/.test(kind) ? kind.charAt(0).toLowerCase() + kind.slice(1) : kind}.`;
  return READ[d.read_status ?? ""] ?? null;
}

const SOURCE_NOTE = {
  UPLOADED: "The file that was uploaded.",
  SAMPLE: "Made by us from the demo data of this case, which was loaded, not uploaded.",
} as const;

export function DocumentList({
  documents,
  caseId,
  client,
}: {
  documents: readonly CaseDocument[];
  caseId: string;
  client?: Partial<PageClient>;
}) {
  const [viewed, setViewed] = useState<Viewed | null>(null);
  const of = (kind: DocumentKind) => documents.filter((d) => d.doc_type === kind.type);
  const here = (kinds: readonly DocumentKind[]) => kinds.filter((k) => of(k).length > 0).length;
  const others = documents.filter((d) => !DOCUMENT_KINDS.some((k) => k.type === d.doc_type));
  const banks = documents.filter((d) => d.doc_type === "BANK_STATEMENT");
  const related = banks.filter((d) => d.holder_role && d.holder_role !== "APPLICANT").map((d) => holderText(d) ?? "");
  const pictures = usePagePictures();
  const canView = pictures && client?.getDocumentPage !== undefined;

  const file = (kind: string, d: CaseDocument) => {
    const holder = holderText(d);
    const problem = readText(d, kind);
    const title = holder ? `${kind}: ${holder}` : kind;
    return (
      <li key={d.doc_id} className={d.read_status === "FAILED" || d.read_status === "REJECTED" ? "doc doc-bad" : "doc"}>
        <span className="doc-name">
          {kind}
          {holder && <span className="doc-holder"> · {holder}</span>}
          {problem && <span className="doc-problem">{problem}</span>}
        </span>
        <span className="doc-end">
          <span className="doc-here">
            <Icon name="check" /> Here
          </span>
          {canView && d.file && (
            <button
              type="button"
              className="doc-view"
              aria-label={`View ${title}`}
              onClick={() => setViewed({ docId: d.doc_id, title, note: SOURCE_NOTE[d.file as keyof typeof SOURCE_NOTE], pages: d.page_count })}
            >
              <Icon name="eye" /> View
            </button>
          )}
        </span>
      </li>
    );
  };
  const group = (title: string, kinds: readonly DocumentKind[], required: boolean) => {
    const missing = kinds.length - here(kinds);
    return (
      <section className="doc-group" aria-label={title}>
        <h3>
          {title}{" "}
          <span className={required && missing > 0 ? "doc-count doc-count-missing" : "doc-count"}>
            {here(kinds)} of {kinds.length}
          </span>
        </h3>
        <ul className="docs">
          {kinds.flatMap((kind) =>
            of(kind).length > 0
              ? of(kind).map((d) => file(kind.name, d))
              : [
                  <li key={kind.type} className={required ? "doc doc-missing" : "doc doc-absent"}>
                    <span className="doc-name">{kind.name}</span>
                    <span className="doc-state">
                      {required && <Icon name="x" />} {required ? "Missing" : "Not given"}
                    </span>
                  </li>,
                ],
          )}
        </ul>
      </section>
    );
  };
  return (
    <div className="doc-list">
      <div className="doc-groups">
        {group("Mandatory", REQUIRED_KINDS, true)}
        <div>
          {group("Optional", OPTIONAL_KINDS, false)}
          {others.length > 0 && <ul className="docs">{others.map((d) => file("Unknown document", d))}</ul>}
          {related.length > 0 && (
            <Why question={`Why ${banks.length} bank statements?`}>
              One is the business's own, and that one is mandatory. {related.join(" and ")} {related.length === 1 ? "is a party" : "are parties"} it
              pays. With their statements too, Fraud can follow the money to the end.
            </Why>
          )}
        </div>
      </div>
      {!pictures && documents.some((d) => d.file) && <p className="res-no-pictures">{PAGES_REFUSED}</p>}
      {viewed && canView && <PageViewer client={client as PageClient} caseId={caseId} doc={viewed} onClose={() => setViewed(null)} />}
    </div>
  );
}
