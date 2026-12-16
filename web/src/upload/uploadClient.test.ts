// T-UI-48..51: the upload steps, the STUB client and the API client's upload calls (W3-RS-03). The STUB answers with
// the codes of Hansika's upload service (ingestion.md section 9, D6/D7); the service's own rules are tested in
// tests/ingestion/upload and tests/api. Passwords in these tests are generated at run time, never written down.
import { describe, expect, it, vi } from "vitest";

import { ApiClient } from "../api/client";
import { ApiError } from "../errors";
import { MAX_PASSWORD_ATTEMPTS, StubUploadClient, runUpload, sha256Hex } from "./uploadClient";

const encoder = new TextEncoder();

function pdf(body = "", pages = 1): Blob {
  const pageObjects = Array.from({ length: pages }, (_, i) => `${i + 1} 0 obj << /Type /Page >> endobj\n`).join("");
  return new Blob([encoder.encode(`%PDF-1.4\n${pageObjects}${body}\n%%EOF\n`)], { type: "application/pdf" });
}

async function codeOf(promise: Promise<unknown>): Promise<string> {
  const error = await promise.then(
    () => null,
    (e: unknown) => e,
  );
  return error instanceof ApiError ? error.code : `not an ApiError: ${String(error)}`;
}

describe("runUpload with the STUB client", () => {
  it("T-UI-48: sends every chunk with its own SHA-256, in order, reports progress, then finalises", async () => {
    const file = pdf("x".repeat(250), 3);
    const stub = new StubUploadClient({ chunkSizeBytes: 64 });
    const put = vi.spyOn(stub, "putChunk");
    const progress: string[] = [];

    const outcome = await runUpload(stub, { caseId: "CASE-A001", slot: "BANK_STATEMENT", file }, (p) =>
      progress.push(`${p.sent}/${p.total}`),
    );

    const bytes = await file.arrayBuffer();
    const total = Math.ceil(bytes.byteLength / 64);
    expect(put).toHaveBeenCalledTimes(total);
    for (let i = 0; i < total; i += 1) {
      const [, index, chunk, hash] = put.mock.calls[i] as [string, number, ArrayBuffer, string];
      expect(index).toBe(i);
      expect(hash).toBe(await sha256Hex(bytes.slice(i * 64, Math.min((i + 1) * 64, bytes.byteLength))));
      expect(chunk.byteLength).toBe(Math.min(64, bytes.byteLength - i * 64));
    }
    expect(progress[0]).toBe(`0/${total}`);
    expect(progress.at(-1)).toBe(`${total}/${total}`);
    expect(outcome.kind).toBe("done");
    if (outcome.kind !== "done") return;
    expect(outcome.view.document.sha256).toBe(await sha256Hex(bytes));
    expect(outcome.view.document.page_count).toBe(3);
    expect(outcome.view.document.doc_type).toBe("BANK_STATEMENT");
    expect(outcome.view.duplicate).toBe(false);
  });

  it("T-UI-48: the same file again in the same case is a duplicate; the first document is kept", async () => {
    const stub = new StubUploadClient();
    const first = await runUpload(stub, { caseId: "CASE-A001", slot: "UDYAM", file: pdf() });
    const second = await runUpload(stub, { caseId: "CASE-A001", slot: "UDYAM", file: pdf() });
    expect(first.kind === "done" && second.kind === "done").toBe(true);
    if (first.kind !== "done" || second.kind !== "done") return;
    expect(second.view.duplicate).toBe(true);
    expect(second.view.document).toEqual(first.view.document);
  });

  it("T-UI-49: an empty file is refused before anything is sent", async () => {
    const stub = new StubUploadClient();
    const create = vi.spyOn(stub, "createUpload");
    expect(await codeOf(runUpload(stub, { caseId: "C-1", slot: "KYC", file: new Blob([]) }))).toBe("E-UPL-007");
    expect(create).not.toHaveBeenCalled();
  });

  it("T-UI-49: a file that is not a PDF, a file too large and an unknown session are refused with the service's codes", async () => {
    const stub = new StubUploadClient({ maxFileBytes: 100 });
    const notPdf = new Blob([encoder.encode("hello, not a pdf")]);
    expect(await codeOf(runUpload(stub, { caseId: "C-1", slot: "KYC", file: notPdf }))).toBe("E-UPL-002");
    expect(await codeOf(runUpload(stub, { caseId: "C-1", slot: "KYC", file: pdf("y".repeat(200)) }))).toBe("E-UPL-005");
    expect(await codeOf(stub.finaliseUpload("STUB-UPL-999"))).toBe("E-UPL-001");
  });

  it("T-UI-49: a chunk whose hash does not match, or a chunk re-sent with other bytes, is refused; the same bytes again are accepted", async () => {
    const stub = new StubUploadClient({ chunkSizeBytes: 8 });
    const bytes = await pdf().arrayBuffer();
    const session = await stub.createUpload("C-1", "ITR", bytes.byteLength, await sha256Hex(bytes));
    const chunk = bytes.slice(0, 8);
    const other = encoder.encode("ZZZZZZZZ").buffer;

    expect(await codeOf(stub.putChunk(session.session_id, 0, chunk, await sha256Hex(other)))).toBe("E-UPL-006");
    await stub.putChunk(session.session_id, 0, chunk, await sha256Hex(chunk));
    const again = await stub.putChunk(session.session_id, 0, chunk, await sha256Hex(chunk));
    expect(again.accepted).toBe(true);
    expect(await codeOf(stub.putChunk(session.session_id, 0, other, await sha256Hex(other)))).toBe("E-UPL-008");
    expect(await codeOf(stub.finaliseUpload(session.session_id))).toBe("E-UPL-004"); // not every chunk arrived
  });

  it("T-UI-49: a refused chunk acknowledgement stops the upload with its code", async () => {
    const stub = new StubUploadClient();
    vi.spyOn(stub, "putChunk").mockResolvedValue({
      schema_version: "0.1.0",
      session_id: "STUB-UPL-1",
      index: 0,
      chunk_sha256: "0".repeat(64),
      accepted: false,
      error_code: "E-UPL-008",
    });
    expect(await codeOf(runUpload(stub, { caseId: "C-1", slot: "KYC", file: pdf() }))).toBe("E-UPL-008");
  });
});

