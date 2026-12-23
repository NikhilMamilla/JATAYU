// T-UI-75..: the upload screen's document checklist and layout (guide page 18). The checklist shows only what this
// screen knows: the files uploaded in this visit. It never says a document was read or verified.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { FinalisedView } from "../api/types";
import { StubUploadClient, type UploadClient } from "../upload/uploadClient";
import { UploadPage } from "./UploadPage";

const auth = vi.hoisted(() => ({ bearer: crypto.randomUUID() }));
vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ client: {}, session: { token: auth.bearer, user: { username: "u1", role: "officer" } } }),
}));

const encoder = new TextEncoder();
const pdf = () =>
  new File([encoder.encode("%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n%%EOF\n")], "x.pdf", { type: "application/pdf" });

function view(docType: FinalisedView["document"]["doc_type"], duplicate = false): FinalisedView {
  return {
    document: { doc_id: "DOC-1", case_id: "CASE-A001", sha256: "a".repeat(64), doc_type: docType, page_count: 2, size_bytes: 10 },
    duplicate,
    session: { session_id: "UPL-1", state: "VERIFIED" },
  } as unknown as FinalisedView;
}

function fakeClient(done: FinalisedView): UploadClient {
  return {
    createUpload: vi.fn().mockResolvedValue({ session_id: "UPL-1", chunk_count: 1, chunk_size_bytes: 5242880 }),
    putChunk: vi.fn().mockResolvedValue({ session_id: "UPL-1", index: 0, accepted: true, error_code: null }),
    finaliseUpload: vi.fn().mockResolvedValue(done),
    submitPassword: vi.fn(),
  };
}

function renderPage(client: UploadClient) {
  return render(
    <MemoryRouter initialEntries={["/cases/CASE-A001/upload"]}>
      <Routes>
        <Route path="/cases/:caseId/upload" element={<UploadPage uploadClient={client} />} />
      </Routes>
    </MemoryRouter>,
  );
}

function rowFor(name: string): HTMLElement {
  return screen.getByText(name, { selector: ".checklist-name" }).closest("li") as HTMLElement;
}

beforeEach(() => window.localStorage.clear());

