// T-UI-52..55: the upload screen (W3-RS-03). The screen runs on the STUB client until the upload service is connected,
// and says so; these tests prove what the screen shows and sends. Passwords are generated at run time.
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { FinalisedView } from "../api/types";
import { ApiError } from "../errors";
import { StubUploadClient, type UploadClient } from "../upload/uploadClient";
import { ANALYST_NOTE, PasswordPrompt, STUB_NOTE, UploadPage, attemptsText } from "./UploadPage";

// The session token is generated at run time: no token is written down in this file.
const auth = vi.hoisted(() => ({
  role: "officer" as "officer" | "analyst" | "admin",
  bearer: crypto.randomUUID(),
}));
vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ client: {}, session: { token: auth.bearer, user: { username: "u1", role: auth.role } } }),
}));

const encoder = new TextEncoder();
function pdfFile(body = ""): File {
  return new File([encoder.encode(`%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n${body}\n%%EOF\n`)], "statement.pdf", {
    type: "application/pdf",
  });
}

async function renderPage(uploadClient?: UploadClient) {
  const view = render(
    <MemoryRouter initialEntries={["/cases/CASE-A001/upload"]}>
      <Routes>
        <Route path="/cases/:caseId/upload" element={<UploadPage uploadClient={uploadClient} />} />
      </Routes>
    </MemoryRouter>,
  );
  // The form comes once the screen knows what the case already has.
  await waitFor(() => expect(document.querySelector(".loader")).toBeNull());
  return view;
}

async function chooseAndUpload(file: File) {
  if (screen.queryByLabelText("Whose account")) {
    // the default document is a bank statement, which needs the officer's four values (R-HK-13)
    await userEvent.selectOptions(screen.getByLabelText("Whose account"), "APPLICANT");
    await userEvent.selectOptions(screen.getByLabelText("Account type"), "CURRENT");
    await userEvent.type(screen.getByLabelText("Account holder"), "Acme Traders");
    await userEvent.type(screen.getByLabelText("Bank IFSC"), "HDFC0001234");
  }
  await userEvent.upload(screen.getByLabelText("PDF file"), file);
  await userEvent.click(screen.getByRole("button", { name: "Upload" }));
}

const pick = (type: string) => userEvent.click(document.getElementById(`slot-${type}`) as HTMLElement); // the list on the left

beforeEach(() => {
  auth.role = "officer";
});