describe("password-protected files on the STUB client", () => {
  const encrypted = () => pdf("trailer << /Encrypt 5 0 R >>");

  it("T-UI-50: finalise ends in a password request; the document is not shown before a password is accepted", async () => {
    const stub = new StubUploadClient();
    const outcome = await runUpload(stub, { caseId: "C-1", slot: "BANK_STATEMENT", file: encrypted() });
    expect(outcome.kind).toBe("needs_password");
    if (outcome.kind !== "needs_password") return;
    expect(await codeOf(stub.finaliseUpload(outcome.sessionId))).toBe("E-UPL-003");
  });

  it("T-UI-50: two wrong passwords are E-UPL-003, the third is E-UPL-009, and after that even the right one is refused without a check", async () => {
    const right = crypto.randomUUID();
    const checkPassword = vi.fn((candidate: string) => candidate === right);
    const stub = new StubUploadClient({ checkPassword });
    const outcome = await runUpload(stub, { caseId: "C-1", slot: "BANK_STATEMENT", file: encrypted() });
    if (outcome.kind !== "needs_password") throw new Error("expected a password request");

    expect(await codeOf(stub.submitPassword(outcome.sessionId, ""))).toBe("E-UPL-003"); // not an attempt
    for (let attempt = 1; attempt < MAX_PASSWORD_ATTEMPTS; attempt += 1) {
      expect(await codeOf(stub.submitPassword(outcome.sessionId, crypto.randomUUID()))).toBe("E-UPL-003");
    }
    expect(await codeOf(stub.submitPassword(outcome.sessionId, crypto.randomUUID()))).toBe("E-UPL-009");
    const checks = checkPassword.mock.calls.length;
    expect(await codeOf(stub.submitPassword(outcome.sessionId, right))).toBe("E-UPL-009");
    expect(checkPassword.mock.calls.length).toBe(checks);
  });

  it("T-UI-50: an accepted password opens the document", async () => {
    const right = crypto.randomUUID();
    const stub = new StubUploadClient({ checkPassword: (candidate) => candidate === right });
    const outcome = await runUpload(stub, { caseId: "C-1", slot: "BANK_STATEMENT", file: encrypted() });
    if (outcome.kind !== "needs_password") throw new Error("expected a password request");
    expect(await codeOf(stub.submitPassword(outcome.sessionId, crypto.randomUUID()))).toBe("E-UPL-003");
    const view = await stub.submitPassword(outcome.sessionId, right);
    expect(view.document.doc_type).toBe("BANK_STATEMENT");
    expect(view.duplicate).toBe(false);
  });

  it("T-UI-50: by default the STUB opens nothing: every password is wrong", async () => {
    const stub = new StubUploadClient();
    const outcome = await runUpload(stub, { caseId: "C-1", slot: "BANK_STATEMENT", file: encrypted() });
    if (outcome.kind !== "needs_password") throw new Error("expected a password request");
    expect(await codeOf(stub.submitPassword(outcome.sessionId, crypto.randomUUID()))).toBe("E-UPL-003");
  });
});

