// T-UI-75..: the upload screen's document checklist and layout (guide page 18). The checklist shows only what this
// screen knows: what the case has. It never says a document was read or verified.
import { render, screen, waitFor, within } from "@testing-library/react";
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

async function renderPage(client: UploadClient) {
  const view = render(
    <MemoryRouter initialEntries={["/cases/CASE-A001/upload"]}>
      <Routes>
        <Route path="/cases/:caseId/upload" element={<UploadPage uploadClient={client} />} />
      </Routes>
    </MemoryRouter>,
  );
  // The form comes once the screen knows what the case already has.
  await waitFor(() => expect(screen.queryByText("Loading the documents…")).toBeNull());
  return view;
}

function rowFor(name: string): HTMLElement {
  return screen.getByText(name, { selector: ".checklist-name" }).closest("li") as HTMLElement;
}

beforeEach(() => window.localStorage.clear());

describe("upload checklist", () => {
  it("T-UI-75 lists every document type on the left, each not uploaded at the start, and the form on the right", async () => {
    await renderPage(new StubUploadClient());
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
    await renderPage(new StubUploadClient());
    expect(rowFor("Bank statement").textContent).toContain("Needs account details");
    await userEvent.selectOptions(screen.getByLabelText("Whose account"), "APPLICANT");
    await userEvent.selectOptions(screen.getByLabelText("Account type"), "CURRENT");
    await userEvent.type(screen.getByLabelText("Account holder"), "Acme Traders");
    await userEvent.type(screen.getByLabelText("Bank IFSC"), "HDFC0001234");
    expect(rowFor("Bank statement").textContent).toContain("Not uploaded");
    expect(rowFor("Bank statement").textContent).not.toContain("Needs account details");
  });

  it("T-UI-77 after an upload in this visit the row says Uploaded, and only that row", async () => {
    await renderPage(fakeClient(view("KYC")));
    await userEvent.selectOptions(screen.getByLabelText("Document"), "KYC");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    expect(rowFor("KYC record").textContent).toContain("Uploaded");
    expect(rowFor("Udyam certificate").textContent).toContain("Not uploaded");
  });

  it("T-UI-78 the row stays Uploaded when the officer chooses to upload another document", async () => {
    await renderPage(fakeClient(view("KYC")));
    await userEvent.selectOptions(screen.getByLabelText("Document"), "KYC");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await userEvent.click(await screen.findByRole("button", { name: "Upload another document" }));
    expect(rowFor("KYC record").textContent).toContain("Uploaded");
  });

  it("T-UI-79 a file that was already in the case counts as uploaded too", async () => {
    await renderPage(fakeClient(view("UDYAM", true)));
    await userEvent.selectOptions(screen.getByLabelText("Document"), "UDYAM");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    expect(rowFor("Udyam certificate").textContent).toContain("Uploaded");
  });

  it("T-UI-80 the checklist never says a document was read, verified, parsed or analysed", async () => {
    await renderPage(fakeClient(view("KYC")));
    await userEvent.selectOptions(screen.getByLabelText("Document"), "KYC");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    const text = (document.querySelector(".checklist") as HTMLElement).textContent ?? "";
    expect(text).not.toMatch(/\bread\b|verified|parsed|analys|stored/i);
  });

  it("T-UI-81 the Upload button says why it is disabled, beside it", async () => {
    await renderPage(new StubUploadClient());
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

  it("T-UI-82 the ids the browser checks look for are still there", async () => {
    await renderPage(new StubUploadClient());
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
    await waitFor(() => expect(screen.queryByText("Loading the documents…")).toBeNull());
    await userEvent.selectOptions(screen.getByLabelText("Document"), "KYC");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
  }

  it("T-UI-94 there is no Start analysis button until a document was uploaded in this visit", async () => {
    await renderPage(new StubUploadClient());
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
    expect(box.textContent).not.toMatch(/can be approved|will be approved/i);
  });
});

describe("one Start analysis, in the Uploaded box (T-UI-99..)", () => {
  const run = () => ({
    startRun: vi.fn().mockResolvedValue({ case_id: "CASE-A001", run_no: 1, status: "QUEUED", case_version: 2 }),
  });
  async function upload(client: UploadClient, runClient: ReturnType<typeof run>, docType = "KYC") {
    await userEvent.selectOptions(screen.getByLabelText("Document"), docType);
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    void client;
    void runClient;
  }
  async function open(client: UploadClient, runClient: ReturnType<typeof run>) {
    render(
      <MemoryRouter initialEntries={["/cases/CASE-A001/upload"]}>
        <Routes>
          <Route path="/cases/:caseId/upload" element={<UploadPage uploadClient={client} runClient={runClient as never} />} />
          <Route path="/cases/:caseId" element={<p>case page</p>} />
        </Routes>
      </MemoryRouter>,
    );
    await waitFor(() => expect(screen.queryByText("Loading the documents…")).toBeNull());
  }
  const starts = () => screen.queryAllByRole("button", { name: "Start analysis" });

  it("T-UI-99 right after an upload the one Start analysis button sits in the Uploaded box beside Upload another document", async () => {
    const r = run();
    await open(fakeClient(view("KYC")), r);
    await upload(fakeClient(view("KYC")), r);
    expect(starts()).toHaveLength(1);
    const box = screen.getByRole("status");
    expect(box.contains(starts()[0] as HTMLElement)).toBe(true);
    const another = screen.getByRole("button", { name: "Upload another document" });
    expect(another.parentElement).toBe((starts()[0] as HTMLElement).parentElement);
  });

  it("T-UI-100 with the upload form open again there is still exactly one Start analysis button, above the form", async () => {
    const r = run();
    await open(fakeClient(view("KYC")), r);
    await upload(fakeClient(view("KYC")), r);
    await userEvent.click(screen.getByRole("button", { name: "Upload another document" }));
    expect(starts()).toHaveLength(1);
    expect(screen.queryByRole("status")).toBeNull();
    const main = document.querySelector(".upload-main") as HTMLElement;
    expect(main.contains(starts()[0] as HTMLElement)).toBe(true);
    expect(document.querySelector(".upload-side")?.contains(starts()[0] as HTMLElement)).toBe(false);
    await userEvent.click(starts()[0] as HTMLElement);
    expect(await screen.findByText("case page")).toBeTruthy();
  });

  it("T-UI-101 before any upload there is no Start analysis button at all", async () => {
    await open(new StubUploadClient(), run());
    expect(starts()).toHaveLength(0);
  });

  it("T-UI-102 Upload another document picks the next document type that is not uploaded yet", async () => {
    const r = run();
    await open(fakeClient(view("KYC")), r);
    await upload(fakeClient(view("KYC")), r, "KYC");
    await userEvent.click(screen.getByRole("button", { name: "Upload another document" }));
    expect((screen.getByLabelText("Document") as HTMLSelectElement).value).toBe("UDYAM");
  });

  it("T-UI-103 the next type skips what is uploaded and wraps round to the start of the list", async () => {
    const r = run();
    await open(fakeClient(view("GST_RETURN_1")), r);
    await upload(fakeClient(view("GST_RETURN_1")), r, "GST_RETURN_1");
    await userEvent.click(screen.getByRole("button", { name: "Upload another document" }));
    expect((screen.getByLabelText("Document") as HTMLSelectElement).value).toBe("BANK_STATEMENT");
  });

  it("T-UI-104 the officer can still choose any type by hand afterwards", async () => {
    const r = run();
    await open(fakeClient(view("KYC")), r);
    await upload(fakeClient(view("KYC")), r, "KYC");
    await userEvent.click(screen.getByRole("button", { name: "Upload another document" }));
    await userEvent.selectOptions(screen.getByLabelText("Document"), "GST_RETURN_3B");
    expect((screen.getByLabelText("Document") as HTMLSelectElement).value).toBe("GST_RETURN_3B");
  });

  it("T-UI-106 a type that was already uploaded is skipped, whichever order the officer worked in", async () => {
    let slot = "";
    const client: UploadClient = {
      createUpload: vi.fn().mockImplementation(async (_case: string, chosen: string) => {
        slot = chosen;
        return { session_id: "UPL-1", chunk_count: 1, chunk_size_bytes: 5242880 };
      }),
      putChunk: vi.fn().mockResolvedValue({ session_id: "UPL-1", index: 0, accepted: true, error_code: null }),
      finaliseUpload: vi.fn().mockImplementation(async () => view(slot as never)),
      submitPassword: vi.fn(),
    };
    await open(client, run());
    for (const chosen of ["UDYAM", "KYC"]) {
      await userEvent.selectOptions(screen.getByLabelText("Document"), chosen);
      await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
      await userEvent.click(screen.getByRole("button", { name: "Upload" }));
      await screen.findByRole("status");
      await userEvent.click(screen.getByRole("button", { name: "Upload another document" }));
    }
    // after KYC the list order says Udyam next, but Udyam is uploaded: the next free type is the loan application
    expect((screen.getByLabelText("Document") as HTMLSelectElement).value).toBe("LOAN_APPLICATION");
  });
});
