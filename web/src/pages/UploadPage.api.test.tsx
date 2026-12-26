// T-UI-60..63: the upload screen on the real API client (W3-RS-03). The page gets the ApiClient of the session, as in the
// app; only `fetch` is replaced, by a small in-memory server that answers like the upload router. The session token and
// the passwords are generated at run time.
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiClient, DEFAULT_TIMEOUT_MS, FILE_CHECK_TIMEOUT_MS } from "../api/client";
import { SEEDED_DOCUMENTS_NOTE } from "../components/common";
import { ApiError } from "../errors";
import { sha256Hex, uploadBackend } from "../upload/uploadClient";
import { API_NOTE, STUB_NOTE, UploadPage } from "./UploadPage";

const auth = vi.hoisted(() => ({ bearer: crypto.randomUUID(), client: null as unknown }));
vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ client: auth.client, session: { token: auth.bearer, user: { username: "u1", role: "officer" } } }),
}));

const encoder = new TextEncoder();
const CONTENT = "%PDF-1.4 synthetic";
const CHUNK = 7;

interface Call {
  method: string;
  url: string;
  init: RequestInit;
}
type Answer = [number, unknown];
const refusal = (status: number, code: string): Answer => [
  status,
  { error: { code, retryable: false, request_id: "req-srv-1", details: {} } },
];

/** Answers like `api/routers/uploads.py`. `override` answers one call instead. */
function server(calls: Call[], override: (call: Call) => Answer | undefined = () => undefined) {
  const session = {
    schema_version: "1.4.0",
    session_id: "UPL-0001",
    case_id: "CASE-A001",
    slot: "UDYAM",
    expected_size_bytes: CONTENT.length,
    chunk_size_bytes: CHUNK,
    chunk_count: Math.ceil(CONTENT.length / CHUNK),
    chunks_received: [],
    state: "OPEN",
  };
  const done = {
    document: { doc_id: "DOC-SRV-1", case_id: "CASE-A001", doc_type: "UDYAM", page_count: 2 },
    duplicate: false,
    session: { ...session, state: "VERIFIED" },
  };
  return async (url: string, init: RequestInit) => {
    const call = { method: String(init.method), url, init };
    if (url.startsWith("/api/v1/cases/") && call.method === "GET") return new Response(JSON.stringify({ status: "DRAFT" }), { status: 200 }); // what the case has
    calls.push(call);
    const [status, body] = override(call) ??
      (url === "/api/v1/uploads"
        ? [201, session]
        : url.includes("/chunks/")
          ? [200, { session_id: "UPL-0001", index: Number(url.split("/").pop()), accepted: true, error_code: null }]
          : [200, done]);
    return new Response(JSON.stringify(body), { status });
  };
}

function useServer(override?: (call: Call) => Answer | undefined): Call[] {
  const calls: Call[] = [];
  auth.client = new ApiClient({
    getToken: () => auth.bearer,
    onUnauthorized: () => {},
    fetchImpl: server(calls, override) as unknown as typeof fetch,
  });
  return calls;
}

async function open() {
  const view = render(
    <MemoryRouter initialEntries={["/cases/CASE-A001/upload"]}>
      <Routes>
        <Route path="/cases/:caseId/upload" element={<UploadPage />} />
      </Routes>
    </MemoryRouter>,
  );
  // The form comes once the screen knows what the case already has.
  await waitFor(() => expect(document.querySelector(".loader")).toBeNull());
  return view;
}

const pick = (type: string) => userEvent.click(document.getElementById(`slot-${type}`) as HTMLElement); // the list on the left

async function upload() {
  await pick("UDYAM");
  await userEvent.upload(
    screen.getByLabelText("PDF file"),
    new File([encoder.encode(CONTENT)], "borrower-name.pdf", { type: "application/pdf" }),
  );
  await userEvent.click(screen.getByRole("button", { name: "Upload" }));
}

beforeEach(() => {
  auth.client = null;
});
afterEach(() => {
  vi.useRealTimers();
});

describe("T-UI-60: which client the screen uses", () => {
  it("is the API unless the build asks for the stub by name", () => {
    for (const value of [undefined, "", "api", "STUB", "anything"]) expect(uploadBackend(value)).toBe("api");
    expect(uploadBackend("stub")).toBe("stub");
  });

  it("the page says what works and what does not, and no longer says STUB", async () => {
    useServer();
    await open();
    expect(screen.getByRole("note").textContent).toBe(API_NOTE);
    expect(screen.queryByText(STUB_NOTE)).toBeNull();
    expect(API_NOTE).toMatch(/stored/);
    expect(API_NOTE).toMatch(/Income tax returns and GSTR-1 are stored but not read/);
  });

  it("the note says that the businesses are made up and that every case comes from files", () => {
    expect(SEEDED_DOCUMENTS_NOTE).toBe(
      "The demo businesses and their documents are made up by us. Every case is read from its PDF files, and a person makes every decision.",
    );
  });
});