describe("ApiClient upload calls", () => {
  // Generated at run time: no token is written down in this file.
  const bearer = crypto.randomUUID();

  function make() {
    const fetchImpl = vi.fn(async () => new Response(JSON.stringify({}), { status: 200 }));
    const client = new ApiClient({
      getToken: () => bearer,
      onUnauthorized: () => {},
      fetchImpl: fetchImpl as unknown as typeof fetch,
      newRequestId: () => "req-0001",
    });
    return { client, calls: () => fetchImpl.mock.calls as unknown as [string, RequestInit][] };
  }

  it("T-UI-51: a session is created with a JSON body; a chunk is raw bytes with its hash in X-Chunk-SHA256", async () => {
    const { client, calls } = make();
    const hash = "a".repeat(64);
    await client.createUpload("CASE-A001", "KYC", 10, hash);
    const bytes = encoder.encode("0123456789").buffer;
    await client.putChunk("STUB-UPL-1", 0, bytes, hash);

    const [createUrl, createInit] = calls()[0]!;
    expect(createUrl).toBe("/api/v1/uploads");
    expect(createInit.method).toBe("POST");
    expect(JSON.parse(String(createInit.body))).toEqual({
      case_id: "CASE-A001",
      slot: "KYC",
      expected_size_bytes: 10,
      expected_sha256: hash,
    });
    const [chunkUrl, chunkInit] = calls()[1]!;
    const headers = chunkInit.headers as Record<string, string>;
    expect(chunkUrl).toBe("/api/v1/uploads/STUB-UPL-1/chunks/0");
    expect(chunkInit.method).toBe("PUT");
    expect(chunkInit.body).toBe(bytes);
    expect(headers["X-Chunk-SHA256"]).toBe(hash);
    expect(headers["Content-Type"]).toBe("application/octet-stream");
    expect(headers.Authorization).toBe(`Bearer ${bearer}`);
  });

  it("T-UI-51: the password travels only in the JSON body, never in the URL or a header", async () => {
    const { client, calls } = make();
    const sessionId = "STUB-UPL-1";
    const typed = crypto.randomUUID(); // generated at run time, never written down
    await client.finaliseUpload(sessionId);
    await client.submitPassword(sessionId, typed);
    const [finaliseUrl] = calls()[0]!;
    expect(finaliseUrl).toBe(`/api/v1/uploads/${sessionId}/finalise`);
    const [url, init] = calls()[1]!;
    expect(url).toBe(`/api/v1/uploads/${sessionId}/password`);
    expect(url).not.toContain(typed);
    expect(JSON.stringify(init.headers)).not.toContain(typed);
    expect(JSON.parse(String(init.body))).toEqual({ password: typed });
  });
});
