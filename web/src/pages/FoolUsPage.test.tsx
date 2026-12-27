import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ReviewPacket } from "../api/types";
import { type FoolClient, FoolUs, judge } from "./FoolUsPage";

afterEach(cleanup);
const packet = (findings: { code: string; agent?: string; severity?: string; text?: string }[]) =>
  ({ findings: findings.map((f) => ({ agent: "fraud", severity: "CRITICAL", text: f.code, ...f })), objections: [] }) as unknown as ReviewPacket;

describe("judging a trick", () => {
  it("counts only the finding the trick should raise", () => {
    expect(judge("circle", ["CIRCULAR_TRADING"], packet([{ code: "CIRCULAR_TRADING" }])).verdict).toBe("caught");
    expect(judge("circle", ["CIRCULAR_TRADING"], packet([{ code: "GST_BANK_MISMATCH" }])).verdict).toBe("missed");
    expect(judge("circle", ["CIRCULAR_TRADING"], null).verdict).toBe("missed");
  });
  it("calls a serious fraud flag on an honest business a false alarm", () => {
    expect(judge("none", [], packet([])).verdict).toBe("left alone");
    expect(judge("none", [], packet([{ code: "MISSING_FILING", severity: "LOW" }])).verdict).toBe("left alone");
    expect(judge("none", [], packet([{ code: "ROUND_TRIPPING", severity: "HIGH" }])).verdict).toBe("false alarm");
  });
});

it("sends the files through the ordinary upload, starts the agents, and shows a miss as a miss", async () => {
  const client = {
    makeTrick: vi.fn(async () => ({ planted: "A circle.", caught_by: ["CIRCULAR_TRADING"], files: [{ slot: "KYC", name: "kyc.pdf", pdf_base64: btoa("%PDF-1.4"), holder: null, role: null }] })),
    identifyFile: vi.fn(async () => ({ doc_type: "KYC", sure: true, points: 85, next_points: 0, name: "SAMPURNA FOODS", warnings: [] })),
    createCase: vi.fn(async () => ({ case_id: "C9" })),
    createUpload: vi.fn(async () => ({ session_id: "S", chunk_count: 1, chunk_size_bytes: 100, chunks_received: [] })),
    putChunk: vi.fn(async () => ({ accepted: true })),
    finaliseUpload: vi.fn(async () => ({})),
    startRun: vi.fn(async () => ({})),
    getCase: vi.fn(async () => ({ status: "AWAITING_APPROVAL" })),
    getReview: vi.fn(async () => packet([])),
    getWorkflow: vi.fn(),
    submitPassword: vi.fn(),
  } as unknown as FoolClient;
  render(<MemoryRouter><FoolUs client={client} /></MemoryRouter>);
  await userEvent.click(screen.getByRole("button", { name: "Send it in" }));
  expect((await screen.findAllByText("You fooled us")).length).toBeGreaterThan(0);
  expect(client.createUpload).toHaveBeenCalledTimes(1);
  expect(client.startRun).toHaveBeenCalledTimes(1);
  expect(screen.getByText("A circle.")).toBeTruthy();
  expect(screen.getByText("0 of 1 tricks caught in this session")).toBeTruthy();
});

it("gives the server the bare file and takes the slot from its answer, never from our own list", async () => {
  const client = fake({ doc_type: "UDYAM", sure: true, points: 100, next_points: 0, warnings: ["HIDDEN_TEXT_WHITE"] });
  render(<MemoryRouter><FoolUs client={client} /></MemoryRouter>);
  await userEvent.click(screen.getByRole("button", { name: "Send it in" }));
  await screen.findAllByText("You fooled us");
  expect((client.createUpload as ReturnType<typeof vi.fn>).mock.calls[0]?.[1]).toBe("UDYAM");
  expect(screen.getByText("Udyam certificate")).toBeTruthy();
  expect(screen.getByText("Holds text people can't see")).toBeTruthy();
});

it("leaves out a file Intake can't name", async () => {
  const client = fake({ doc_type: "UNKNOWN", sure: false, points: 0, next_points: 0, warnings: [] });
  render(<MemoryRouter><FoolUs client={client} /></MemoryRouter>);
  await userEvent.click(screen.getByRole("button", { name: "Send it in" }));
  await screen.findByText("Not sure what this is");
  await screen.findAllByText("You fooled us");
  expect(client.createUpload).not.toHaveBeenCalled();
});

it("takes somebody's own files, guesses the business, and shows what was found", async () => {
  const client = fake({ doc_type: "KYC", sure: true, points: 85, next_points: 0, name: "GANGA MILLS", warnings: [] });
  const start = () => screen.getByRole<HTMLButtonElement>("button", { name: "Start the agents" });
  render(<MemoryRouter><FoolUs client={client} /></MemoryRouter>);
  await userEvent.click(screen.getByRole("button", { name: "Your own PDFs" }));
  await userEvent.upload(screen.getByLabelText(/Drop PDF files here/), new File(["%PDF-1.4"], "scan1.pdf", { type: "application/pdf" }));
  expect(await screen.findByText("KYC record")).toBeTruthy();
  expect((screen.getByLabelText("Name of the business") as HTMLInputElement).value).toBe("Ganga Mills");
  // T-UI-193: without a loan application there is no loan to work out
  expect(start().disabled).toBe(true);
  expect(screen.getByText("Upload the loan application first. Without it there is no loan to work out.")).toBeTruthy();
  (client.identifyFile as ReturnType<typeof vi.fn>).mockResolvedValue({ doc_type: "LOAN_APPLICATION", sure: true, points: 85, next_points: 0, name: "GANGA MILLS", warnings: [] });
  await userEvent.upload(screen.getByLabelText(/Drop PDF files here/), new File(["%PDF-1.4"], "scan2.pdf", { type: "application/pdf" }));
  await waitFor(() => expect(start().disabled).toBe(false));
  expect(screen.queryByText(/Upload the loan application first/)).toBeNull();
  await userEvent.click(start());
  expect(await screen.findByText("Papers are missing")).toBeTruthy();
  expect(screen.getByText("2 files were read and put into one case.")).toBeTruthy();
  expect((client.createCase as ReturnType<typeof vi.fn>).mock.calls[0]?.[0]).toBe("Ganga Mills");
});

function fake(found: object): FoolClient {
  return {
    makeTrick: vi.fn(async () => ({ planted: "A.", caught_by: ["X"], files: [{ slot: "KYC", name: "a.pdf", pdf_base64: btoa("%PDF-1.4"), holder: null, role: null }] })),
    identifyFile: vi.fn(async () => found),
    createCase: vi.fn(async () => ({ case_id: "C9" })),
    createUpload: vi.fn(async () => ({ session_id: "S", chunk_count: 1, chunk_size_bytes: 100, chunks_received: [] })),
    putChunk: vi.fn(async () => ({ accepted: true })),
    finaliseUpload: vi.fn(async () => ({})),
    startRun: vi.fn(async () => ({})),
    getCase: vi.fn(async () => ({ status: "NEEDS_DOCS" })),
    getReview: vi.fn(async () => { throw new Error("no packet"); }),
    getWorkflow: vi.fn(),
    submitPassword: vi.fn(),
  } as unknown as FoolClient;
}
