// Typed fetch wrapper for the Saakshya API.
// - Only same-origin paths under /api/v1/ (the Vite proxy forwards them); never an absolute URL.
// - Attaches the bearer token in a header (never in the URL) and a fresh X-Request-ID per call.
// - Maps the error envelope to ApiError; anything else becomes E-NET-001 / E-NET-002.
// - On E-AUTH-002/E-AUTH-004 (session gone) it calls onUnauthorized so the app signs out.
// - Never retries anything automatically: a write is only repeated by the user, with the same idempotency key.
import { ApiError } from "../errors";
import type { BankSlot } from "../upload/bankSlot";
import type {
  AuditListResponse,
  AuditVerifyResponse,
  CaseDetail,
  CaseListResponse,
  CaseStatus,
  DecisionRequestBody,
  DecisionView,
  DocType,
  EvidenceView,
  FinalisedView,
  HealthResponse,
  ObjectionView,
  ReviewPacket,
  RunStarted,
  TokenResponse,
  UploadChunkAck,
  UploadSession,
  UserView,
  EngineView,
  WorkflowView,
} from "./types";

export interface ClientOptions {
  getToken: () => string | null;
  onUnauthorized: () => void;
  fetchImpl?: typeof fetch;
  newRequestId?: () => string;
  /** No screen may wait forever: a call that has not answered by then fails with E-NET-003 (retryable). */
  timeoutMs?: number;
}

export const DEFAULT_TIMEOUT_MS = 30_000;
/** Finalise and password: the server checks the file in a child process that may take up to 120 s
 * (`IngestLimits.parse_timeout_s`), so the screen waits a little longer than that. */
export const FILE_CHECK_TIMEOUT_MS = 130_000;

interface RequestOptions {
  body?: unknown;
  /** Raw bytes sent as they are (an upload chunk), instead of a JSON body. */
  rawBody?: ArrayBuffer;
  /** Extra request headers (the chunk hash). Never the token: that is set above. */
  headers?: Record<string, string>;
  idempotencyKey?: string;
  query?: Record<string, string | number | undefined>;
  /** For the few calls that may take longer than the client's normal limit. */
  timeoutMs?: number;
}

const SESSION_GONE = new Set(["E-AUTH-002", "E-AUTH-004"]);

function isEnvelope(value: unknown): value is {
  error: { code: string; retryable: boolean; request_id: string; details?: Record<string, string> };
} {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error = (value as { error: unknown }).error;
  return (
    typeof error === "object" &&
    error !== null &&
    typeof (error as { code?: unknown }).code === "string" &&
    typeof (error as { retryable?: unknown }).retryable === "boolean"
  );
}

export class ApiClient {
  private readonly options: ClientOptions;

  constructor(options: ClientOptions) {
    this.options = options;
  }

  async request<T>(method: "GET" | "POST" | "PUT", path: string, options: RequestOptions = {}): Promise<T> {
    if (!path.startsWith("/api/v1/")) {
      throw new Error("ApiClient only calls same-origin /api/v1/ paths");
    }
    const requestId = (this.options.newRequestId ?? (() => crypto.randomUUID()))();
    const headers: Record<string, string> = {
      ...options.headers,
      Accept: "application/json",
      "X-Request-ID": requestId,
    };
    const token = this.options.getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    if (options.body !== undefined) headers["Content-Type"] = "application/json";
    if (options.rawBody !== undefined) headers["Content-Type"] = "application/octet-stream";
    if (options.idempotencyKey) headers["Idempotency-Key"] = options.idempotencyKey;

    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(options.query ?? {})) {
      if (value !== undefined) params.set(key, String(value));
    }
    const queryString = params.toString();
    const url = queryString ? `${path}?${queryString}` : path;

