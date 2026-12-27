// The upload screen reads what the case already has: ticks survive a refresh, and a case that cannot take a document
// says why instead of showing a form.
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { UploadPage } from "./UploadPage";

const auth = vi.hoisted(() => ({ client: {} as Record<string, unknown> }));
vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ client: auth.client, session: { user: { username: "officer1", role: "officer" } } }),
}));

async function open(status: string, documents: object[]) {
  auth.client = {
    getCase: vi.fn().mockResolvedValue({ status, applicant_label: "Palmora Agro" }),
    getWorkflow: vi.fn().mockResolvedValue({ documents }),
    startRun: vi.fn(),
  };
  render(
    <MemoryRouter initialEntries={["/cases/CASE-1/upload"]}>
      <Routes>
        <Route path="/cases/:caseId/upload" element={<UploadPage />} />
      </Routes>
    </MemoryRouter>,
  );
  await waitFor(() => expect(document.querySelector(".loader")).toBeNull());
}

const doc = (doc_type: string, file: string | null = "UPLOADED") => ({ doc_id: doc_type, doc_type, file });
const slot = () => document.querySelector(".checklist [aria-current]")?.id.replace("slot-", "");

describe("what the case already has", () => {
  it("is ticked, counted, and the first missing mandatory document is chosen", async () => {
    await open("NEEDS_DOCS", [doc("KYC"), doc("UDYAM"), doc("BUREAU_REPORT")]);
    expect(screen.getByRole("heading", { name: "Upload documents for Palmora Agro" })).toBeTruthy();
    expect(screen.getAllByText("Uploaded")).toHaveLength(3);
    expect(screen.getAllByText("2 of 6")).toHaveLength(2); // in the list and beside Start analysis
    expect((screen.getByRole("progressbar") as HTMLProgressElement).value).toBe(2);
    expect(screen.getByText("1 of 3")).toBeTruthy();
    expect(slot()).toBe("BANK_STATEMENT");
    expect(screen.getByText(/Without the bank statement the agents stop at the first step/)).toBeTruthy();
  });

  it("keeps Start analysis after a refresh, and names what is still missing", async () => {
    await open("DRAFT", ["BANK_STATEMENT", "FINANCIAL_STATEMENTS", "KYC", "UDYAM", "LOAN_APPLICATION"].map((t) => doc(t)));
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Start analysis" }).disabled).toBe(false);
    expect(screen.getByText(/Still missing: GST return \(GSTR-3B\)\. You can start now, but without it the case cannot be approved\./)).toBeTruthy();
  });
});

describe("Start analysis waits for the loan application", () => {
  const start = () => screen.getByRole<HTMLButtonElement>("button", { name: "Start analysis" });

  it("T-UI-190 with every other document it stays off and says why; no word invites to start", async () => {
    await open("DRAFT", ["BANK_STATEMENT", "FINANCIAL_STATEMENTS", "KYC", "UDYAM", "GST_RETURN_3B"].map((t) => doc(t)));
    expect(start().disabled).toBe(true);
    const help = document.getElementById(start().getAttribute("aria-describedby") ?? "")?.textContent;
    expect(help).toBe("Still missing: Loan application. Upload the loan application first. Without it there is no loan to work out.");
  });

  it("T-UI-190 with only the loan application it is on, as before for the others", async () => {
    await open("DRAFT", [doc("LOAN_APPLICATION")]);
    expect(start().disabled).toBe(false);
    expect(screen.getByText(/Without the bank statement the agents stop at the first step, so add it first/)).toBeTruthy();
  });
});

describe("a case that cannot take a document", () => {
  it.each([
    ["APPROVED", /decided, so no document can be added/],
    ["REJECTED", /decided, so no document can be added/],
    ["RUNNING", /agents are working/],
    ["AWAITING_APPROVAL", /sends it back first/],
  ])("%s says why and shows no form", async (status, why) => {
    await open(status, [doc("KYC")]);
    expect(screen.getByText(why)).toBeTruthy();
    expect(slot()).toBeUndefined();
    expect(screen.queryByRole("button", { name: "Start analysis" })).toBeNull();
  });

  it("a demo case that was loaded as data cannot be read again, and says so", async () => {
    await open("SENT_BACK", [doc("KYC", "SAMPLE")]);
    expect(screen.getByText(/loaded as ready data/)).toBeTruthy();
    expect(slot()).toBeUndefined();
  });
});
