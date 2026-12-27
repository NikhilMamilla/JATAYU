// T-UI-75..: the upload screen's document checklist and layout (guide page 18). The checklist shows only what this
// screen knows: what the case has. It never says a document was read or verified.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { FinalisedView } from "../api/types";
import { StubUploadClient, type UploadClient } from "../upload/uploadClient";
import { nextSlot, UploadPage } from "./UploadPage";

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
  await waitFor(() => expect(document.querySelector(".loader")).toBeNull());
  return view;
}

const Steps = () => <p>agents at work {useLocation().search}</p>;

function rowFor(name: string): HTMLElement {
  return screen.getByText(name, { selector: ".checklist-name" }).closest("li") as HTMLElement;
}

/** A document is chosen in the list on the left. */
const pick = (type: string) => userEvent.click(document.getElementById(`slot-${type}`) as HTMLElement);
const chosen = () => document.querySelector(".checklist [aria-current]")?.id.replace("slot-", "");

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
      expect(status).toContain(name === "Bank statement" ? "Add details" : "Not uploaded");
    }
    expect(document.querySelector(".upload-two > .checklist + .upload-form")).toBeTruthy();
    expect(chosen()).toBe("BANK_STATEMENT");
  });

  it("T-UI-76 a bank statement with complete details no longer needs them; with none it does", async () => {
    await renderPage(new StubUploadClient());
    expect(rowFor("Bank statement").textContent).toContain("Add details");
    await userEvent.selectOptions(screen.getByLabelText("Whose account"), "APPLICANT");
    await userEvent.selectOptions(screen.getByLabelText("Account type"), "CURRENT");
    await userEvent.type(screen.getByLabelText("Account holder"), "Acme Traders");
    await userEvent.type(screen.getByLabelText("Bank IFSC"), "HDFC0001234");
    expect(rowFor("Bank statement").textContent).toContain("Not uploaded");
    expect(rowFor("Bank statement").textContent).not.toContain("Add details");
  });

  it("T-UI-77 after an upload in this visit the row says Uploaded, and only that row", async () => {
    await renderPage(fakeClient(view("KYC")));
    await pick("KYC");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    expect(rowFor("KYC record").textContent).toContain("Uploaded");
    expect(rowFor("Udyam certificate").textContent).toContain("Not uploaded");
  });

  it("T-UI-78 the row stays Uploaded when the officer chooses to upload another document", async () => {
    await renderPage(fakeClient(view("KYC")));
    await pick("KYC");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    await pick("UDYAM");
    expect(screen.queryByRole("status")).toBeNull();
    expect(rowFor("KYC record").textContent).toContain("Uploaded");
  });

  it("T-UI-79 a file that was already in the case counts as uploaded too", async () => {
    await renderPage(fakeClient(view("UDYAM", true)));
    await pick("UDYAM");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    expect(rowFor("Udyam certificate").textContent).toContain("Uploaded");
  });

  it("T-UI-80 the checklist never says a document was read, verified, parsed or analysed", async () => {
    await renderPage(fakeClient(view("KYC")));
    await pick("KYC");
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
          <Route path="/cases/:caseId/steps" element={<Steps />} />
        </Routes>
      </MemoryRouter>,
    );
    await waitFor(() => expect(document.querySelector(".loader")).toBeNull());
    await pick("LOAN_APPLICATION");
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
  }

  it("T-UI-94 Start analysis is off on an empty case, and says what to upload first", async () => {
    await renderPage(new StubUploadClient());
    expect((screen.getByRole("button", { name: "Start analysis" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Add the 6 needed documents. Upload the loan application first. Without it there is no loan to work out.")).toBeTruthy();
  });

  it("T-UI-95 after an upload the button queues a run with one key and opens the agents at work", async () => {
    const startRun = vi.fn().mockResolvedValue({ case_id: "CASE-A001", run_no: 1, status: "QUEUED", case_version: 2 });
    await uploadOne(fakeClient(view("LOAN_APPLICATION")), { startRun });
    await userEvent.click(screen.getByRole("button", { name: "Start analysis" }));
    expect(await screen.findByText("agents at work ?watch=1")).toBeTruthy();
    expect(startRun).toHaveBeenCalledTimes(1);
    const [caseId, key] = startRun.mock.calls[0] as [string, string];
    expect(caseId).toBe("CASE-A001");
    expect(key.length).toBeGreaterThanOrEqual(16);
  });

  it("T-UI-96 a refused run stays on the page and shows the message with its code", async () => {
    const { ApiError } = await import("../errors");
    const startRun = vi.fn().mockRejectedValue(new ApiError("E-API-008", 409, false, null, {}));
    await uploadOne(fakeClient(view("LOAN_APPLICATION")), { startRun });
    await userEvent.click(screen.getByRole("button", { name: "Start analysis" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("E-API-008");
    expect(screen.queryByText(/agents at work/)).toBeNull();
  });

  it("T-UI-97 the words around it never say the case can be approved", async () => {
    await uploadOne(fakeClient(view("LOAN_APPLICATION")), { startRun: vi.fn() });
    const box = screen.getByRole("button", { name: "Start analysis" }).closest(".start-analysis") as HTMLElement;
    expect(box.textContent).not.toMatch(/can be approved|will be approved/i);
  });
});

describe("one Start analysis, and the next document (T-UI-99..)", () => {
  const run = () => ({
    startRun: vi.fn().mockResolvedValue({ case_id: "CASE-A001", run_no: 1, status: "QUEUED", case_version: 2 }),
  });
  async function upload(client: UploadClient, runClient: ReturnType<typeof run>, docType = "KYC") {
    await pick(docType);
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
          <Route path="/cases/:caseId/steps" element={<Steps />} />
        </Routes>
      </MemoryRouter>,
    );
    await waitFor(() => expect(document.querySelector(".loader")).toBeNull());
  }
  const starts = () => screen.queryAllByRole("button", { name: "Start analysis" });

  it("T-UI-99 there is one Start analysis button, at the top, before and after an upload", async () => {
    const r = run();
    await open(fakeClient(view("LOAN_APPLICATION")), r);
    expect(starts()).toHaveLength(1);
    expect((starts()[0] as HTMLButtonElement).disabled).toBe(true); // T-UI-101: nothing to read yet
    await upload(fakeClient(view("LOAN_APPLICATION")), r, "LOAN_APPLICATION");
    expect(starts()).toHaveLength(1);
    expect((starts()[0] as HTMLButtonElement).disabled).toBe(false);
    expect(document.querySelector(".upload-two")?.contains(starts()[0] as HTMLElement)).toBe(false);
  });

  it("T-UI-188 while a file is on its way the analysis cannot start without it", async () => {
    const client = fakeClient(view("LOAN_APPLICATION"));
    await open(client, run());
    await upload(client, run(), "LOAN_APPLICATION");
    expect((starts()[0] as HTMLButtonElement).disabled).toBe(false);
    client.finaliseUpload = vi.fn().mockReturnValue(new Promise(() => undefined));
    await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await waitFor(() => expect((starts()[0] as HTMLButtonElement).disabled).toBe(true));
  });

  it("T-UI-100 after an upload the form is open and empty again, and says in green what was uploaded", async () => {
    const r = run();
    await open(fakeClient(view("LOAN_APPLICATION")), r);
    await upload(fakeClient(view("LOAN_APPLICATION")), r, "LOAN_APPLICATION");
    expect(screen.getByRole("status").textContent).toContain("Uploaded: Loan application, 2 pages. DOC-1 The next one is open.");
    expect(document.activeElement).toBe(screen.getByRole("heading", { name: "GST return (GSTR-3B)" }));
    expect((screen.getByRole("button", { name: "Upload" }) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.click(starts()[0] as HTMLElement);
    expect(await screen.findByText("agents at work ?watch=1")).toBeTruthy();
  });

  it("T-UI-102 an upload opens the next document type that is not uploaded yet", async () => {
    const r = run();
    await open(fakeClient(view("KYC")), r);
    await upload(fakeClient(view("KYC")), r, "KYC");
    expect(chosen()).toBe("UDYAM");
  });

  it("T-UI-103 the next type skips what is uploaded and wraps round to the start of the list", async () => {
    const r = run();
    await open(fakeClient(view("GST_RETURN_1")), r);
    await upload(fakeClient(view("GST_RETURN_1")), r, "GST_RETURN_1");
    expect(chosen()).toBe("BANK_STATEMENT");
  });

  it("T-UI-178 the needed documents come first, then the bureau report, the tax return and GSTR-1, as on the screen", () => {
    const seen = new Set<Parameters<typeof nextSlot>[0]>();
    const order: string[] = [];
    let at: Parameters<typeof nextSlot>[0] = "BANK_STATEMENT";
    while (!seen.has(at)) { seen.add(at); order.push(at); at = nextSlot(at, seen); }
    expect(order).toEqual(["BANK_STATEMENT", "FINANCIAL_STATEMENTS", "KYC", "UDYAM", "LOAN_APPLICATION", "GST_RETURN_3B", "BUREAU_REPORT", "ITR", "GST_RETURN_1"]);
  });

  it("T-UI-104 the officer can still choose any type by hand afterwards", async () => {
    const r = run();
    await open(fakeClient(view("KYC")), r);
    await upload(fakeClient(view("KYC")), r, "KYC");
    await pick("GST_RETURN_3B");
    expect(chosen()).toBe("GST_RETURN_3B");
  });

  it("T-UI-106 a type that was already uploaded is skipped, whichever order the officer worked in", async () => {
    let slot = "";
    const client: UploadClient = {
      createUpload: vi.fn().mockImplementation(async (_case: string, wanted: string) => {
        slot = wanted;
        return { session_id: "UPL-1", chunk_count: 1, chunk_size_bytes: 5242880 };
      }),
      putChunk: vi.fn().mockResolvedValue({ session_id: "UPL-1", index: 0, accepted: true, error_code: null }),
      finaliseUpload: vi.fn().mockImplementation(async () => view(slot as never)),
      submitPassword: vi.fn(),
    };
    await open(client, run());
    for (const type of ["UDYAM", "KYC"]) {
      await pick(type);
      await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
      await userEvent.click(screen.getByRole("button", { name: "Upload" }));
      await screen.findByRole("status");
    }
    // after KYC the list order says Udyam next, but Udyam is uploaded: the next free type is the loan application
    expect(chosen()).toBe("LOAN_APPLICATION");
  });

  it("a file belongs to the document it was chosen for, and can be dropped on the box", async () => {
    await open(fakeClient(view("KYC")), run());
    await pick("KYC");
    const box = document.querySelector(".drop") as HTMLElement;
    fireEvent.drop(box, { dataTransfer: { files: [pdf()] } });
    expect(box.textContent).toContain("A PDF is chosen");
    expect(box.textContent).not.toContain("x.pdf"); // the name of a file is the borrower's: never on the screen
    await pick("UDYAM");
    expect(box.textContent).toContain("Drop the PDF here");
    expect((screen.getByRole("button", { name: "Upload" }) as HTMLButtonElement).disabled).toBe(true);
  });
});