    const controller = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, options.timeoutMs ?? this.options.timeoutMs ?? DEFAULT_TIMEOUT_MS);
    let response: Response;
    let text: string;
    try {
      response = await (this.options.fetchImpl ?? fetch)(url, {
        method,
        headers,
        body: options.rawBody ?? (options.body === undefined ? undefined : JSON.stringify(options.body)),
        credentials: "same-origin",
        cache: "no-store",
        signal: controller.signal,
      });
      text = response.status === 204 ? "" : await response.text();
    } catch {
      throw new ApiError(timedOut ? "E-NET-003" : "E-NET-001", 0, true, requestId);
    } finally {
      clearTimeout(timer);
    }

    if (response.status === 204) return undefined as T;
    let parsed: unknown = undefined;
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = undefined;
    }
    if (response.ok) {
      if (parsed === undefined) throw new ApiError("E-NET-002", response.status, false, requestId);
      return parsed as T;
    }
    const serverRequestId = response.headers.get("X-Request-ID") ?? requestId;
    const error = isEnvelope(parsed)
      ? new ApiError(
          parsed.error.code,
          response.status,
          parsed.error.retryable,
          parsed.error.request_id,
          parsed.error.details ?? {},
        )
      : new ApiError("E-NET-002", response.status, false, serverRequestId);
    if (SESSION_GONE.has(error.code)) this.options.onUnauthorized();
    throw error;
  }

  health(): Promise<HealthResponse> {
    return this.request("GET", "/api/v1/health");
  }

  login(username: string, password: string): Promise<TokenResponse> {
    return this.request("POST", "/api/v1/auth/login", { body: { username, password } });
  }

  me(): Promise<UserView> {
    return this.request("GET", "/api/v1/auth/me");
  }

  logout(): Promise<void> {
    return this.request("POST", "/api/v1/auth/logout");
  }

  listCases(filter: { status?: CaseStatus; page?: number; pageSize?: number } = {}): Promise<CaseListResponse> {
    return this.request("GET", "/api/v1/cases", {
      query: { status: filter.status, page: filter.page, page_size: filter.pageSize },
    });
  }

  getCase(caseId: string): Promise<CaseDetail> {
    return this.request("GET", `/api/v1/cases/${encodeURIComponent(caseId)}`);
  }

  getReview(caseId: string): Promise<ReviewPacket> {
    return this.request("GET", `/api/v1/cases/${encodeURIComponent(caseId)}/review`);
  }

  /** The rules, the score and the rates the worker decides with. No case data. */
  getEngine(): Promise<EngineView> {
    return this.request("GET", "/api/v1/engine");
  }

  /** What each agent did in the current run, in order. Readable while the run is going. */
  getWorkflow(caseId: string): Promise<WorkflowView> {
    return this.request("GET", `/api/v1/cases/${encodeURIComponent(caseId)}/workflow`);
  }

  // Uploads (Hansika's router, W3-HK-02). The upload screen calls these through the UploadClient interface
  // (web/src/upload/uploadClient.ts).
  createUpload(
    caseId: string,
    slot: DocType,
    expectedSizeBytes: number,
    expectedSha256: string,
    bankSlot?: BankSlot,
  ): Promise<UploadSession> {
    return this.request("POST", "/api/v1/uploads", {
      body: {
        case_id: caseId,
        slot,
        expected_size_bytes: expectedSizeBytes,
        expected_sha256: expectedSha256,
        ...(bankSlot === undefined ? {} : { bank_slot: bankSlot }), // not in the generated schema: the router reads it by hand
      },
    });
  }

  putChunk(sessionId: string, index: number, bytes: ArrayBuffer, chunkSha256: string): Promise<UploadChunkAck> {
    const path = `/api/v1/uploads/${encodeURIComponent(sessionId)}/chunks/${index}`;
    return this.request("PUT", path, { rawBody: bytes, headers: { "X-Chunk-SHA256": chunkSha256 } });
  }

  finaliseUpload(sessionId: string): Promise<FinalisedView> {
    return this.request("POST", `/api/v1/uploads/${encodeURIComponent(sessionId)}/finalise`, {
      timeoutMs: FILE_CHECK_TIMEOUT_MS,
    });
  }

  /** The password goes in the JSON body only: never in the URL, a header, a log or the screen state after sending. */
  submitPassword(sessionId: string, password: string): Promise<FinalisedView> {
    return this.request("POST", `/api/v1/uploads/${encodeURIComponent(sessionId)}/password`, {
      body: { password },
      timeoutMs: FILE_CHECK_TIMEOUT_MS,
    });
  }

  /** One evidence row of this case (W3-RS-02). An unknown id and another case's id are both 404 E-API-005. */
  getEvidence(caseId: string, evId: string): Promise<EvidenceView> {
    return this.request("GET", `/api/v1/cases/${encodeURIComponent(caseId)}/evidence/${encodeURIComponent(evId)}`);
  }

  /**
   * Creates a draft case (201). The applicant label is sent exactly as given, as the only body field: the server
   * checks 1 to 120 characters. The requested amount is not part of creation (it comes from the loan application).
   */
  createCase(applicantLabel: string, idempotencyKey: string): Promise<CaseDetail> {
    return this.request("POST", "/api/v1/cases", { body: { applicant_label: applicantLabel }, idempotencyKey });
  }

  /** Queues a new analysis run (202). The worker runs it; the server refuses a state that cannot start (E-API-008). */
  startRun(caseId: string, idempotencyKey: string): Promise<RunStarted> {
    return this.request("POST", `/api/v1/cases/${encodeURIComponent(caseId)}/runs`, { idempotencyKey });
  }

  answerObjection(
    caseId: string,
    objectionId: string,
    answerText: string,
    idempotencyKey: string,
  ): Promise<ObjectionView> {
    const path = `/api/v1/cases/${encodeURIComponent(caseId)}/objections/${encodeURIComponent(objectionId)}/answer`;
    return this.request("POST", path, { body: { answer_text: answerText }, idempotencyKey });
  }

  submitDecision(caseId: string, body: DecisionRequestBody, idempotencyKey: string): Promise<DecisionView> {
    return this.request("POST", `/api/v1/cases/${encodeURIComponent(caseId)}/decision`, {
      body,
      idempotencyKey,
    });
  }

  listAudit(filter: { page?: number; pageSize?: number; caseId?: string } = {}): Promise<AuditListResponse> {
    return this.request("GET", "/api/v1/audit", {
      query: { case_id: filter.caseId, page: filter.page, page_size: filter.pageSize },
    });
  }

  verifyAudit(): Promise<AuditVerifyResponse> {
    return this.request("GET", "/api/v1/audit/verify");
  }
}