describe("upload checklist", () => {
  it("T-UI-75 lists every document type on the left, each not uploaded at the start, and the form on the right", () => {
    renderPage(new StubUploadClient());
    const list = document.querySelector(".checklist") as HTMLElement;
    expect(list).toBeTruthy();
    expect(within(list).getAllByRole("listitem")).toHaveLength(9);
    for (const name of [
      "Bank statement",
      "GST return (GSTR-1)",
      "GST return (GSTR-3B)",
      "Income tax return",
      "Financial statements",
      "KYC record",
      "Udyam certificate",
      "Credit bureau report",
      "Loan application",
    ]) {
      const status = rowFor(name).querySelector(".checklist-status")?.textContent ?? "";
      expect(status).toContain(name === "Bank statement" ? "Needs account details" : "Not uploaded");
    }
    expect(document.querySelector(".upload-layout > .upload-side > .checklist")).toBeTruthy();
    expect(document.querySelector(".upload-layout > .upload-main #slot")).toBeTruthy();
  });

  it("T-UI-76 a bank statement with complete details no longer needs them; with none it does", async () => {
    renderPage(new StubUploadClient());
    expect(rowFor("Bank statement").textContent).toContain("Needs account details");
    await userEvent.selectOptions(screen.getByLabelText("Whose account"), "APPLICANT");
    await userEvent.selectOptions(screen.getByLabelText("Account type"), "CURRENT");
    await userEvent.type(screen.getByLabelText("Account holder"), "Acme Traders");
    await userEvent.type(screen.getByLabelText("Bank IFSC"), "HDFC0001234");
    expect(rowFor("Bank statement").textContent).toContain("Not uploaded");
    expect(rowFor("Bank statement").textContent).not.toContain("Needs account details");
  });

  it("T-UI-77 after an upload in this visit the row says Uploaded, and only that row", async () => {
    renderPage(fakeClient(view("KYC")));
    await userEvent.selectOptions(screen.getByLabelText("Document"), "KYC");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    expect(rowFor("KYC record").textContent).toContain("Uploaded");
    expect(rowFor("Udyam certificate").textContent).toContain("Not uploaded");
  });

  it("T-UI-78 the row stays Uploaded when the officer chooses to upload another document", async () => {
    renderPage(fakeClient(view("KYC")));
    await userEvent.selectOptions(screen.getByLabelText("Document"), "KYC");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await userEvent.click(await screen.findByRole("button", { name: "Upload another document" }));
    expect(rowFor("KYC record").textContent).toContain("Uploaded");
  });

  it("T-UI-79 a file that was already in the case counts as uploaded too", async () => {
    renderPage(fakeClient(view("UDYAM", true)));
    await userEvent.selectOptions(screen.getByLabelText("Document"), "UDYAM");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    expect(rowFor("Udyam certificate").textContent).toContain("Uploaded");
  });

  it("T-UI-80 the checklist never says a document was read, verified, parsed or analysed", async () => {
    renderPage(fakeClient(view("KYC")));
    await userEvent.selectOptions(screen.getByLabelText("Document"), "KYC");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    const text = (document.querySelector(".checklist") as HTMLElement).textContent ?? "";
    expect(text).not.toMatch(/\bread\b|verified|parsed|analys|stored/i);
  });

  it("T-UI-81 the Upload button says why it is disabled, beside it", async () => {
    renderPage(new StubUploadClient());
    const button = screen.getByRole("button", { name: "Upload" }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(screen.getByText("Fill in the account details first.")).toBeTruthy();
    await userEvent.selectOptions(screen.getByLabelText("Whose account"), "APPLICANT");
    await userEvent.selectOptions(screen.getByLabelText("Account type"), "CURRENT");
    await userEvent.type(screen.getByLabelText("Account holder"), "Acme Traders");
    await userEvent.type(screen.getByLabelText("Bank IFSC"), "HDFC0001234");
    expect(screen.getByText("Choose a PDF file first.")).toBeTruthy();
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    expect((screen.getByRole("button", { name: "Upload" }) as HTMLButtonElement).disabled).toBe(false);
    expect(screen.queryByText("Choose a PDF file first.")).toBeNull();
  });

  it("T-UI-82 the ids the browser checks look for are still there", () => {
    renderPage(new StubUploadClient());
    expect(document.getElementById("upload-title")).toBeTruthy();
    expect(document.getElementById("slot")).toBeTruthy();
    expect(document.getElementById("file")).toBeTruthy();
  });
});

describe("start analysis", () => {
  async function uploadOne(client: UploadClient, runClient: { startRun: ReturnType<typeof vi.fn> }) {
    render(
      <MemoryRouter initialEntries={["/cases/CASE-A001/upload"]}>
        <Routes>
          <Route
            path="/cases/:caseId/upload"
            element={<UploadPage uploadClient={client} runClient={runClient as never} />}
          />
          <Route path="/cases/:caseId" element={<p>case page</p>} />
        </Routes>
      </MemoryRouter>,
    );
    await userEvent.selectOptions(screen.getByLabelText("Document"), "KYC");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
  }

  it("T-UI-94 there is no Start analysis button until a document was uploaded in this visit", () => {
    renderPage(new StubUploadClient());
    expect(screen.queryByRole("button", { name: "Start analysis" })).toBeNull();
  });

  it("T-UI-95 after an upload the button queues a run with one key and goes to the case page", async () => {
    const startRun = vi.fn().mockResolvedValue({ case_id: "CASE-A001", run_no: 1, status: "QUEUED", case_version: 2 });
    await uploadOne(fakeClient(view("KYC")), { startRun });
    await userEvent.click(screen.getByRole("button", { name: "Start analysis" }));
    expect(await screen.findByText("case page")).toBeTruthy();
    expect(startRun).toHaveBeenCalledTimes(1);
    const [caseId, key] = startRun.mock.calls[0] as [string, string];
    expect(caseId).toBe("CASE-A001");
    expect(key.length).toBeGreaterThanOrEqual(16);
  });

  it("T-UI-96 a refused run stays on the page and shows the message with its code", async () => {
    const { ApiError } = await import("../errors");
    const startRun = vi.fn().mockRejectedValue(new ApiError("E-API-008", 409, false, null, {}));
    await uploadOne(fakeClient(view("KYC")), { startRun });
    await userEvent.click(screen.getByRole("button", { name: "Start analysis" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("E-API-008");
    expect(screen.queryByText("case page")).toBeNull();
  });

  it("T-UI-97 the words around it never say the case can be approved", async () => {
    await uploadOne(fakeClient(view("KYC")), { startRun: vi.fn() });
    const box = screen.getByRole("button", { name: "Start analysis" }).closest(".start-analysis") as HTMLElement;
    expect(box.textContent).not.toMatch(/approv/i);
  });
});
