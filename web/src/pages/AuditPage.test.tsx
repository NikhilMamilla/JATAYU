// T-UI-36..40, 150..152, 155: the audit trail screen (W3-RS-04; look from UI guide v2 page 18). The client is a fake: these tests prove what the screen shows and
// asks for; the chain itself is written and verified by the server (tests/api, tests/store).
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { AuditEventView, AuditListResponse, AuditVerifyResponse } from "../api/types";
import { ApiError } from "../errors";
import { ACTION_LABELS, type AuditClient, AuditView, PAGE_SIZE, pageLabel, verifyMessage, whenText } from "./AuditPage";

function event(seq: number, over: Partial<AuditEventView> = {}): AuditEventView {
  return {
    seq,
    at: "2026-12-15T05:00:00Z",
    action: "DECISION_REFUSED",
    actor_user_id: "USR-OFFICER1",
    case_id: "CASE-B001",
    subject_ref: null,
    error_code: "E-DEC-002",
    request_id: `req-${seq}`,
    event_hash: `${String(seq % 10).repeat(60)}abcd`,
    ...over,
  };
}

function listOf(items: AuditEventView[], total = items.length, page = 1): AuditListResponse {
  return { items, page, page_size: PAGE_SIZE, total };
}

function fakeClient(over: Partial<AuditClient> = {}): AuditClient {
  return {
    listAudit: vi.fn().mockResolvedValue(listOf([event(2), event(1, { action: "AUTH_LOGIN_SUCCEEDED", case_id: null, error_code: null })])),
    verifyAudit: vi.fn().mockResolvedValue({ ok: true, events_checked: 2, first_broken_seq: null }),
    ...over,
  };
}

function show(client: AuditClient, isAdmin = false) {
  return render(
    <MemoryRouter>
      <AuditView client={client} isAdmin={isAdmin} />
    </MemoryRouter>,
  );
}

