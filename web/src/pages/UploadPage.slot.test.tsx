// T-UI-64..71: what the officer states about a bank statement on the upload screen (R-HK-13, docs/architecture/web/
// slot_fields_plan.md). The server decides (`BankSlot.parse`); the screen repeats the rules only to help. The values are
// synthetic. The `bank_slot` object is not in the generated OpenAPI schema (the router reads the body by hand), so the
// values are written by hand in web/src/upload/bankSlot.ts.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiClient } from "../api/client";
import { ApiError } from "../errors";
import { StubUploadClient, type UploadClient } from "../upload/uploadClient";
import { API_NOTE, UploadPage } from "./UploadPage";

const auth = vi.hoisted(() => ({ bearer: crypto.randomUUID() }));
vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ client: {}, session: { token: auth.bearer, user: { username: "u1", role: "officer" } } }),
}));

const encoder = new TextEncoder();
const pdf = () =>
  new File([encoder.encode("%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n%%EOF\n")], "x.pdf", { type: "application/pdf" });

const GOOD = { role: "APPLICANT", account_type: "CURRENT", holder: "Acme Traders", bank_ifsc: "HDFC0001234" } as const;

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

const role = () => screen.getByLabelText("Whose account") as HTMLSelectElement;
const accountType = () => screen.getByLabelText("Account type") as HTMLSelectElement;
const holder = () => screen.getByLabelText("Account holder") as HTMLInputElement;
const ifsc = () => screen.getByLabelText("Bank IFSC") as HTMLInputElement;
const uploadButton = () => screen.getByRole("button", { name: "Upload" }) as HTMLButtonElement;

async function fill(values: Partial<Record<"role" | "account_type" | "holder" | "bank_ifsc", string>>) {
  if (values.role !== undefined) await userEvent.selectOptions(role(), values.role);
  if (values.account_type !== undefined) await userEvent.selectOptions(accountType(), values.account_type);
  if (values.holder !== undefined) fireEvent.change(holder(), { target: { value: values.holder } });
  if (values.bank_ifsc !== undefined) fireEvent.change(ifsc(), { target: { value: values.bank_ifsc } });
}

async function chooseFile() {
  await userEvent.upload(screen.getByLabelText("PDF file"), pdf());
}

function spyOn(stub: StubUploadClient) {
  return vi.spyOn(stub, "createUpload");
}

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
});

