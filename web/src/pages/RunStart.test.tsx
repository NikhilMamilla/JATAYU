// T-UI-56..58: the Interrupted state on the case page. A stopped run is shown as Interrupted (not as failed), the officer
// can start the analysis again only from INTERRUPTED or AGENT_FAILED, and nothing can be approved from INTERRUPTED.
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { CaseDetail, CaseStatus, ReviewPacket } from "../api/types";
import { StatusChip } from "../components/common";
import { ApiError } from "../errors";
import styles from "../styles.css?raw";
import { CaseDetailPage } from "./CaseDetailPage";
import { RUN_AGAIN_FROM, RunGoing, canRunAgain } from "./RunStart";

const api = vi.hoisted(() => ({ getCase: vi.fn(), getReview: vi.fn(), getWorkflow: vi.fn(), startRun: vi.fn() }));
const auth = vi.hoisted(() => ({ client: {} as unknown, session: { user: { username: "u1", role: "officer" } } }));
auth.client = api;
vi.mock("../auth/AuthContext", () => ({ useAuth: () => auth }));

const ALL_STATUSES: readonly CaseStatus[] = [
  "DRAFT",
  "UPLOADED",
  "QUEUED",
  "RUNNING",
  "INTERRUPTED",
  "NEEDS_DOCS",
  "AGENT_FAILED",
  "AWAITING_APPROVAL",
  "SENT_BACK",
  "APPROVED",
  "REJECTED",
];

function detail(status: CaseStatus, version = 4): CaseDetail {
  return {
    case_id: "CASE-A001",
    applicant_label: "SYNTHETIC A",
    requested_amount_paise: 250_000_000,
    status,
    case_version: version,
    run_no: 1,
    updated_at: "2026-12-21T05:00:00Z",
    created_at: "2026-12-21T04:00:00Z",
    created_by: "u-dev-seed",
    synthetic: true,
    status_history: [{ status, at: "2026-12-21T05:00:00Z" }],
  } as unknown as CaseDetail;
}

function packet(status: CaseStatus): ReviewPacket {
  return {
    case_id: "CASE-A001",
    case_version: 4,
    run_no: 1,
    status,
    proposal_hash: "a".repeat(64),
    cam_hash: "b".repeat(64),
    proposal: { amount_paise: 100, tenure_months: 12, emi_paise: 10, risk_grade: "B" },
    blocking: { blocked: false, open_objections: 0, open_hard: 0, open_critical: 0, reasons: [] },
    cam: { sentences: [], limitations: [], deleted_count: 0 },
    objections: [],
    policy_results: [],
  } as unknown as ReviewPacket;
}

const papers = (...types: string[]) => ({ steps: [], documents: types.map((t) => ({ doc_id: t, doc_type: t, file: "UPLOADED" })) });
const noPacket = () => new ApiError("E-API-008", 409, false, "req-1", { missing: "LOAN_PROPOSAL,CAM_VERSION" });
const runButton = () => screen.getByRole<HTMLButtonElement>("button", { name: "Run the analysis again" });
const noRunButton = () => screen.queryByRole("button", { name: "Run the analysis again" }) === null;

