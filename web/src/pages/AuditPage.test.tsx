// T-UI-36..40, 150..152, 155: the audit trail. The client is a fake: these tests prove what the screen shows and asks
// for; the chain itself is written and checked by the server (tests/api, tests/store).
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { AuditEventView, AuditListResponse, AuditVerifyResponse } from "../api/types";
import { ApiError } from "../errors";
import { ACTION_WORDS, type AuditClient, AuditView, dayText, eventWords, groupEvents, PAGE_SIZE, pageLabel, shortRef, timeText, UNKNOWN_ACTION, verifyWords } from "./AuditPage";

const REFUSED = "Tried to decide, and the system said no: an objection was still open";

function event(seq: number, over: Partial<AuditEventView> = {}): AuditEventView {
  return {
    seq,
    at: "2026-12-15T05:00:00Z",
    action: "DECISION_REFUSED",
    actor_user_id: "USR-1",
    actor_name: "officer1",
    actor_role: "officer",
    case_id: "CASE-B001",
    business: "Ganga Mills",
    subject_ref: null,
    error_code: "E-DEC-002",
    request_id: `req-${seq}`,
    event_hash: `${String(seq % 10).repeat(60)}abcd`,
    ...over,
  };
}
const signIn = (seq: number, over: Partial<AuditEventView> = {}) => event(seq, { action: "AUTH_LOGIN_SUCCEEDED", case_id: null, business: null, error_code: null, ...over });
const listOf = (items: AuditEventView[], total = items.length, page = 1): AuditListResponse => ({ items, page, page_size: PAGE_SIZE, total });
const listing = (items: AuditEventView[], total?: number) => ({ listAudit: vi.fn().mockResolvedValue(listOf(items, total)) });

function fakeClient(over: Partial<AuditClient> = {}): AuditClient {
  return {
    ...listing([event(2), signIn(1)]),
    verifyAudit: vi.fn().mockResolvedValue({ ok: true, events_checked: 2, first_broken_seq: null }),
    ...over,
  };
}
function show(client: AuditClient, isAdmin = false, caseId?: string) {
  return render(<MemoryRouter><AuditView client={client} isAdmin={isAdmin} caseId={caseId} /></MemoryRouter>);
}
const bodyRows = (box: HTMLElement) => Array.from(box.querySelectorAll<HTMLElement>("tbody tr:not(.audit-day)"));