describe("bank slot fields", () => {
  it("T-UI-64: the four fields show for a bank statement and for no other document; changing the document removes them", async () => {
    await renderPage(new StubUploadClient());
    for (const field of [role, accountType, holder, ifsc]) expect(field()).toBeTruthy();
    const document = screen.getByLabelText("Document");
    for (const other of ["GST_RETURN_1", "GST_RETURN_3B", "ITR", "FINANCIAL_STATEMENTS", "KYC", "UDYAM", "BUREAU_REPORT", "LOAN_APPLICATION"]) {
      await userEvent.selectOptions(document, other);
      expect(screen.queryByLabelText("Whose account")).toBeNull();
      expect(screen.queryByLabelText("Account type")).toBeNull();
      expect(screen.queryByLabelText("Account holder")).toBeNull();
      expect(screen.queryByLabelText("Bank IFSC")).toBeNull();
    }
    await userEvent.selectOptions(document, "BANK_STATEMENT");
    expect(role()).toBeTruthy();
  });

  it("T-UI-65: nothing is chosen at the start; Upload is disabled until all four are valid, one case for each empty field", async () => {
    await renderPage(new StubUploadClient());
    expect(role().value).toBe("");
    expect(accountType().value).toBe("");
    expect(holder().value).toBe("");
    expect(ifsc().value).toBe("");
    expect(within(role()).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Choose…",
      "Applicant",
      "Promoter",
      "Related entity",
      "Other",
    ]);
    expect(within(accountType()).getAllByRole("option").map((o) => (o as HTMLOptionElement).value)).toEqual([
      "",
      "CURRENT",
      "SAVINGS",
      "CC",
      "OD",
      "OTHER",
    ]);
    await chooseFile();
    expect(uploadButton().disabled).toBe(true);
    for (const empty of ["role", "account_type", "holder", "bank_ifsc"] as const) {
      await fill({ ...GOOD });
      expect(uploadButton().disabled).toBe(false);
      if (empty === "role") await userEvent.selectOptions(role(), "");
      else if (empty === "account_type") await userEvent.selectOptions(accountType(), "");
      else fireEvent.change(empty === "holder" ? holder() : ifsc(), { target: { value: "" } });
      expect(uploadButton().disabled).toBe(true);
    }
  });

  it("T-UI-66: IFSC: a valid one passes, a wrong length, no zero in fifth place and a digit in the first four are refused; lower case is shown and sent in upper case", async () => {
    const stub = new StubUploadClient();
    const create = spyOn(stub);
    await renderPage(stub);
    await chooseFile();
    await fill({ role: GOOD.role, account_type: GOOD.account_type, holder: GOOD.holder });
    for (const bad of ["HDFC001234", "HDFC00012345", "HDFC1001234", "1DFC0001234", "HDF00001234", "HDFC000123-"]) {
      await fill({ bank_ifsc: bad });
      expect(uploadButton().disabled, bad).toBe(true);
      expect(ifsc().getAttribute("aria-invalid"), bad).toBe("true");
      expect(document.getElementById(ifsc().getAttribute("aria-describedby") ?? "")?.textContent, bad).toContain("IFSC");
    }
    await fill({ bank_ifsc: "hdfc0abc123" });
    expect(ifsc().value).toBe("HDFC0ABC123"); // letters are shown in upper case
    expect(uploadButton().disabled).toBe(false);
    expect(ifsc().getAttribute("aria-invalid")).toBe("false");
    await userEvent.click(uploadButton());
    await screen.findByRole("status");
    expect((create.mock.calls[0] as unknown[])[4]).toEqual({ ...GOOD, bank_ifsc: "HDFC0ABC123" });
  });

  it("T-UI-67: holder: spaces only, 101 characters, a tab, a zero-width character and a look-alike letter are refused; 100 characters pass", async () => {
    await renderPage(new StubUploadClient());
    await chooseFile();
    await fill({ role: GOOD.role, account_type: GOOD.account_type, bank_ifsc: GOOD.bank_ifsc });
    const refused = ["   ", "a".repeat(101), "Acme\tTraders", "Acme\u200bTraders", "\u0410cme Traders", "Acme\u007fTraders"]; // a text input cannot hold a newline, so DEL stands for a control character
    for (const bad of refused) {
      await fill({ holder: bad });
      expect(uploadButton().disabled, JSON.stringify(bad)).toBe(true);
      expect(holder().getAttribute("aria-invalid"), JSON.stringify(bad)).toBe("true");
    }
    await fill({ holder: "a".repeat(100) });
    expect(uploadButton().disabled).toBe(false);
    await fill({ holder: "A" });
    expect(uploadButton().disabled).toBe(false);
  });

  it("T-UI-68: the create request carries exactly the four values for a bank statement, and no slot key for any other document", async () => {
    // the screen hands the four values to the client ...
    const stub = new StubUploadClient();
    const create = spyOn(stub);
    await renderPage(stub);
    await chooseFile();
    await fill({ ...GOOD });
    await userEvent.click(uploadButton());
    await screen.findByRole("status");
    expect((create.mock.calls[0] as unknown[])[4]).toEqual(GOOD);
    await userEvent.click(screen.getByRole("button", { name: "Upload another document" }));
    await userEvent.selectOptions(screen.getByLabelText("Document"), "UDYAM");
    await chooseFile();
    await userEvent.click(uploadButton());
    await screen.findByRole("status");
    expect(create.mock.calls[1]?.[1]).toBe("UDYAM");
    expect((create.mock.calls[1] as unknown[])[4]).toBeUndefined();

    // ... and the API client puts them in the body as one `bank_slot` object, never for another document
    const bodies: unknown[] = [];
    const api = new ApiClient({
      getToken: () => auth.bearer,
      onUnauthorized: () => {},
      fetchImpl: (async (_url: string, init: RequestInit) => {
        bodies.push(JSON.parse(String(init.body)));
        return new Response("{}", { status: 201 });
      }) as unknown as typeof fetch,
    });
    const hash = "0".repeat(64);
    await api.createUpload("CASE-A001", "BANK_STATEMENT", 10, hash, GOOD);
    await api.createUpload("CASE-A001", "UDYAM", 10, hash);
    expect(bodies[0]).toEqual({
      case_id: "CASE-A001",
      slot: "BANK_STATEMENT",
      expected_size_bytes: 10,
      expected_sha256: hash,
      bank_slot: GOOD,
    });
    expect(Object.keys((bodies[0] as { bank_slot: object }).bank_slot).sort()).toEqual([
      "account_type",
      "bank_ifsc",
      "holder",
      "role",
    ]);
    expect(Object.keys(bodies[1] as object)).not.toContain("bank_slot");
  });

  it("T-UI-69: E-API-002 for the slot shows next to the fields, keeps what was typed, and sends nothing more", async () => {
    const createUpload = vi.fn().mockRejectedValue(new ApiError("E-API-002", 422, false, "req-1"));
    const putChunk = vi.fn();
    const finaliseUpload = vi.fn();
    await renderPage({ createUpload, putChunk, finaliseUpload, submitPassword: vi.fn() });
    await chooseFile();
    await fill({ ...GOOD });
    await userEvent.click(uploadButton());
    const message = await screen.findByText(/account details were not accepted/i);
    expect(message.closest("fieldset")).toBeTruthy(); // next to the four fields
    expect(holder().value).toBe(GOOD.holder);
    expect(ifsc().value).toBe(GOOD.bank_ifsc);
    expect(role().value).toBe(GOOD.role);
    expect(accountType().value).toBe(GOOD.account_type);
    expect(createUpload).toHaveBeenCalledTimes(1);
    expect(putChunk).not.toHaveBeenCalled();
    expect(finaliseUpload).not.toHaveBeenCalled();
  });

  it("T-UI-70: after 'Upload another document' the fields are empty; the holder and the IFSC are never in a URL or browser storage", async () => {
    await renderPage(new StubUploadClient());
    await chooseFile();
    await fill({ ...GOOD });
    await userEvent.click(uploadButton());
    await screen.findByRole("status");
    const where = [window.location.href, JSON.stringify({ ...window.localStorage }), JSON.stringify({ ...window.sessionStorage })].join(" ");
    expect(where).not.toContain(GOOD.holder);
    expect(where).not.toContain(GOOD.bank_ifsc);
    await userEvent.click(screen.getByRole("button", { name: "Upload another document" }));
    // the next type is chosen for the officer (not the bank statement just uploaded): choose it again to see the fields
    await userEvent.selectOptions(screen.getByLabelText("Document"), "BANK_STATEMENT");
    expect(role().value).toBe("");
    expect(accountType().value).toBe("");
    expect(holder().value).toBe("");
    expect(ifsc().value).toBe("");
  });

  it("T-UI-71: the note on the screen matches what the worker does after PR-B and the wiring", async () => {
    expect(API_NOTE).not.toContain("cannot read uploaded documents");
    for (const word of ["Udyam", "KYC", "bureau", "financial statements", "loan applications", "bank statement"]) {
      expect(API_NOTE.toLowerCase()).toContain(word.toLowerCase());
    }
    await renderPage({ createUpload: vi.fn(), putChunk: vi.fn(), finaliseUpload: vi.fn(), submitPassword: vi.fn() });
    expect(screen.getByRole("note").textContent).toBe(API_NOTE);
  });
});
