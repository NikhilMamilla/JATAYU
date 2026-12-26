// T-UI-66..: the case list screen (guide page 14). The client is a fake: these tests prove what the screen shows.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { CaseListResponse, CaseSummary } from "../api/types";
import { ApiError } from "../errors";
import { type CaseListClient, CaseListView, formatWhen } from "./CaseListPage";

function row(over: Partial<CaseSummary> = {}): CaseSummary {
  return {
    case_id: "CASE-RW-A",
    case_version: 3,
    applicant_label: "Meruva Textiles",
    requested_amount_paise: 200000000,
    status: "AWAITING_APPROVAL",
    synthetic: true,
    updated_at: "2026-12-21T08:49:00Z",
    ...over,
  };
}

function list(items: CaseSummary[], total = items.length): CaseListResponse {
  return { items, page: 1, page_size: 20, total, synthetic: true };
}

function show(client: CaseListClient) {
  return render(
    <MemoryRouter>
      <CaseListView client={client} />
    </MemoryRouter>,
  );
}

describe("case list", () => {
  it("T-UI-66 the columns are business, asked for, status, why, updated, open, in that order", async () => {
    show({ listCases: vi.fn().mockResolvedValue(list([row()])) });
    await screen.findByText("Meruva Textiles");
    const headers = screen.getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers).toEqual(["Business", "Asked for", "Status", "Why", "Updated", "Open"]);
  });

  it("T-UI-67 a row shows the business, the case id as a link whose whole text is the id, the amount and the status in words", async () => {
    show({ listCases: vi.fn().mockResolvedValue(list([row()])) });
    const link = await screen.findByRole("link", { name: "CASE-RW-A" });
    expect(link.textContent).toBe("CASE-RW-A");
    expect(link.getAttribute("href")).toBe("/cases/CASE-RW-A");
    const cells = within(link.closest("tr") as HTMLElement).getAllByRole("cell");
    expect(cells[0]?.textContent).toBe("Meruva TextilesCASE-RW-A");
    expect(cells[1]?.textContent).toBe("₹20,00,000");
    expect(cells[1]?.className).toContain("num");
    expect(cells[2]?.textContent).toContain("Waiting for an officer");
  });

  it("T-UI-68 a missing business name and a missing amount show a dash, never a made-up value", async () => {
    show({ listCases: vi.fn().mockResolvedValue(list([row({ applicant_label: null, requested_amount_paise: null })])) });
    const link = await screen.findByRole("link", { name: "CASE-RW-A" });
    const cells = within(link.closest("tr") as HTMLElement).getAllByRole("cell");
    expect(cells[0]?.textContent).toBe("—CASE-RW-A");
    expect(cells[1]?.textContent).toBe("—");
  });

  it("T-UI-69 the foot line counts the cases and says they are made up", async () => {
    show({ listCases: vi.fn().mockResolvedValue(list([row(), row({ case_id: "CASE-RW-B" })])) });
    expect(await screen.findByText("2 of 2 cases · made-up data")).toBeTruthy();
  });

  it("T-UI-70 one case is singular", async () => {
    show({ listCases: vi.fn().mockResolvedValue(list([row()])) });
    expect(await screen.findByText("1 of 1 case · made-up data")).toBeTruthy();
  });

  it("T-UI-71 no cases is a note, not an error", async () => {
    show({ listCases: vi.fn().mockResolvedValue(list([])) });
    const note = await screen.findByText("No cases yet.");
    expect(note.closest("[role=status]")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("T-UI-72 a failed load shows the friendly message with its code", async () => {
    const error = new ApiError("E-NET-001", 0, true, null, {});
    show({ listCases: vi.fn().mockRejectedValue(error) });
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("E-NET-001");
  });

  it("T-UI-73 the time is the day, the month in words and a 12-hour clock", () => {
    expect(formatWhen("2026-12-21T08:49:00Z", "Asia/Kolkata")).toBe("21 Dec 2026, 2:19 pm");
    expect(formatWhen("2026-12-21T18:05:00Z", "Asia/Kolkata")).toBe("21 Dec 2026, 11:35 pm");
  });

  it("T-UI-74 text from the business name is plain text, never HTML", async () => {
    show({ listCases: vi.fn().mockResolvedValue(list([row({ applicant_label: "<b>Bold</b> & Sons" })])) });
    await screen.findByText("<b>Bold</b> & Sons");
    expect(document.querySelector("b")).toBeNull();
  });

  it("T-UI-92 officers and admins get a New case button that goes to the new case screen; others do not", async () => {
    const withButton = render(
      <MemoryRouter>
        <CaseListView client={{ listCases: vi.fn().mockResolvedValue(list([row()])) }} canCreate />
      </MemoryRouter>,
    );
    const link = await screen.findByRole("link", { name: /New case/ });
    expect(link.getAttribute("href")).toBe("/cases/new");
    withButton.unmount();
    show({ listCases: vi.fn().mockResolvedValue(list([row()])) });
    await screen.findByText("Meruva Textiles");
    expect(screen.queryByRole("link", { name: /New case/ })).toBeNull();
  });

  /** 230 cases on three pages; the server gives at most 100 at once. */
  function paged() {
    const all = Array.from({ length: 230 }, (_, i) => row({ case_id: `CASE-${i}`, applicant_label: i === 229 ? "Zari Looms" : `Firm ${i}`, status: i < 5 ? "DRAFT" : i === 229 ? "REJECTED" : "NEEDS_DOCS" }));
    return vi.fn(async ({ page = 1, pageSize = 20 }: { page?: number; pageSize?: number } = {}) => ({ items: all.slice((page - 1) * pageSize, page * pageSize), page, page_size: pageSize, total: all.length, synthetic: true }));
  }
  const count = (name: RegExp) => screen.getByRole("button", { name }).querySelector("strong")?.textContent;

  it("counts, filters and searches in every case, also in those of a later page", async () => {
    const listCases = paged();
    show({ listCases });
    expect(await screen.findByText("230 of 230 cases · made-up data")).toBeTruthy();
    expect(listCases).toHaveBeenCalledTimes(3);
    expect([/All cases/, /Waiting for an officer/, /Need attention/, /Decided by a person/, /Not analysed yet/].map(count)).toEqual(["230", "0", "224", "1", "5"]);
    await userEvent.click(screen.getByRole("button", { name: /Decided by a person/ }));
    expect(screen.getAllByRole("row")).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Zari Looms" })).toBeTruthy();
    expect(count(/All cases/)).toBe("230"); // the counts stay the counts of everything
    await userEvent.click(screen.getByRole("button", { name: /All cases/ }));
    await userEvent.type(screen.getByRole("searchbox"), "zari");
    expect(screen.getByText("1 of 230 cases · made-up data")).toBeTruthy();
  });

  it("says that nothing matches, and one button shows everything again", async () => {
    show({ listCases: vi.fn().mockResolvedValue(list([row()])) });
    await userEvent.type(await screen.findByRole("searchbox"), "case-rw-b");
    expect(screen.getByText("No case matches.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Show all cases" }));
    expect(screen.getByText("Meruva Textiles")).toBeTruthy();
    expect((screen.getByRole("searchbox") as HTMLInputElement).value).toBe("");
  });

  it("opens the case from anywhere in its row", async () => {
    render(
      <MemoryRouter initialEntries={["/cases"]}>
        <Routes>
          <Route path="/cases" element={<CaseListView client={{ listCases: vi.fn().mockResolvedValue(list([row()])) }} />} />
          <Route path="/cases/:id" element={<p>The case</p>} />
        </Routes>
      </MemoryRouter>,
    );
    await userEvent.click(await screen.findByText("₹20,00,000"));
    await waitFor(() => expect(screen.getByText("The case")).toBeTruthy());
  });
});
