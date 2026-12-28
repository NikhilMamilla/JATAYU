// An analyst reads the extracted text, never a page picture: a picture shows the full PAN and account number.
// The server refuses the picture (403); these tests check the screen does not ask for it and says why.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { EvidenceView } from "../api/types";
import { type CaseDocument, DocumentList } from "../components/DocumentList";
import { EvidencePanel } from "../pages/EvidencePanel";
import { PAGES_REFUSED, usePagePictures } from "./pagePictures";

const auth = vi.hoisted(() => ({ client: {}, session: { user: { username: "u1", role: "analyst" } } }));
vi.mock("./AuthContext", () => ({ useAuth: () => auth }));

const EV = "ev:A1B2C3:T:p002:r014";
const doc = (over: Partial<CaseDocument> = {}): CaseDocument =>
  ({ doc_id: "D-KYC", doc_type: "KYC", page_count: 1, read_status: null, holder_role: null, holder_label: null, file: "SAMPLE", ...over }) as CaseDocument;
const picture = () => vi.fn().mockResolvedValue({ blob: new Blob(["png"]), marked: false });
const evidence: EvidenceView = {
  ev_id: EV,
  case_id: "CASE-A001",
  doc_id: "CASE-A001-DOC-1",
  page: 2,
  row: 14,
  kind: "T",
  extraction_source: "pdf_text",
  confidence_pct: null,
  text_excerpt: "PAN XXXXXX234F",
  created_run_no: 1,
  synthetic: true,
};

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => "blob:page");
  URL.revokeObjectURL = vi.fn();
});
afterEach(cleanup);

function asRole(role: string) {
  auth.session.user.role = role;
}

function Probe() {
  return <p>{usePagePictures() ? "pictures" : "text only"}</p>;
}

describe("who may see page pictures", () => {
  it.each([
    ["analyst", "text only"],
    ["officer", "pictures"],
    ["admin", "pictures"],
  ])("%s: %s", (role, shown) => {
    asRole(role);
    render(<Probe />);
    expect(screen.getByText(shown)).toBeTruthy();
  });
});

describe("the documents list", () => {
  it("an analyst gets no View button and reads why", () => {
    asRole("analyst");
    const getDocumentPage = picture();
    render(<DocumentList caseId="C1" documents={[doc()]} client={{ getDocumentPage }} />);
    expect(screen.queryByRole("button", { name: /^View/ })).toBeNull();
    expect(screen.getByText(PAGES_REFUSED)).toBeTruthy();
    expect(getDocumentPage).not.toHaveBeenCalled();
  });

  it("an analyst is not told about pictures when no document has a file", () => {
    asRole("analyst");
    render(<DocumentList caseId="C1" documents={[doc({ file: null })]} client={{ getDocumentPage: picture() }} />);
    expect(screen.queryByText(PAGES_REFUSED)).toBeNull();
  });

  it("an officer still gets the View button", () => {
    asRole("officer");
    render(<DocumentList caseId="C1" documents={[doc()]} client={{ getDocumentPage: picture() }} />);
    expect(screen.getByRole("button", { name: "View KYC record" })).toBeTruthy();
    expect(screen.queryByText(PAGES_REFUSED)).toBeNull();
  });
});

describe("the evidence panel", () => {
  it("an analyst reads the extracted text and the reason; no page is asked for", async () => {
    asRole("analyst");
    const getDocumentPage = picture();
    const client = { getEvidence: vi.fn().mockResolvedValue(evidence), getDocumentPage };
    const { container } = render(<EvidencePanel client={client} caseId="CASE-A001" evIds={[EV]} onClose={() => {}} />);
    expect(await screen.findByText(PAGES_REFUSED)).toBeTruthy();
    expect(container.querySelector("pre.excerpt")?.textContent).toBe("PAN XXXXXX234F");
    expect(screen.queryByRole("img")).toBeNull();
    expect(getDocumentPage).not.toHaveBeenCalled();
  });

  it("an officer still gets the page picture", async () => {
    asRole("officer");
    const getDocumentPage = picture();
    const client = { getEvidence: vi.fn().mockResolvedValue(evidence), getDocumentPage };
    render(<EvidencePanel client={client} caseId="CASE-A001" evIds={[EV]} onClose={() => {}} />);
    await vi.waitFor(() => expect(getDocumentPage).toHaveBeenCalled());
    expect(screen.queryByText(PAGES_REFUSED)).toBeNull();
  });
});
