// T-UI-83..: the New case screen (guide page 18). Business name only, then the upload page. The client is a fake.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { CaseDetail } from "../api/types";
import { ApiError } from "../errors";
import { type NewCaseClient, NewCaseView } from "./NewCasePage";

const created = { case_id: "CASE-N001", applicant_label: "Meruva Textiles", status: "DRAFT" } as unknown as CaseDetail;

function show(client: NewCaseClient, canCreate = true) {
  return render(
    <MemoryRouter initialEntries={["/cases/new"]}>
      <Routes>
        <Route path="/cases/new" element={<NewCaseView client={client} canCreate={canCreate} />} />
        <Route path="/cases" element={<p>case list page</p>} />
        <Route path="/cases/:caseId/upload" element={<p>upload page</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

const create = (value: string) => userEvent.type(screen.getByLabelText("Business name"), value);
const submit = () => screen.getByRole("button", { name: "Create and upload documents" }) as HTMLButtonElement;

describe("new case", () => {
  it("T-UI-83 asks for the business name and an e-mail that is not required, and says the amount is not typed here", () => {
    show({ createCase: vi.fn() });
    expect(screen.getByRole("heading", { name: "New case" })).toBeTruthy();
    expect(screen.getAllByRole("textbox")).toHaveLength(2);
    expect(screen.getByText("Not required. We use it only to tell them the decision.")).toBeTruthy();
    expect(screen.getByText(/The amount is read from the loan application\./)).toBeTruthy();
    expect(screen.getByRole("link", { name: /All cases/ }).getAttribute("href")).toBe("/cases");
  });

  it("T-UI-84 the button is off for an empty or blank name and on for 1 to 120 characters", async () => {
    show({ createCase: vi.fn() });
    expect(submit().disabled).toBe(true);
    await create("   ");
    expect(submit().disabled).toBe(true);
    await userEvent.clear(screen.getByLabelText("Business name"));
    await create("A");
    expect(submit().disabled).toBe(false);
    await userEvent.clear(screen.getByLabelText("Business name"));
    await userEvent.click(screen.getByLabelText("Business name"));
    await userEvent.paste("x".repeat(130));
    expect((screen.getByLabelText("Business name") as HTMLInputElement).value).toHaveLength(120);
    expect(submit().disabled).toBe(false);
  });

  it("T-UI-85 creates the case with the trimmed name and one key, then goes to its upload page", async () => {
    const createCase = vi.fn().mockResolvedValue(created);
    show({ createCase });
    await create("  Meruva Textiles  ");
    await userEvent.click(submit());
    expect(await screen.findByText("upload page")).toBeTruthy();
    expect(createCase).toHaveBeenCalledTimes(1);
    const [label, key] = createCase.mock.calls[0] as [string, string];
    expect(label).toBe("Meruva Textiles");
    expect(key.length).toBeGreaterThanOrEqual(16);
  });

  it("a wrong e-mail address is said at the field, a right one goes along", async () => {
    const createCase = vi.fn().mockResolvedValue(created);
    show({ createCase });
    await create("Meruva Textiles");
    const field = screen.getByLabelText("E-mail of the business");
    await userEvent.type(field, "accounts@meruva");
    await userEvent.click(submit());
    expect(screen.getByText(/This is not an e-mail address/)).toBeTruthy();
    expect(createCase).not.toHaveBeenCalled();
    await userEvent.type(field, ".example");
    await userEvent.click(submit());
    expect((createCase.mock.calls[0] as string[])[2]).toBe("accounts@meruva.example");
  });

  it("T-UI-86 a double click sends one request", async () => {
    let finish: (value: CaseDetail) => void = () => undefined;
    const createCase = vi.fn().mockImplementation(() => new Promise<CaseDetail>((resolve) => (finish = resolve)));
    show({ createCase });
    await create("Meruva Textiles");
    await userEvent.dblClick(submit());
    expect(createCase).toHaveBeenCalledTimes(1);
    finish(created);
    expect(await screen.findByText("upload page")).toBeTruthy();
  });

  it("T-UI-87 a refused creation stays on the page and shows the message with its code", async () => {
    const createCase = vi.fn().mockRejectedValue(new ApiError("E-API-002", 422, false, null, {}));
    show({ createCase });
    await create("Meruva Textiles");
    await userEvent.click(submit());
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("E-API-002");
    expect(screen.queryByText("upload page")).toBeNull();
  });

  it("T-UI-88 a retry after a lost answer reuses the key; after a refusal it uses a new one", async () => {
    const createCase = vi
      .fn()
      .mockRejectedValueOnce(new ApiError("E-NET-001", 0, true, null, {}))
      .mockRejectedValueOnce(new ApiError("E-API-002", 422, false, null, {}))
      .mockRejectedValueOnce(new ApiError("E-API-002", 422, false, null, {}));
    show({ createCase });
    await create("Meruva Textiles");
    await userEvent.click(submit());
    await screen.findByRole("alert");
    await userEvent.click(submit());
    await screen.findByText(/E-API-002/);
    await userEvent.click(submit());
    await vi.waitFor(() => expect(createCase).toHaveBeenCalledTimes(3));
    const keys = createCase.mock.calls.map((call) => call[1] as string);
    expect(keys[1]).toBe(keys[0]); // the first failure was retryable
    expect(keys[2]).not.toBe(keys[1]); // the second was a refusal
  });

  it("T-UI-89 someone who cannot create a case sees why and no form", () => {
    show({ createCase: vi.fn() }, false);
    expect(screen.getByText("Only officers and admins can create cases.")).toBeTruthy();
    expect(screen.queryByLabelText("Business name")).toBeNull();
  });

  it("T-UI-90 the screen never says a case can be approved", () => {
    show({ createCase: vi.fn() });
    expect(document.body.textContent).not.toMatch(/approv/i);
  });

  it("T-UI-91 the business name is typed text, never HTML", async () => {
    const createCase = vi.fn().mockResolvedValue(created);
    show({ createCase });
    await create("<b>Bold</b> & Sons");
    expect(document.querySelector("b")).toBeNull();
    await userEvent.click(submit());
    expect((createCase.mock.calls[0] as [string])[0]).toBe("<b>Bold</b> & Sons");
  });

  it("T-UI-105 the first of four steps is open, and the documents to keep ready are named beside the form", () => {
    show({ createCase: vi.fn() });
    expect(document.querySelector("[aria-current=step]")?.textContent).toContain("Name the business");
    expect(document.querySelectorAll(".case-steps li")).toHaveLength(4);
    const ready = screen.getByRole("region", { name: "Keep these ready for the next step" });
    expect(ready.textContent).toContain("6 needed");
    expect(ready.textContent).toContain("3 optional");
    expect(ready.querySelectorAll("li")).toHaveLength(9);
    expect(ready.textContent).toContain("Income tax returnStored, not read yet");
  });
});