describe("audit trail list", () => {
  it("T-UI-36: lists events newest first, each action in words, with its case, code and a short hash", async () => {
    show(fakeClient());
    const rows = await screen.findAllByRole("row");
    const bodyRow = (i: number): HTMLElement => {
      const row = rows[i + 1]; // the header row first
      if (!row) throw new Error(`no body row ${i}`);
      return row;
    };
    expect(within(bodyRow(0)).getByText("Decision refused")).toBeTruthy();
    expect(within(bodyRow(0)).getByText("E-DEC-002")).toBeTruthy();
    expect(within(bodyRow(0)).getByRole("link", { name: "CASE-B001" }).getAttribute("href")).toBe("/cases/CASE-B001");
    expect(within(bodyRow(0)).getByText("22222222…abcd")).toBeTruthy();
    expect(within(bodyRow(1)).getByText("Signed in")).toBeTruthy();
    expect(screen.getByText("Events 1 to 2 of 2")).toBeTruthy();
  });

  it("T-UI-36: stored text is shown as plain text, never as HTML", async () => {
    const hostile = "<img src=x onerror=alert(1)>";
    show(fakeClient({ listAudit: vi.fn().mockResolvedValue(listOf([event(1, { subject_ref: hostile })])) }));
    expect(await screen.findByText(`· ${hostile}`)).toBeTruthy();
    expect(document.querySelector("img")).toBeNull();
  });

  it("T-UI-37: an empty log says so", async () => {
    show(fakeClient({ listAudit: vi.fn().mockResolvedValue(listOf([])) }));
    expect(await screen.findByText("No audit events yet.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("T-UI-37: a refused read shows the error with its code", async () => {
    const refused = new ApiError("E-AUTH-003", 403, false, "req-9");
    show(fakeClient({ listAudit: vi.fn().mockRejectedValue(refused) }));
    expect(await screen.findByText("Your role does not allow this action.")).toBeTruthy();
    expect(screen.getByText(/Code E-AUTH-003/)).toBeTruthy();
  });

  it("T-UI-39: pages through the log, newest page first", async () => {
    const listAudit = vi.fn().mockResolvedValue(listOf([event(120)], 120));
    show(fakeClient({ listAudit }));
    await screen.findByText("Decision refused");
    expect(listAudit).toHaveBeenLastCalledWith({ page: 1, pageSize: PAGE_SIZE, caseId: undefined });
    expect((screen.getByRole("button", { name: "Newer" }) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Older" }));
    expect(listAudit).toHaveBeenLastCalledWith({ page: 2, pageSize: PAGE_SIZE, caseId: undefined });
  });
});

describe("chain check", () => {
  it("T-UI-38: only an admin sees the check", async () => {
    show(fakeClient());
    await screen.findByText("Decision refused");
    expect(screen.queryByRole("button", { name: "Verify the hash chain" })).toBeNull();
  });

  it("T-UI-38: an intact chain is said in words, and the list reloads to show the check's own event", async () => {
    const client = fakeClient();
    show(client, true);
    await screen.findByText("Decision refused");
    await userEvent.click(screen.getByRole("button", { name: "Verify the hash chain" }));
    expect(await screen.findByRole("status")).toBeTruthy();
    expect(screen.getByText(/Chain intact: 2 events checked/)).toBeTruthy();
    expect(client.listAudit).toHaveBeenCalledTimes(2);
  });

  it("T-UI-38: a broken chain is an alert that names the first bad event", async () => {
    const broken: AuditVerifyResponse = { ok: false, events_checked: 7, first_broken_seq: 7 };
    show(fakeClient({ verifyAudit: vi.fn().mockResolvedValue(broken) }), true);
    await screen.findByText("Decision refused");
    await userEvent.click(screen.getByRole("button", { name: "Verify the hash chain" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Chain broken at event #7");
  });
});

describe("wording helpers", () => {
  it("T-UI-40: every audit action has words, and the helpers say the right thing", () => {
    for (const label of Object.values(ACTION_LABELS)) expect(label.length).toBeGreaterThan(0);
    expect(verifyMessage({ ok: true, events_checked: 1, first_broken_seq: null })).toContain("1 event checked");
    expect(verifyMessage({ ok: false, events_checked: 3, first_broken_seq: null })).toContain("an unknown event");
    expect(pageLabel(2, 50, 50, 230)).toBe("Events 51 to 100 of 230");
    expect(pageLabel(1, 50, 0, 0)).toBe("");
  });
});

describe("audit trail look (UI guide v2 page 18)", () => {
  it("T-UI-150: the chain check comes first, above the list, and only for an admin", async () => {
    const { container } = show(fakeClient(), true);
    await screen.findByText("Decision refused");
    const check = container.querySelector(".audit-check");
    const table = container.querySelector("table");
    expect(check && table).toBeTruthy();
    expect(check?.compareDocumentPosition(table as Node) ?? 0).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(within(check as HTMLElement).getByRole("heading", { name: "Chain check" })).toBeTruthy();
    expect(within(check as HTMLElement).getByRole("button", { name: "Verify the hash chain" })).toBeTruthy();
  });

  it("T-UI-150: an officer sees the list without the chain check", async () => {
    const { container } = show(fakeClient());
    await screen.findByText("Decision refused");
    expect(container.querySelector(".audit-check")).toBeNull();
    expect(document.querySelector("#audit-title")?.textContent).toBe("Audit trail");
  });

  it("T-UI-151: columns in the guide's order, then who and code; the table scrolls sideways in its own box", async () => {
    const { container } = show(fakeClient());
    await screen.findByText("Decision refused");
    const heads = Array.from(container.querySelectorAll("thead th")).map((th) => th.textContent);
    expect(heads).toEqual(["#", "What", "Case", "Hash", "When", "Who", "Code"]);
    expect(container.querySelector(".audit-table > table")).toBeTruthy();
  });

  it("T-UI-152: the hash is mono with the full hash on hover; a missing case or code is a muted dash", async () => {
    const { container } = show(fakeClient());
    await screen.findByText("Signed in");
    const rows = container.querySelectorAll("tbody tr");
    const hash = rows[0]?.querySelector("code.audit-hash");
    expect(hash?.getAttribute("title")).toBe(`${"2".repeat(60)}abcd`);
    const dashes = Array.from(rows[1]?.querySelectorAll("td .muted") ?? []).map((el) => el.textContent);
    expect(dashes).toEqual(["—", "—"]);
  });
});

describe("audit trail dates (UI guide v2 page 18)", () => {
  it("T-UI-155: a date reads as '23 Dec 2026, 12:35 pm'; an unreadable one is shown as sent", () => {
    expect(whenText("2026-12-23T07:05:00Z", "Asia/Kolkata")).toBe("23 Dec 2026, 12:35 pm");
    expect(whenText("2026-12-23T07:05:00Z", "UTC")).toBe("23 Dec 2026, 7:05 am");
    expect(whenText("2026-09-01T18:30:00Z", "Asia/Kolkata")).toBe("2 Sep 2026, 12:00 am");
    expect(whenText("2026-01-05T06:30:00Z", "Asia/Kolkata")).toBe("5 Jan 2026, 12:00 pm");
    expect(whenText("not a date")).toBe("not a date");
  });

  it("T-UI-155: each row shows its time in those words, in the browser's time zone", async () => {
    const { container } = show(fakeClient());
    await screen.findByText("Decision refused");
    const when = container.querySelector("tbody tr td.audit-when")?.textContent ?? "";
    expect(when).toBe(whenText("2026-12-15T05:00:00Z"));
    expect(when).toMatch(/^\d{1,2} [A-Z][a-z]{2} 2026, \d{1,2}:\d{2} (am|pm)$/);
  });
});