describe("UploadPage", () => {
  it("T-UI-52: on the STUB the screen says STUB in words", async () => {
    await renderPage(new StubUploadClient());
    expect(screen.getByRole("note").textContent).toBe(STUB_NOTE);
    expect(STUB_NOTE.startsWith("STUB:")).toBe(true);
  });

  it("T-UI-52: on a client that is not the stub there is no STUB note", async () => {
    const real: UploadClient = {
      createUpload: vi.fn(),
      putChunk: vi.fn(),
      finaliseUpload: vi.fn(),
      submitPassword: vi.fn(),
    };
    await renderPage(real);
    expect(screen.queryByText(STUB_NOTE)).toBeNull();
  });

  it("T-UI-52: an analyst sees why there is no form", async () => {
    auth.role = "analyst";
    await renderPage(new StubUploadClient());
    expect(screen.getByText(ANALYST_NOTE)).toBeTruthy();
    expect(screen.queryByLabelText("PDF file")).toBeNull();
  });

  it("T-UI-53: Upload is disabled until a file is chosen; a PDF ends with the document's pages and id", async () => {
    await renderPage(new StubUploadClient());
    expect((screen.getByRole("button", { name: "Upload" }) as HTMLButtonElement).disabled).toBe(true);
    await pick("UDYAM");
    await chooseAndUpload(pdfFile());
    const done = await screen.findByRole("status");
    expect(done.textContent).toContain("Uploaded: Udyam certificate, 1 page. STUB-DOC-");
    expect(done.textContent).not.toContain("statement.pdf"); // no file name on screen
    expect(screen.getByLabelText("PDF file")).toBeTruthy();
  });

  it("T-UI-55: a refusal shows the service's code in words, and Upload can be pressed again", async () => {
    await renderPage(new StubUploadClient());
    await chooseAndUpload(new File([encoder.encode("not a pdf")], "x.pdf", { type: "application/pdf" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("This file is not a PDF. Upload the document as a PDF.");
    expect(alert.textContent).toContain("Code E-UPL-002");
    expect((screen.getByRole("button", { name: "Upload" }) as HTMLButtonElement).disabled).toBe(false);
  });
});

describe("password prompt", () => {
  const encrypted = () => pdfFile("trailer << /Encrypt 5 0 R >>");

  it("T-UI-54: shows the attempt count, clears the field after each try and counts wrong passwords", async () => {
    await renderPage(new StubUploadClient());
    await chooseAndUpload(encrypted());
    expect(await screen.findByText("This PDF has a password")).toBeTruthy();
    expect(screen.getByText(attemptsText(0))).toBeTruthy();
    const field = screen.getByLabelText("Password") as HTMLInputElement;
    expect(field.type).toBe("password");
    expect((screen.getByRole("button", { name: "Open the file" }) as HTMLButtonElement).disabled).toBe(true);

    const tried = crypto.randomUUID();
    await userEvent.type(field, tried);
    await userEvent.click(screen.getByRole("button", { name: "Open the file" }));
    expect(await screen.findByText(/did not open the file/)).toBeTruthy();
    expect(screen.getByText(attemptsText(1))).toBeTruthy();
    expect((screen.getByLabelText("Password") as HTMLInputElement).value).toBe("");
    expect(document.body.textContent).not.toContain(tried);
  });

  it("T-UI-54: the third wrong password ends the prompt with E-UPL-009", async () => {
    await renderPage(new StubUploadClient());
    await chooseAndUpload(encrypted());
    await screen.findByText("This PDF has a password");
    for (let attempt = 0; attempt < 3; attempt += 1) {
      await userEvent.type(screen.getByLabelText("Password"), crypto.randomUUID());
      await userEvent.click(screen.getByRole("button", { name: "Open the file" }));
      if (attempt < 2) await screen.findByText(attemptsText(attempt + 1));
    }
    const alert = await screen.findByText("Too many wrong passwords for this file. Wait and try again later.");
    expect(alert).toBeTruthy();
    expect(screen.queryByLabelText("Password")).toBeNull();
    expect(screen.getByText("File refused")).toBeTruthy();
    expect(screen.getByText(/Code E-UPL-009/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Upload it again" }));
    expect((screen.getByLabelText("Whose account") as HTMLSelectElement).value).toBe("APPLICANT"); // what was typed stays
    expect((screen.getByRole("button", { name: "Upload" }) as HTMLButtonElement).disabled).toBe(true); // the file must be chosen again
  });

  it("T-UI-54: the password is hidden until Show is pressed, and hidden again after a try; another file can be chosen", async () => {
    await renderPage(new StubUploadClient());
    await chooseAndUpload(encrypted());
    const field = (await screen.findByLabelText("Password")) as HTMLInputElement;
    expect(document.activeElement).toBe(field);
    await userEvent.type(field, crypto.randomUUID());
    await userEvent.click(screen.getByRole("button", { name: "Show the typed text" }));
    expect(field.type).toBe("text");
    await userEvent.click(screen.getByRole("button", { name: "Open the file" }));
    await screen.findByText(attemptsText(1));
    expect(field.type).toBe("password");
    await userEvent.click(screen.getByRole("button", { name: "Choose another file" }));
    expect(screen.getByText("Drop the PDF here, or click to choose")).toBeTruthy();
  });

  it("T-UI-54: an accepted password shows the document", async () => {
    const right = crypto.randomUUID();
    await renderPage(new StubUploadClient({ checkPassword: (candidate) => candidate === right }));
    await chooseAndUpload(encrypted());
    await userEvent.type(await screen.findByLabelText("Password"), right);
    await userEvent.click(screen.getByRole("button", { name: "Open the file" }));
    expect((await screen.findByRole("status")).textContent).toContain("Uploaded: Bank statement, 1 page");
    expect(screen.getByText(/still locked, so the agents cannot read it/)).toBeTruthy(); // NEEDS_PASSWORD in a run
    expect([attemptsText(0), attemptsText(2)]).toEqual(["3 tries left", "1 try left"]);
    await userEvent.click(screen.getByRole("button", { name: "Upload another document" }));
    expect(document.querySelector(".checklist [aria-current]")?.id).toBe("slot-FINANCIAL_STATEMENTS");
  });

  it("T-UI-54: a second click while the password is being checked sends nothing more", async () => {
    let fail: (error: unknown) => void = () => {};
    const submitPassword = vi.fn(() => new Promise<FinalisedView>((_, reject) => (fail = reject)));
    const client: UploadClient = { createUpload: vi.fn(), putChunk: vi.fn(), finaliseUpload: vi.fn(), submitPassword };
    const onWrong = vi.fn();
    render(
      <PasswordPrompt
        client={client}
        sessionId="UPL-1"
        wrong={0}
        onWrong={onWrong}
        onDone={vi.fn()}
        onError={vi.fn()}
      />,
    );
    await userEvent.type(screen.getByLabelText("Password"), crypto.randomUUID());
    const button = screen.getByRole("button", { name: "Open the file" });
    await userEvent.click(button);
    await userEvent.click(button);
    expect(submitPassword).toHaveBeenCalledTimes(1);
    expect((screen.getByLabelText("Password") as HTMLInputElement).disabled).toBe(true);
    await act(async () => fail(new ApiError("E-UPL-003", 422, false, null)));
    expect(onWrong).toHaveBeenCalledWith(1);
  });
});