describe("T-UI-61: one upload through the API", () => {
  it("opens a session, sends every part with its hash, finalises, and shows the server's document", async () => {
    const calls = useServer();
    await open();
    await upload();
    const done = await screen.findByRole("status");
    expect(done.textContent).toContain("Uploaded: Udyam certificate, 2 pages. DOC-SRV-1");
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      "POST /api/v1/uploads",
      "PUT /api/v1/uploads/UPL-0001/chunks/0",
      "PUT /api/v1/uploads/UPL-0001/chunks/1",
      "PUT /api/v1/uploads/UPL-0001/chunks/2",
      "POST /api/v1/uploads/UPL-0001/finalise",
    ]);
    const bytes = encoder.encode(CONTENT);
    expect(JSON.parse(String(calls[0]!.init.body))).toEqual({
      case_id: "CASE-A001",
      slot: "UDYAM",
      expected_size_bytes: bytes.length,
      expected_sha256: await sha256Hex(bytes.buffer),
    });
    for (const [index, call] of calls.slice(1, 4).entries()) {
      const part = bytes.slice(index * CHUNK, (index + 1) * CHUNK);
      expect((call.init.body as ArrayBuffer).byteLength).toBe(part.length);
      expect((call.init.headers as Record<string, string>)["X-Chunk-SHA256"]).toBe(await sha256Hex(part.buffer));
    }
    expect(JSON.stringify(calls)).not.toContain("borrower-name"); // the file name never leaves the browser
    expect(document.body.textContent).not.toContain("borrower-name");
  });

  it("a server without an upload service is an error on screen, never a silent stub upload", async () => {
    const calls = useServer(() => refusal(503, "E-SYS-002"));
    await open();
    await upload();
    expect((await screen.findByRole("alert")).textContent).toContain("Code E-SYS-002");
    expect(screen.queryByRole("status")).toBeNull();
    expect(calls).toHaveLength(1);
  });

  it("a part the server refuses stops the upload: nothing after it is sent", async () => {
    const calls = useServer((call) => (call.url.endsWith("/chunks/1") ? refusal(409, "E-UPL-006") : undefined));
    await open();
    await upload();
    expect((await screen.findByRole("alert")).textContent).toContain("Code E-UPL-006");
    expect(calls.at(-1)!.url).toBe("/api/v1/uploads/UPL-0001/chunks/1");
  });
});

describe("T-UI-62: a password-protected file through the API", () => {
  it("asks for the password, sends it once in the body only, and shows the document when it is accepted", async () => {
    const right = crypto.randomUUID();
    const calls = useServer((call) => {
      if (call.url.endsWith("/finalise")) return refusal(422, "E-UPL-003");
      if (call.url.endsWith("/password") && JSON.parse(String(call.init.body)).password !== right)
        return refusal(422, "E-UPL-003");
      return undefined;
    });
    await open();
    await upload();
    await userEvent.type(await screen.findByLabelText("Password"), crypto.randomUUID());
    await userEvent.click(screen.getByRole("button", { name: "Open the file" }));
    expect(await screen.findByText(/did not open the file/)).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Password"), right);
    await userEvent.click(screen.getByRole("button", { name: "Open the file" }));
    expect((await screen.findByRole("status")).textContent).toContain("DOC-SRV-1");
    const sent = calls.filter((c) => c.url === "/api/v1/uploads/UPL-0001/password");
    expect(sent).toHaveLength(2);
    expect(calls.map((c) => c.url + JSON.stringify(c.init.headers)).join()).not.toContain(right);
    expect(document.body.textContent).not.toContain(right);
  });
});

describe("T-UI-63: time limits", () => {
  it("finalise and password wait longer than the server's own 120 s file check; every other call keeps 30 s", async () => {
    expect(DEFAULT_TIMEOUT_MS).toBe(30_000);
    expect(FILE_CHECK_TIMEOUT_MS).toBeGreaterThan(120_000);
    vi.useFakeTimers();
    const client = new ApiClient({
      getToken: () => null,
      onUnauthorized: () => {},
      fetchImpl: ((_: string, init: RequestInit) =>
        new Promise((_resolve, reject) =>
          init.signal!.addEventListener("abort", () => reject(new Error("aborted"))),
        )) as unknown as typeof fetch,
    });
    const ended: string[] = [];
    const watch = (name: string, call: Promise<unknown>) =>
      void call.catch((error: unknown) => ended.push(`${name} ${(error as ApiError).code}`));
    watch("create", client.createUpload("CASE-A001", "KYC", 1, "a".repeat(64)));
    watch("finalise", client.finaliseUpload("UPL-0001"));
    watch("password", client.submitPassword("UPL-0001", crypto.randomUUID()));
    await vi.advanceTimersByTimeAsync(DEFAULT_TIMEOUT_MS);
    expect(ended).toEqual(["create E-NET-003"]);
    await vi.advanceTimersByTimeAsync(FILE_CHECK_TIMEOUT_MS - DEFAULT_TIMEOUT_MS);
    expect(ended).toEqual(["create E-NET-003", "finalise E-NET-003", "password E-NET-003"]);
  });
});
