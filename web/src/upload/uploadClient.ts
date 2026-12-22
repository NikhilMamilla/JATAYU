// The upload screen's client (W3-RS-03) and the steps of one upload.
//
// UploadClient is the part of the API the screen needs (Hansika's router, W3-HK-02). Two implementations:
// - ApiClient (web/src/api/client.ts): the real router, and what the screen uses. The API needs SAAKSHYA_DB_PATH and
//   SAAKSHYA_ORIGINALS_DIR for it; without them it answers 503 E-SYS-002 and the screen shows that.
// - StubUploadClient below: a STUB that runs in the browser, for tests and for VITE_UPLOAD_BACKEND=stub only. It checks what the real service checks first (chunk and file
//   hashes, size, "%PDF-" magic, a password-protected file, at most 3 wrong passwords) and answers with the same codes,
//   but it stores nothing, sends nothing to the server and cannot open an encrypted file. The screen says so.
//
// Nothing here logs, stores or shows a password, file bytes or a file name.
import type { DocType, DocumentView, FinalisedView, UploadChunkAck, UploadSession } from "../api/types";
import { ApiError } from "../errors";
import type { BankSlot } from "./bankSlot";

export interface UploadClient {
  /** `bankSlot` is for a bank statement only: whose account, its type, its holder and bank IFSC. */
  createUpload(
    caseId: string,
    slot: DocType,
    expectedSizeBytes: number,
    expectedSha256: string,
    bankSlot?: BankSlot,
  ): Promise<UploadSession>;
  putChunk(sessionId: string, index: number, bytes: ArrayBuffer, chunkSha256: string): Promise<UploadChunkAck>;
  finaliseUpload(sessionId: string): Promise<FinalisedView>;
  submitPassword(sessionId: string, password: string): Promise<FinalisedView>;
}

/** The API unless the build asks for the stub by name, so a wrong setting can never turn uploads into a stand-in. */
export function uploadBackend(value: string | undefined): "stub" | "api" {
  return value === "stub" ? "stub" : "api";
}
export const UPLOAD_BACKEND = uploadBackend(import.meta.env.VITE_UPLOAD_BACKEND as string | undefined);

/** The most wrong passwords the service accepts for one upload (ingestion.md, D7); the 3rd is E-UPL-009. */
export const MAX_PASSWORD_ATTEMPTS = 3;