describe("audit trail list", () => {
  it("T-UI-36: newest first, in sentences, with the business and its id", async () => {
    const { container } = show(fakeClient());
    await screen.findByText(REFUSED);
    const [first, second] = bodyRows(container);
    expect(within(first as HTMLElement).getByText("Officer")).toBeTruthy();
    expect(within(first as HTMLElement).getByRole("link", { name: "Ganga Mills" }).getAttribute("href")).toBe("/cases/CASE-B001");
    expect(within(first as HTMLElement).getByRole("link", { name: "CASE-B001" })).toBeTruthy();
    expect(within(second as HTMLElement).getByText("Signed in")).toBeTruthy();
    expect(screen.getByText("Lines 1 to 2 of 2, newest first")).toBeTruthy();
  });

  it("T-UI-36: stored text is shown as plain text, never as HTML", async () => {
    const hostile = "<img src=x onerror=alert(1)>";
    show(fakeClient(listing([event(1, { subject_ref: hostile, business: "<b>Bold</b>" })])));
    expect(await screen.findByRole("link", { name: "<b>Bold</b>" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Show technical details" }));
    expect(screen.getByText(hostile)).toBeTruthy();
    expect(document.querySelector("img, .audit-table b")).toBeNull();
  });

  it("T-UI-37: an empty diary says so", async () => {
    show(fakeClient(listing([])));
    expect(await screen.findByText("Nothing is in the diary yet.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("T-UI-37: a refused read shows the error with its code", async () => {
    show(fakeClient({ listAudit: vi.fn().mockRejectedValue(new ApiError("E-AUTH-003", 403, false, "req-9")) }));
    expect(await screen.findByText("Your role does not allow this action.")).toBeTruthy();
    expect(screen.getByText(/Code E-AUTH-003/)).toBeTruthy();
  });

  it("T-UI-39: pages through the diary, above and below the table", async () => {
    const list = listing([event(120)], 120);
    show(fakeClient(list));
    await screen.findByText(REFUSED);
    expect(list.listAudit).toHaveBeenLastCalledWith({ page: 1, pageSize: PAGE_SIZE, caseId: undefined, decisions: false });
    const [above, below] = screen.getAllByRole("button", { name: "Newer" }) as HTMLButtonElement[];
    expect(above?.disabled && below?.disabled).toBe(true);
    await userEvent.click(screen.getAllByRole("button", { name: "Older" })[1] as HTMLElement);
    expect(list.listAudit).toHaveBeenLastCalledWith({ page: 2, pageSize: PAGE_SIZE, caseId: undefined, decisions: false });
  });

  it("asks the server for the decisions only, from the first page", async () => {
    const list = listing([event(120, { action: "DECISION_ACCEPTED", decision: "APPROVE", error_code: null })], 120);
    show(fakeClient(list));
    await screen.findByText("Approved the loan");
    await userEvent.click(screen.getAllByRole("button", { name: "Older" })[0] as HTMLElement);
    await userEvent.click(screen.getByRole("button", { name: "Only decisions" }));
    expect(list.listAudit).toHaveBeenLastCalledWith({ page: 1, pageSize: PAGE_SIZE, caseId: undefined, decisions: true });
    expect(screen.getByRole("button", { name: "Only decisions" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("shows one case, with the way back to it", async () => {
    const list = listing([event(4), event(3, { action: "CASE_CREATED", error_code: null })]);
    show(fakeClient({ ...list, tryAudit: vi.fn() }), false, "CASE-B001");
    expect(await screen.findByText("2 lines about this case")).toBeTruthy();
    expect(list.listAudit).toHaveBeenLastCalledWith({ page: 1, pageSize: PAGE_SIZE, caseId: "CASE-B001", decisions: false });
    expect(screen.getByRole("heading", { name: "Audit trail for one case" })).toBeTruthy();
    expect(screen.getAllByRole("link", { name: "Ganga Mills" })[0]?.getAttribute("href")).toBe("/cases/CASE-B001");
    expect(screen.queryByText("What if someone tried to cheat?")).toBeNull();
  });
});

describe("the check of the seals", () => {
  it("T-UI-38: only an admin sees the check", async () => {
    show(fakeClient());
    await screen.findByText(REFUSED);
    expect(screen.queryByRole("button", { name: "Check now" })).toBeNull();
  });

  it("T-UI-38: an untouched diary is said in words, and the list reloads to show the check's own line", async () => {
    const client = fakeClient();
    show(client, true);
    await screen.findByText(REFUSED);
    await userEvent.click(screen.getByRole("button", { name: "Check now" }));
    expect(await screen.findByText("No, nothing was changed")).toBeTruthy();
    expect(screen.getByText("All 2 lines were checked. Every seal matches.")).toBeTruthy();
    expect(client.listAudit).toHaveBeenCalledTimes(2);
  });

  it("T-UI-38: a changed diary is an alert that names the first bad line", async () => {
    const broken: AuditVerifyResponse = { ok: false, events_checked: 7, first_broken_seq: 7 };
    show(fakeClient({ verifyAudit: vi.fn().mockResolvedValue(broken) }), true);
    await screen.findByText(REFUSED);
    await userEvent.click(screen.getByRole("button", { name: "Check now" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Yes, line 7 was changed");
  });

  it("T-UI-150: the check comes before the list", async () => {
    const { container } = show(fakeClient(), true);
    await screen.findByText(REFUSED);
    const check = screen.getByRole("region", { name: "Has anyone changed the diary?" });
    expect(check.compareDocumentPosition(container.querySelector("table") as Node)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(document.querySelector("#audit-title")?.textContent).toBe("Audit trail");
  });
});

describe("the words", () => {
  it("T-UI-40: every action the server can write is a sentence, and an unknown one is not a code", () => {
    const said = Object.keys(ACTION_WORDS).map((action) => eventWords(event(1, { action: action as AuditEventView["action"], error_code: null })));
    expect(said).toHaveLength(24);
    for (const words of said) expect(words).toMatch(/^[A-Z][a-z]/);
    expect(new Set(said).size).toBe(24);
    expect(said).not.toContain(UNKNOWN_ACTION);
    expect(eventWords(event(1, { action: "SOMETHING_NEW" as never }))).toBe(UNKNOWN_ACTION);
  });

  it("says what was decided, why a decision was refused, and what a status became", () => {
    const said = (over: Partial<AuditEventView>) => eventWords(event(1, { error_code: null, ...over }));
    expect((["APPROVE", "REJECT", "SEND_BACK"] as const).map((decision) => said({ action: "DECISION_ACCEPTED", decision }))).toEqual(["Approved the loan", "Rejected the loan", "Sent the case back"]);
    expect(said({ error_code: "E-DEC-006" })).toBe("Tried to decide, and the system said no: a hard rule did not pass");
    expect(said({ error_code: "E-NEW-001" })).toBe("Tried to decide, and the system said no");
    expect(said({ action: "CASE_STATUS_CHANGED", subject_ref: "REMOVED" })).toBe("Deleted the case from the list");
    expect(said({ action: "CASE_STATUS_CHANGED", subject_ref: "APPROVED" })).toMatch(/^Moved the case to its next stage: [a-z]/);
    expect(said({ action: "CASE_STATUS_CHANGED", subject_ref: "<b>odd</b>" })).toBe("Moved the case to its next stage");
    expect(said({ action: "AUDIT_CHAIN_VERIFIED", error_code: "E-AUD-001" })).toBe("Checked the diary, and found a line that was changed");
  });

  it("puts repeats together, but never two people, two cases or two days", () => {
    const paper = (seq: number, at: string, over: Partial<AuditEventView> = {}) => event(seq, { action: "DOCUMENT_REGISTERED", error_code: null, at, ...over });
    const at = "2026-12-15T05:00:00Z";
    expect(groupEvents([paper(5, "2026-12-15T05:02:00Z"), paper(4, at)]).map((g) => g.length)).toEqual([2]);
    expect(groupEvents([paper(5, at), paper(4, at, { case_id: "C2" }), paper(3, at, { case_id: "C2", actor_user_id: "USR-2" })])).toHaveLength(3);
    expect(groupEvents([paper(5, "2026-12-15T05:10:00Z"), paper(4, at)])).toHaveLength(2);
    expect(groupEvents([])).toEqual([]);
  });

  it("T-UI-40: the counts and the answer of the check", () => {
    expect(verifyWords({ ok: true, events_checked: 1, first_broken_seq: null })[1]).toContain("The one line was checked");
    expect(verifyWords({ ok: false, events_checked: 3, first_broken_seq: null })[0]).toBe("Yes, a line was changed");
    expect(pageLabel({ page: 2, page_size: 50, total: 230 }, 50)).toBe("Lines 51 to 100 of 230, newest first");
    expect(pageLabel({ page: 1, page_size: 50, total: 0 }, 0)).toBe("");
    expect(pageLabel({ page: 1, page_size: 50, total: 1 }, 1, "this case")).toBe("1 line about this case");
    expect(pageLabel({ page: 1, page_size: 50, total: 230 }, 50, "decisions")).toBe("Lines 1 to 50 of 230 about decisions, newest first");
  });

  it("cuts a long hash inside a reference, and only that", () => {
    expect(shortRef("DOC-1")).toBe("DOC-1");
    expect(shortRef(`X:${"a".repeat(60)}bcde`)).toMatch(/^X:a{8}…bcde$/);
  });
});

describe("audit trail look", () => {
  it("T-UI-151: four columns, and the line and the seal only on request", async () => {
    const { container } = show(fakeClient());
    await screen.findByText(REFUSED);
    const heads = () => Array.from(container.querySelectorAll("thead th")).map((th) => th.textContent);
    expect(heads()).toEqual(["Time", "Who", "What they did", "Business"]);
    expect(screen.queryByText("E-DEC-002")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Show technical details" }));
    expect(heads()).toEqual(["Time", "Who", "What they did", "Business", "Line and seal"]);
    expect(screen.getByText("E-DEC-002")).toBeTruthy();
    expect(screen.getByText("Line 2")).toBeTruthy();
    expect(screen.getByText("seal 22222222").getAttribute("title")).toBe(`${"2".repeat(60)}abcd`);
    expect(screen.getByText("DECISION_REFUSED by officer1")).toBeTruthy();
  });

  it("T-UI-152: a line without a case has a muted dash, and the system is named", async () => {
    const { container } = show(fakeClient(listing([signIn(1, { action: "JOB_REQUEUED", actor_user_id: null, actor_name: null, actor_role: null })])));
    await screen.findByText("The system");
    expect(container.querySelector("tbody .audit-business .muted")?.textContent).toBe("—");
  });

  it("T-UI-155: one row for each day, and times a person reads", async () => {
    expect(dayText("2026-12-23T07:05:00Z", "Asia/Kolkata")).toBe("23 December 2026");
    expect(dayText("2026-09-01T18:30:00Z", "Asia/Kolkata")).toBe("2 September 2026");
    expect(timeText("2026-12-23T07:05:00Z", "Asia/Kolkata")).toBe("12:35 pm");
    expect(timeText("2026-12-23T07:05:00Z", "UTC")).toBe("7:05 am");
    expect(timeText("not a date")).toBe("not a date");
    const { container } = show(fakeClient(listing([event(3), signIn(2), signIn(1, { at: "2026-12-10T05:00:00Z" })])));
    await screen.findByText(REFUSED);
    expect(Array.from(container.querySelectorAll(".audit-day")).map((r) => r.textContent)).toEqual([dayText("2026-12-15T05:00:00Z"), dayText("2026-12-10T05:00:00Z")]);
  });
});
