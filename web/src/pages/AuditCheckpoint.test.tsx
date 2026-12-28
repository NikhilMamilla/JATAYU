// The checkpoint button on the audit page. The client is a fake; the file itself is checked by tests/api/test_audit.py.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AuditCheckpointView } from "../api/types";
import { ApiError } from "../errors";
import { AuditCheckpoint } from "./AuditCheckpoint";
import { AuditView } from "./AuditPage";

const TAKEN: AuditCheckpointView = { format: "saakshya-audit-checkpoint-1", seq: 7, hash: "a".repeat(64), count: 7, taken_at: "2026-12-28T05:00:00Z" };
const button = () => screen.getByRole("button", { name: "Download checkpoint" });
let blobs: Blob[] = [];
let names: string[] = [];

beforeEach(() => {
  blobs = [];
  names = [];
  URL.createObjectURL = vi.fn((blob: Blob) => { blobs.push(blob); return "blob:checkpoint"; }) as typeof URL.createObjectURL;
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) { names.push(this.download); });
});

describe("audit checkpoint", () => {
  it("downloads exactly what the server sent, and says how far it reaches", async () => {
    render(<AuditCheckpoint load={vi.fn().mockResolvedValue(TAKEN)} />);
    expect(screen.getByText("Keep this file somewhere else. It lets you see later if anything was removed or changed.")).toBeTruthy();
    await userEvent.click(button());
    expect(await screen.findByText("Downloaded. It covers the diary up to line 7.")).toBeTruthy();
    expect(names).toEqual(["audit-checkpoint-line-7.json"]);
    expect(blobs).toHaveLength(1);
    const text = await new Promise((done) => {
      const reader = new FileReader();
      reader.onload = () => done(reader.result);
      reader.readAsText(blobs[0] as Blob);
    });
    expect(JSON.parse(String(text))).toEqual(TAKEN);
  });

  it("says when the diary is still empty", async () => {
    render(<AuditCheckpoint load={vi.fn().mockResolvedValue({ ...TAKEN, seq: 0, hash: "", count: 0 })} />);
    await userEvent.click(button());
    expect(await screen.findByText("Downloaded. The diary is still empty.")).toBeTruthy();
  });

  it("shows an error, downloads nothing and can be pressed again", async () => {
    render(<AuditCheckpoint load={vi.fn().mockRejectedValue(new ApiError("E-SYS-002", 503, true, null, {}))} />);
    await userEvent.click(button());
    expect((await screen.findByRole("alert")).textContent).toContain("E-SYS-002");
    expect(names).toEqual([]);
    expect((button() as HTMLButtonElement).disabled).toBe(false);
  });

  it("is on the page of the whole diary, for an officer too, and not on the page of one case", async () => {
    const client = {
      listAudit: vi.fn().mockResolvedValue({ items: [], page: 1, page_size: 50, total: 0 }),
      verifyAudit: vi.fn(),
      auditCheckpoint: vi.fn(),
    };
    const page = (caseId?: string) => <MemoryRouter><AuditView client={client} isAdmin={false} caseId={caseId} /></MemoryRouter>;
    const { unmount } = render(page());
    expect(button()).toBeTruthy();
    unmount();
    render(page("CASE-B001"));
    expect(screen.queryByRole("button", { name: "Download checkpoint" })).toBeNull();
  });
});