async function openCase(status: CaseStatus, review: ReviewPacket | null = null) {
  api.getCase.mockResolvedValue(detail(status));
  if (review) api.getReview.mockResolvedValue(review);
  else api.getReview.mockRejectedValue(noPacket());
  render(
    <MemoryRouter initialEntries={["/cases/CASE-A001"]}>
      <Routes>
        <Route path="/cases/:caseId" element={<CaseDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { level: 1 });
}

beforeEach(() => {
  api.getCase.mockReset();
  api.getReview.mockReset();
  api.startRun.mockReset();
  api.getWorkflow.mockReset().mockResolvedValue(papers("KYC", "LOAN_APPLICATION"));
});

describe("Interrupted state", () => {
  it("T-UI-56: Interrupted has its own words and its own style, not the failed one", () => {
    render(
      <>
        <StatusChip status="INTERRUPTED" />
        <StatusChip status="AGENT_FAILED" />
      </>,
    );
    expect(screen.getByText("Interrupted").className).toBe("chip chip-interrupted");
    expect(screen.getByText("Analysis failed").className).toBe("chip chip-agent_failed");
    const css = styles.split("\n");
    const rule = (name: string) => css.find((line) => line.startsWith(".chip") && line.includes(name)) ?? "";
    expect(rule(".chip-interrupted")).toContain("background");
    expect(rule(".chip-interrupted")).not.toBe(rule(".chip-agent_failed"));
  });

  it("T-UI-57: a run can be started again only from INTERRUPTED and AGENT_FAILED", () => {
    expect([...RUN_AGAIN_FROM].sort()).toEqual(["AGENT_FAILED", "INTERRUPTED"]);
    expect(ALL_STATUSES.filter(canRunAgain).sort()).toEqual(["AGENT_FAILED", "INTERRUPTED"]);
  });

  // Since the banner polish (Wed 23 Dec) the button is hidden, not disabled, when the case cannot be run again.
  it.each(ALL_STATUSES)("T-UI-57: the button on a case that is %s", async (status) => {
    await openCase(status);
    if (status === "INTERRUPTED" || status === "AGENT_FAILED") expect(runButton().disabled).toBe(false);
    else expect(noRunButton()).toBe(true);
  });

  it("T-UI-57: starting sends one request for this case, then the page shows the new state", async () => {
    await openCase("INTERRUPTED");
    expect(screen.getByText(/stopped before it finished/)).toBeTruthy();
    api.startRun.mockResolvedValue({ case_id: "CASE-A001", run_no: 2, status: "QUEUED", case_version: 5 });
    api.getCase.mockResolvedValue(detail("QUEUED", 5));
    await userEvent.dblClick(runButton());
    await waitFor(() => expect(noRunButton()).toBe(true)); // queued: nothing to run again
    expect(api.startRun).toHaveBeenCalledTimes(1);
    expect(api.startRun.mock.calls[0]?.[0]).toBe("CASE-A001");
    expect(await screen.findByText("Run 2 is queued for analysis.")).toBeTruthy();
    expect(screen.getAllByText("Queued for analysis").length).toBeGreaterThan(0);
  });

  it("T-UI-57: a retry after a lost answer reuses the key; after a refusal the key is new", async () => {
    await openCase("INTERRUPTED");
    api.startRun.mockRejectedValueOnce(new ApiError("E-NET-001", 0, true, null));
    await userEvent.click(runButton());
    expect((await screen.findByRole("alert")).textContent).toContain("E-NET-001");
    api.startRun.mockRejectedValueOnce(new ApiError("E-API-008", 409, false, "req-2", { status: "QUEUED" }));
    await userEvent.click(runButton());
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("E-API-008"));
    api.startRun.mockRejectedValueOnce(new ApiError("E-API-008", 409, false, "req-3", { status: "QUEUED" }));
    await userEvent.click(runButton());
    await waitFor(() => expect(api.startRun).toHaveBeenCalledTimes(3));
    const keys = api.startRun.mock.calls.map((call) => call[1] as string);
    expect(keys[0]).toBe(keys[1]);
    expect(keys[2]).not.toBe(keys[1]);
  });

  it.each<CaseStatus>(["INTERRUPTED", "AGENT_FAILED"])("T-UI-191: %s without a loan application: the button is off and says why", async (status) => {
    api.getWorkflow.mockResolvedValue(papers("KYC", "BANK_STATEMENT"));
    await openCase(status);
    expect(runButton().disabled).toBe(true);
    expect(screen.getByText("Upload the loan application first. Without it there is no loan to work out.")).toBeTruthy();
  });

  it("T-UI-191: when the documents did not load the button is off, and the page does not claim that one is missing", async () => {
    api.getWorkflow.mockRejectedValue(new Error("x"));
    await openCase("INTERRUPTED");
    expect(runButton().disabled).toBe(true);
    expect(screen.getByText("The documents of this case did not load. Reload the page.")).toBeTruthy();
    expect(screen.queryByText(/loan application first/)).toBeNull();
  });

  it("T-UI-192: a case that is stuck without a loan application says to make a new case", async () => {
    const line = /^This case has no loan application that the agents could read, .* Make a new case with the loan application\.$/;
    api.getWorkflow.mockResolvedValue(papers("KYC", "BANK_STATEMENT"));
    await openCase("AWAITING_APPROVAL");
    expect(screen.getByText(line)).toBeTruthy();
  });

  it("T-UI-192: with a loan application the page keeps its other sentence", async () => {
    await openCase("AWAITING_APPROVAL");
    expect(screen.queryByText(/Make a new case/)).toBeNull();
    expect(screen.getByText(/could not work out a loan from these documents/)).toBeTruthy();
  });

  it("T-UI-58: nothing can be approved from INTERRUPTED, with or without a packet from the server", async () => {
    await openCase("INTERRUPTED");
    expect(screen.queryByRole("button", { name: /approve/i })).toBeNull();
  });

  it.each<CaseStatus>(["INTERRUPTED", "AWAITING_APPROVAL"])(
    "T-UI-58: an interrupted case shows no Approve button even if the packet says %s",
    async (packetStatus) => {
      await openCase("INTERRUPTED", packet(packetStatus));
      expect(screen.getByText("A decision is possible once the agents have finished.")).toBeTruthy();
      expect(screen.queryByRole("button", { name: /approve/i })).toBeNull();
    },
  );

  it("T-UI-58: the check above can fail: a case awaiting approval does show Approve", async () => {
    await openCase("AWAITING_APPROVAL", packet("AWAITING_APPROVAL"));
    expect(screen.getByRole("button", { name: /approve/i })).toBeTruthy();
  });

  it("a run that is going shows its seven parts as the server told them, and the way to watch it", () => {
    const step = (agent: string, state: string) => ({ agent, state }) as never;
    const steps = [step("intake", "DONE"), step("cash_flow", "WORKING"), step("fraud", "WAITING"), step("credit_risk", "WAITING"), step("policy", "WAITING"), step("structuring", "WAITING"), step("challenger", "DONE"), step("cam_writer", "WAITING")];
    render(<MemoryRouter><RunGoing caseId="CASE-A001" line="Run 2" steps={steps} every={3} /></MemoryRouter>);
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "1Reading the papersDone", "2Money in and outWorking", "3Looking for fraudWaiting", "4GradeWaiting", "5The rulesWaiting", "6Loan sizeWaiting", "7Objections and memoWorking",
    ]);
    expect(screen.getByRole("link", { name: "Watch the agents work" }).getAttribute("href")).toBe("/cases/CASE-A001/steps");
  });
});