export async function sha256Hex(bytes: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export type UploadOutcome =
  | { kind: "done"; view: FinalisedView }
  | { kind: "needs_password"; sessionId: string };

export interface UploadProgress {
  sent: number;
  total: number;
}

/** One whole upload: hash the file, open a session, send every chunk the session has not received, finalise. A
 * password-protected file ends as `needs_password` (E-UPL-003 from finalise); any other refusal is thrown as an
 * ApiError. Nothing is retried automatically: the officer starts again. */
export async function runUpload(
  client: UploadClient,
  request: { caseId: string; slot: DocType; file: Blob; bankSlot?: BankSlot },
  onProgress: (progress: UploadProgress) => void = () => {},
): Promise<UploadOutcome> {
  if (request.file.size === 0) throw new ApiError("E-UPL-007", 422, false, null);
  const bytes = await request.file.arrayBuffer();
  const hash = await sha256Hex(bytes);
  const session =
    request.bankSlot === undefined
      ? await client.createUpload(request.caseId, request.slot, bytes.byteLength, hash)
      : await client.createUpload(request.caseId, request.slot, bytes.byteLength, hash, request.bankSlot);
  const received = new Set(session.chunks_received ?? []);
  onProgress({ sent: received.size, total: session.chunk_count });
  for (let index = 0; index < session.chunk_count; index += 1) {
    if (received.has(index)) continue;
    const start = index * session.chunk_size_bytes;
    const chunk = bytes.slice(start, Math.min(start + session.chunk_size_bytes, bytes.byteLength));
    const ack = await client.putChunk(session.session_id, index, chunk, await sha256Hex(chunk));
    if (!ack.accepted) throw new ApiError(ack.error_code ?? "E-UPL-006", 409, false, null);
    received.add(index);
    onProgress({ sent: received.size, total: session.chunk_count });
  }
  try {
    return { kind: "done", view: await client.finaliseUpload(session.session_id) };
  } catch (error) {
    if (error instanceof ApiError && error.code === "E-UPL-003") {
      return { kind: "needs_password", sessionId: session.session_id };
    }
    throw error;
  }
}

// ---------------------------------------------------------------------------------------------------------------
// STUB (tests and VITE_UPLOAD_BACKEND=stub only): in-browser, nothing stored or sent.

const STATUS: Readonly<Record<string, number>> = {
  "E-UPL-001": 404,
  "E-UPL-002": 415,
  "E-UPL-003": 422,
  "E-UPL-004": 422,
  "E-UPL-005": 413,
  "E-UPL-006": 409,
  "E-UPL-007": 422,
  "E-UPL-008": 409,
  "E-UPL-009": 429,
};

function refuse(code: string): ApiError {
  return new ApiError(code, STATUS[code] ?? 422, false, null);
}

interface StubEntry {
  session: UploadSession;
  chunks: Map<number, string>; // index -> chunk hash (the bytes are not kept beyond assembly)
  parts: Map<number, Uint8Array>;
  /** A password-protected file's document, kept until a password is accepted (never shown before that). */
  waiting: DocumentView | null;
  wrongPasswords: number;
  document: DocumentView | null;
}

export interface StubOptions {
  chunkSizeBytes?: number;
  maxFileBytes?: number;
  /** The stub cannot decrypt anything. By default every password is wrong; tests pass their own check. */
  checkPassword?: (password: string) => boolean;
  now?: () => Date;
}

const PDF_MAGIC = "%PDF-";

function asText(bytes: Uint8Array): string {
  let text = "";
  for (const byte of bytes) text += String.fromCharCode(byte);
  return text;
}

export class StubUploadClient implements UploadClient {
  readonly isStub = true;
  private readonly entries = new Map<string, StubEntry>();
  private readonly byHash = new Map<string, DocumentView>(); // `${case_id}:${sha256}` -> document
  private nextId = 1;
  private readonly chunkSizeBytes: number;
  private readonly maxFileBytes: number;
  private readonly checkPassword: (password: string) => boolean;
  private readonly now: () => Date;

  constructor(options: StubOptions = {}) {
    this.chunkSizeBytes = options.chunkSizeBytes ?? 1_048_576;
    this.maxFileBytes = options.maxFileBytes ?? 26_214_400;
    this.checkPassword = options.checkPassword ?? (() => false);
    this.now = options.now ?? (() => new Date());
  }

  async createUpload(caseId: string, slot: DocType, expectedSizeBytes: number, expectedSha256: string) {
    if (expectedSizeBytes < 1) throw refuse("E-UPL-007");
    if (expectedSizeBytes > this.maxFileBytes) throw refuse("E-UPL-005");
    const created = this.now();
    const session: UploadSession = {
      schema_version: "0.1.0",
      session_id: `STUB-UPL-${this.nextId++}`,
      case_id: caseId,
      slot,
      expected_size_bytes: expectedSizeBytes,
      chunk_size_bytes: this.chunkSizeBytes,
      chunk_count: Math.ceil(expectedSizeBytes / this.chunkSizeBytes),
      chunks_received: [],
      expected_sha256: expectedSha256,
      created_at: created.toISOString(),
      expires_at: new Date(created.getTime() + 24 * 3600 * 1000).toISOString(),
      state: "OPEN",
    };
    this.entries.set(session.session_id, {
      session,
      chunks: new Map(),
      parts: new Map(),
      waiting: null,
      wrongPasswords: 0,
      document: null,
    });
    return session;
  }

  async putChunk(sessionId: string, index: number, bytes: ArrayBuffer, chunkSha256: string): Promise<UploadChunkAck> {
    const entry = this.entry(sessionId);
    if (index < 0 || index >= entry.session.chunk_count) throw refuse("E-UPL-004");
    if (bytes.byteLength > entry.session.chunk_size_bytes) throw refuse("E-UPL-005");
    if ((await sha256Hex(bytes)) !== chunkSha256) throw refuse("E-UPL-006");
    const earlier = entry.chunks.get(index);
    if (earlier !== undefined && earlier !== chunkSha256) throw refuse("E-UPL-008"); // the first one is kept
    entry.chunks.set(index, chunkSha256);
    entry.parts.set(index, new Uint8Array(bytes));
    const received = [...entry.chunks.keys()].sort((a, b) => a - b);
    entry.session = { ...entry.session, chunks_received: received };
    return { schema_version: "0.1.0", session_id: sessionId, index, chunk_sha256: chunkSha256, accepted: true, error_code: null };
  }

  async finaliseUpload(sessionId: string): Promise<FinalisedView> {
    const entry = this.entry(sessionId);
    if (entry.document) return this.view(entry, false);
    if (entry.waiting) throw refuse("E-UPL-003");
    if (entry.chunks.size !== entry.session.chunk_count) throw refuse("E-UPL-004");
    const file = new Uint8Array(entry.session.expected_size_bytes);
    let offset = 0;
    for (let index = 0; index < entry.session.chunk_count; index += 1) {
      const part = entry.parts.get(index) ?? new Uint8Array();
      file.set(part.subarray(0, Math.max(0, file.length - offset)), offset);
      offset += part.length;
    }
    entry.parts.clear(); // nothing is kept after assembly
    if (offset !== entry.session.expected_size_bytes) throw refuse("E-UPL-004");
    if ((await sha256Hex(file.buffer)) !== entry.session.expected_sha256) throw refuse("E-UPL-006");
    const text = asText(file);
    if (!text.startsWith(PDF_MAGIC)) throw refuse("E-UPL-002");
    const pageCount = Math.max(1, (text.match(/\/Type\s*\/Page(?![A-Za-z])/g) ?? []).length);
    entry.session = { ...entry.session, state: "VERIFIED" };
    const existing = this.byHash.get(`${entry.session.case_id}:${entry.session.expected_sha256}`);
    if (existing) {
      entry.document = existing;
      return this.view(entry, true);
    }
    const document: DocumentView = {
      schema_version: "0.1.0",
      doc_id: `STUB-DOC-${entry.session.expected_sha256.slice(0, 12)}`,
      case_id: entry.session.case_id,
      sha256: entry.session.expected_sha256,
      doc_type: entry.session.slot,
      page_count: pageCount,
      size_bytes: entry.session.expected_size_bytes,
      original_name_hash_only: null,
    };
    if (/\/Encrypt\b/.test(text)) {
      entry.waiting = document; // stored as uploaded, waiting for its password (ingestion.md D6)
      throw refuse("E-UPL-003");
    }
    return this.accept(entry, document);
  }

  async submitPassword(sessionId: string, password: string): Promise<FinalisedView> {
    const entry = this.entry(sessionId);
    if (entry.document) return this.view(entry, false);
    if (entry.wrongPasswords >= MAX_PASSWORD_ATTEMPTS) throw refuse("E-UPL-009"); // refused without a check
    if (!entry.waiting) throw refuse("E-UPL-004");
    if (password === "") throw refuse("E-UPL-003"); // nothing to try: not an attempt
    if (this.checkPassword(password)) {
      const document = entry.waiting;
      entry.waiting = null;
      return this.accept(entry, document);
    }
    entry.wrongPasswords += 1;
    throw refuse(entry.wrongPasswords >= MAX_PASSWORD_ATTEMPTS ? "E-UPL-009" : "E-UPL-003");
  }

  private accept(entry: StubEntry, document: DocumentView): FinalisedView {
    entry.document = document;
    this.byHash.set(`${document.case_id}:${document.sha256}`, document);
    return this.view(entry, false);
  }

  private entry(sessionId: string): StubEntry {
    const entry = this.entries.get(sessionId);
    if (!entry) throw refuse("E-UPL-001");
    return entry;
  }

  private view(entry: StubEntry, duplicate: boolean): FinalisedView {
    if (!entry.document) throw refuse("E-UPL-004");
    return { document: entry.document, duplicate, session: entry.session };
  }
}
