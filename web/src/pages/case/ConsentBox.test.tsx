// H6: the consent record on the case and on the New case screen. The client is a fake.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { expect, test, vi } from "vitest";

import type { CaseDetail, ConsentListView } from "../../api/types";
import { ApiError } from "../../errors";
import { NewCaseView } from "../NewCasePage";
import { ConsentBox } from "./ConsentBox";

const NOTE = "This is a record of consent. It is not by itself compliance with the data protection law.";
const RECORD = { consent_id: "CNS-1", basis: "SIGNED_FORM", purpose: "Assess this loan application", notice_version: "v1", recorded_by_name: "officer1", recorded_at: "2026-12-28T05:30:00+00:00" } as const;
const list = (records: ConsentListView["records"] = []): ConsentListView => ({ case_id: "C1", records, note: NOTE });

test("the records are shown, oldest first, always with the note", async () => {
  const client = { getConsent: vi.fn(async () => list([RECORD, { ...RECORD, consent_id: "CNS-2", basis: "ON_A_CALL", notice_version: "v2" }])), recordConsent: vi.fn() };
  render(<ConsentBox caseId="C1" client={client as never} canRecord={false} />);
  expect(await screen.findByText(NOTE)).toBeTruthy();
  const items = screen.getAllByRole("listitem").map((li) => li.textContent ?? "");
  expect(items[0]).toMatch(/^A signed form, notice v1: Assess this loan application/);
  expect(items[1]).toMatch(/^On a call, notice v2/);
  expect(items[0]).toContain("Recorded by officer1");
  expect(screen.queryByRole("form", { name: "Record consent" })).toBeNull(); // an analyst reads only
});

test("an officer records consent; the list is read again; nothing is sent before a basis is chosen", async () => {
  const getConsent = vi.fn().mockResolvedValueOnce(list()).mockResolvedValueOnce(list([RECORD]));
  const recordConsent = vi.fn(async () => RECORD);
  render(<ConsentBox caseId="C1" client={{ getConsent, recordConsent } as never} canRecord />);
  expect(await screen.findByText("No consent has been recorded for this case.")).toBeTruthy();
  const button = screen.getByRole("button", { name: "Record consent" }) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  await userEvent.selectOptions(screen.getByLabelText("How the applicant gave consent"), "SIGNED_FORM");
  await userEvent.click(button);
  expect(recordConsent).toHaveBeenCalledWith("C1", { basis: "SIGNED_FORM", purpose: "Assess this loan application", notice_version: "v1" });
  expect(await screen.findByText(/Recorded by officer1/)).toBeTruthy();
});

test("a notice version with a space is refused before it is sent", async () => {
  const recordConsent = vi.fn();
  render(<ConsentBox caseId="C1" client={{ getConsent: vi.fn(async () => list()), recordConsent } as never} canRecord />);
  await userEvent.selectOptions(await screen.findByLabelText("How the applicant gave consent"), "ELECTRONIC");
  const notice = screen.getByLabelText("Version of the notice shown");
  await userEvent.clear(notice);
  await userEvent.type(notice, "v 2");
  expect((screen.getByRole("button", { name: "Record consent" }) as HTMLButtonElement).disabled).toBe(true);
  expect(recordConsent).not.toHaveBeenCalled();
});

test("when the records can't be read it says so", async () => {
  const getConsent = vi.fn(async () => { throw new ApiError("E-NET-002", 0, false, null); });
  render(<ConsentBox caseId="C1" client={{ getConsent, recordConsent: vi.fn() } as never} canRecord />);
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Record consent" })).toBeNull();
});

const created = { case_id: "CASE-N001", applicant_label: "Meruva Textiles", status: "DRAFT" } as unknown as CaseDetail;

function newCase(client: object) {
  return render(
    <MemoryRouter initialEntries={["/cases/new"]}>
      <Routes>
        <Route path="/cases/new" element={<NewCaseView client={client as never} canCreate />} />
        <Route path="/cases/:caseId/upload" element={<p>upload page</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

test("New case: consent is recorded right after the case is made, then the upload page opens", async () => {
  const createCase = vi.fn(async () => created);
  const recordConsent = vi.fn(async () => RECORD);
  newCase({ createCase, recordConsent });
  await userEvent.type(screen.getByLabelText("Business name"), "Meruva Textiles");
  await userEvent.click(screen.getByRole("checkbox", { name: "Record that the applicant gave consent" }));
  const button = screen.getByRole("button", { name: "Create and upload documents" }) as HTMLButtonElement;
  expect(button.disabled).toBe(true); // ticked, but no basis yet
  await userEvent.selectOptions(screen.getByLabelText("How the applicant gave consent"), "ON_A_CALL");
  await userEvent.click(button);
  expect(await screen.findByText("upload page")).toBeTruthy();
  expect(recordConsent).toHaveBeenCalledWith("CASE-N001", { basis: "ON_A_CALL", purpose: "Assess this loan application", notice_version: "v1" });
});

test("New case: without the tick no consent is sent, and the case is made as before", async () => {
  const createCase = vi.fn(async () => created);
  const recordConsent = vi.fn();
  newCase({ createCase, recordConsent });
  await userEvent.type(screen.getByLabelText("Business name"), "Meruva Textiles");
  await userEvent.click(screen.getByRole("button", { name: "Create and upload documents" }));
  expect(await screen.findByText("upload page")).toBeTruthy();
  expect(recordConsent).not.toHaveBeenCalled();
});

test("New case: if the consent can't be recorded, the case is not made twice and the screen says so", async () => {
  const createCase = vi.fn(async () => created);
  const recordConsent = vi.fn(async () => { throw new ApiError("E-NET-002", 0, true, null); });
  newCase({ createCase, recordConsent });
  await userEvent.type(screen.getByLabelText("Business name"), "Meruva Textiles");
  await userEvent.click(screen.getByRole("checkbox", { name: "Record that the applicant gave consent" }));
  await userEvent.selectOptions(screen.getByLabelText("How the applicant gave consent"), "SIGNED_FORM");
  await userEvent.click(screen.getByRole("button", { name: "Create and upload documents" }));
  expect(await screen.findByText(/The case was made, but the consent was not recorded\./)).toBeTruthy();
  expect((screen.getByRole("button", { name: "Create and upload documents" }) as HTMLButtonElement).disabled).toBe(true);
  expect(screen.getByRole("link", { name: "Go on to upload documents" }).getAttribute("href")).toBe("/cases/CASE-N001/upload");
  expect(createCase).toHaveBeenCalledTimes(1);
});
