// The case page refreshes itself quietly while the worker has the case (Queued or Analysing), every POLL_MS. It stops
// when the status changes, when the page is left or on an error, and never runs while a decision is possible.
import { act, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CaseDetail, CaseStatus, ReviewPacket } from "../api/types";
import { ApiError } from "../errors";
import { CaseDetailPage, POLL_MS } from "./CaseDetailPage";

const api = vi.hoisted(() => ({ getCase: vi.fn(), getReview: vi.fn(), startRun: vi.fn() }));
const auth = vi.hoisted(() => ({ client: {} as unknown, session: { user: { username: "u1", role: "officer" } } }));
auth.client = api;
vi.mock("../auth/AuthContext", () => ({ useAuth: () => auth }));

function detail(status: CaseStatus): CaseDetail {
  return {
    case_id: "CASE-N001",
    applicant_label: "SYNTHETIC N",
    requested_amount_paise: 200_000_000,
    status,
    case_version: 3,
    run_no: 1,
    updated_at: "2026-12-23T05:00:00Z",
    created_at: "2026-12-23T04:00:00Z",
    created_by: "u-dev-seed",
    synthetic: true,
    status_history: [{ status, at: "2026-12-23T05:00:00Z" }],
  } as unknown as CaseDetail;
}

function packet(): ReviewPacket {
  return {
    case_id: "CASE-N001",
    case_version: 3,
    run_no: 1,
    status: "AWAITING_APPROVAL",
    proposal_hash: "a".repeat(64),
    cam_hash: "b".repeat(64),
    proposal: { amount_paise: 100, tenure_months: 12, emi_paise: 10, risk_grade: "B" },
    blocking: { blocked: false, open_objections: 0, open_hard: 0, open_critical: 0, reasons: [] },
    cam: { sentences: [], limitations: [], deleted_count: 0 },
    objections: [],
    policy_results: [],
    metrics: [],
  } as unknown as ReviewPacket;
}

const noPacket = () => new ApiError("E-API-008", 409, false, "req-1", { missing: "RUN" });

function show(status: CaseStatus) {
  api.getCase.mockResolvedValue(detail(status));
  if (status === "AWAITING_APPROVAL") api.getReview.mockResolvedValue(packet());
  else api.getReview.mockRejectedValue(noPacket());
}

async function openCase(status: CaseStatus) {
  show(status);
  const view = render(
    <MemoryRouter initialEntries={["/cases/CASE-N001"]}>
      <Routes>
        <Route path="/cases/:caseId" element={<CaseDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
  await act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });
  expect(screen.getByRole("heading", { level: 1 })).toBeTruthy();
  return view;
}

/** Lets the clock run on by `ms` and settles the requests it started. */
async function wait(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  api.getCase.mockReset();
  api.getReview.mockReset();
});
afterEach(() => {
  vi.useRealTimers();
});

describe("quiet refresh while the analysis runs", () => {
  it("starts on a queued case, keeps the page on screen, and follows Queued, Analysing, Waiting for an officer", async () => {
    await openCase("QUEUED");
    expect(api.getCase).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/updates itself every 3 seconds/)).toBeTruthy();
    const title = screen.getByRole("heading", { level: 1 });

    show("RUNNING");
    await wait(POLL_MS - 1);
    expect(api.getCase).toHaveBeenCalledTimes(1); // not before 3 seconds
    await wait(1);
    expect(api.getCase).toHaveBeenCalledTimes(2);
    expect(screen.queryByText("Loading case…")).toBeNull();
    expect(screen.getByRole("heading", { level: 1 })).toBe(title); // the same element: the page did not jump
    expect(screen.getAllByText("Analysing").length).toBeGreaterThan(0);

    show("AWAITING_APPROVAL");
    await wait(POLL_MS);
    expect(api.getCase).toHaveBeenCalledTimes(3);
    expect(screen.getAllByText("Waiting for an officer").length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "Your decision" })).toBeTruthy();
    expect(screen.queryByText(/updates itself/)).toBeNull();

    // stopped: the status left Queued and Analysing, and a decision is now possible
    await wait(POLL_MS * 5);
    expect(api.getCase).toHaveBeenCalledTimes(3);
  });

  it("stops when the status changes to one the worker does not hold", async () => {
    await openCase("RUNNING");
    show("NEEDS_DOCS");
    await wait(POLL_MS);
    expect(api.getCase).toHaveBeenCalledTimes(2);
    expect(screen.getAllByText("Needs documents").length).toBeGreaterThan(0);
    await wait(POLL_MS * 5);
    expect(api.getCase).toHaveBeenCalledTimes(2);
  });

  it("stops on an error, says so and keeps what was on screen", async () => {
    await openCase("QUEUED");
    api.getCase.mockRejectedValue(new ApiError("E-API-500", 500, true, "req-9", {}));
    await wait(POLL_MS);
    expect(api.getCase).toHaveBeenCalledTimes(2);
    expect(screen.getByText(/stopped updating itself/)).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain("CASE-N001");
    await wait(POLL_MS * 5);
    expect(api.getCase).toHaveBeenCalledTimes(2);
  });

  it("stops when the page is left", async () => {
    const view = await openCase("QUEUED");
    view.unmount();
    await wait(POLL_MS * 5);
    expect(api.getCase).toHaveBeenCalledTimes(1);
  });

  it("drops an answer that arrives after the page was left", async () => {
    const view = await openCase("QUEUED");
    let release: (d: CaseDetail) => void = () => {};
    api.getCase.mockReturnValue(new Promise<CaseDetail>((resolve) => (release = resolve)));
    await wait(POLL_MS); // the refresh is in flight
    view.unmount();
    release(detail("RUNNING"));
    await wait(POLL_MS * 3);
    expect(api.getCase).toHaveBeenCalledTimes(2);
  });

  it.each<CaseStatus>(["AWAITING_APPROVAL", "DRAFT", "UPLOADED", "NEEDS_DOCS", "INTERRUPTED", "APPROVED"])(
    "never refreshes a case that is %s",
    async (status) => {
      await openCase(status);
      await wait(POLL_MS * 5);
      expect(api.getCase).toHaveBeenCalledTimes(1);
      expect(screen.queryByText(/updates itself/)).toBeNull();
    },
  );

  it("never refreshes while a decision is possible, so typed text stays", async () => {
    await openCase("AWAITING_APPROVAL");
    const reason = screen.getByLabelText(/^Your reason/) as HTMLTextAreaElement;
    act(() => {
      reason.focus();
    });
    await act(async () => {
      const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!;
      set.call(reason, "Typed by the officer, not sent yet.");
      reason.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await wait(POLL_MS * 5);
    expect(api.getCase).toHaveBeenCalledTimes(1);
    expect((screen.getByLabelText(/^Your reason/) as HTMLTextAreaElement).value).toBe("Typed by the officer, not sent yet.");
  });
});
