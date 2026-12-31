// Typed fetch wrapper for the Saakshya API.
// - Only same-origin paths under /api/v1/ (the Vite proxy forwards them); never an absolute URL.
// - Attaches the bearer token in a header (never in the URL) and a fresh X-Request-ID per call.
// - Maps the error envelope to ApiError; anything else becomes E-NET-001 / E-NET-002.
// - On E-AUTH-002/E-AUTH-004 (session gone) it calls onUnauthorized so the app signs out.
// - Never retries anything automatically: a write is only repeated by the user, with the same idempotency key.
import { ApiError } from "../errors";
import type { BankSlot } from "../upload/bankSlot";
import type {
  ActivityView,
  ConsentBody,
  ConsentListView,
  ConsentView,
  CaseReportView,
  CertificateView,
  AnswerView,
  AuditListResponse,
  CodeView,
  AuditVerifyResponse,
  AuditCheckpointView,
  CaseDetail,
  CaseListResponse,
  CaseStatus,
  DecisionRequestBody,
  DecisionView,
  DeskView,
  DocType,
  EvidenceBatch,
  EvidenceView,
  FinalisedView,
  LabView,
  TrickBody,
  HealthResponse,
  ObjectionView,
  ResultsView,
  ReviewPacket,
  RunStarted,
  SanctionsView,
  TokenResponse,
  UploadChunkAck,
  UploadSession,
  UserView,
  EngineView,
  WorkflowView,
  IdentifiedView,
  GuideSwitchView,
  LimitsView,
  MailStatusView,
  ReadyResponse,
  HelperView,
  PageKey,
  BriefView,
  ChangesView,
  WayView,
  ContactView,
  MessageBoxView,
  SendBody,
  SendResult,
  PlanView,
  ChainTrialView,
  TradeContextView,
  StressView,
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
  /** The answer is a picture, not JSON (errors still are JSON). */
  /** Stops the request, for a screen that was left: a browser keeps only six open to one server. */
  signal?: AbortSignal;
  picture?: boolean;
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

/** One page of a document as a picture. `marked`: the server found the cited row and marked it. */
export interface PagePicture {
  blob: Blob;
  marked: boolean;
}

export class ApiClient {
  private readonly options: ClientOptions;

  constructor(options: ClientOptions) {
    this.options = options;
  }

  async request<T>(method: "GET" | "POST" | "PUT" | "DELETE", path: string, options: RequestOptions = {}): Promise<T> {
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
    options.signal?.addEventListener("abort", () => controller.abort(), { once: true });
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, options.timeoutMs ?? this.options.timeoutMs ?? DEFAULT_TIMEOUT_MS);
    let response: Response;
    let text: string;
    let picture: Blob | null = null;
    try {
      response = await (this.options.fetchImpl ?? fetch)(url, {
        method,
        headers,
        body: options.rawBody ?? (options.body === undefined ? undefined : JSON.stringify(options.body)),
        credentials: "same-origin",
        cache: "no-store",
        signal: controller.signal,
      });
      if (options.picture && response.ok) picture = await response.blob();
      text = response.status === 204 || picture !== null ? "" : await response.text();
    } catch {
      throw new ApiError(timedOut ? "E-NET-003" : "E-NET-001", 0, true, requestId);
    } finally {
      clearTimeout(timer);
    }

    if (response.status === 204) return undefined as T;
    if (picture !== null) return { blob: picture, marked: response.headers.get("X-Row-Marked") === "1" } as T;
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

  /** Does the database answer? 503 when it does not. */
  ready(): Promise<ReadyResponse> {
    return this.request("GET", "/api/v1/ready");
  }

  /** Admin only: is a mail server set up? Yes or no, nothing else. */
  getMailStatus(): Promise<MailStatusView> {
    return this.request("GET", "/api/v1/settings/mail");
  }

  /** Admin only: which cases would newly fail if a limit were stricter. Saves nothing. */
  getLimits(): Promise<LimitsView> {
    return this.request("GET", "/api/v1/settings/limits");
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

  /** What waits, what was found and how well the checks did. Counts of stored results. */
  getDesk(): Promise<DeskView> {
    return this.request("GET", "/api/v1/engine/desk");
  }

  /** The approved loans, newest first: draft entries of a practice ledger. */
  listSanctions(): Promise<SanctionsView> {
    return this.request("GET", "/api/v1/sanctions");
  }

  /** The code behind each step, read from the modules this server is running. No case data. */
  getCode(): Promise<CodeView> {
    return this.request("GET", "/api/v1/engine/code");
  }

  /** Our measured test results, misses included, each set on its own. Made-up documents only. */
  getResults(): Promise<ResultsView> {
    return this.request("GET", "/api/v1/engine/results");
  }

  /** Real PDF files of a made-up business with one trick in them. Demo servers only (404 elsewhere). */
  makeTrick(body: TrickBody): Promise<LabView> {
    return this.request("POST", "/api/v1/lab/documents", { body, timeoutMs: FILE_CHECK_TIMEOUT_MS });
  }

  /** Who wrote what in the current run, and at which millisecond. */
  /** Papers, policy, hashes, decision and the state of the audit trail, for a printed report. */
  getCaseReport(caseId: string): Promise<CaseReportView> {
    return this.request("GET", `/api/v1/cases/${encodeURIComponent(caseId)}/report`);
  }

  /** Whether the stored loan, memo and audit trail of a decided case still give what was recorded. Officer and admin. */
  getCertificate(caseId: string): Promise<CertificateView> {
    return this.request("GET", `/api/v1/cases/${encodeURIComponent(caseId)}/certificate`);
  }

  getActivity(caseId: string): Promise<ActivityView> {
    return this.request("GET", `/api/v1/cases/${encodeURIComponent(caseId)}/activity`);
  }

  /** What one PDF is, before it belongs to a case. The server keeps nothing of it. */
  identifyFile(bytes: ArrayBuffer): Promise<IdentifiedView> {
    return this.request("POST", "/api/v1/uploads/identify", { rawBody: bytes, timeoutMs: FILE_CHECK_TIMEOUT_MS });
  }

  /** One question about all cases, the lending rules or this app. `caseId`, `page`: where it was asked. */
  askHelper(question: string, caseId?: string, page?: PageKey): Promise<HelperView> {
    return this.request("POST", "/api/v1/insight/questions", { body: { question, case_id: caseId ?? null, page: page ?? null }, timeoutMs: 45_000 });
  }

  /** May Sarathi ask an online model for general questions? */
  getGuide(): Promise<GuideSwitchView> {
    return this.request("GET", "/api/v1/insight/guide");
  }

  /** Admin only: switch the wider answers on or off for everybody. */
  setGuide(on: boolean): Promise<GuideSwitchView> {
    return this.request("PUT", "/api/v1/insight/guide", { body: { on } });
  }

  /** What to ask the owner, and companies this case shares with others. */
  getBrief(caseId: string): Promise<BriefView> {
    return this.request("GET", `/api/v1/insight/cases/${encodeURIComponent(caseId)}/brief`);
  }

  /** What stands in the way of a yes, and what moved the grade. Officer and admin only. */
  getWay(caseId: string): Promise<WayView> {
    return this.request("GET", `/api/v1/insight/cases/${encodeURIComponent(caseId)}/way`);
  }

  /** What changed between the last two runs that have a result. */
  getChanges(caseId: string): Promise<ChangesView> {
    return this.request("GET", `/api/v1/insight/cases/${encodeURIComponent(caseId)}/changes`);
  }

  /** The EMI and the cover for another amount or time, and when sales fall. Nothing is saved. */
  getPlan(caseId: string, amountPaise: number, months: number, salesFallPct = 0): Promise<PlanView> {
    return this.request("GET", `/api/v1/insight/cases/${encodeURIComponent(caseId)}/plan`, { query: { amount_paise: amountPaise, months, sales_fall_pct: salesFallPct } });
  }

  /** Change one line in a copy of the audit trail and see where the check stops. The real one is only read. */
  tryAudit(seq?: number): Promise<ChainTrialView> {
    return this.request("POST", "/api/v1/insight/audit-trial", { query: { seq } });
  }

  /** For each other party of a money circle, what the applicant's own bank statement shows. Context only. */
  getTradeContext(caseId: string): Promise<TradeContextView> {
    return this.request("GET", `/api/v1/insight/cases/${encodeURIComponent(caseId)}/trade-context`);
  }

  /** The what-if loan today and with a higher rate and higher costs, side by side. A sum on the side. */
  getStress(caseId: string, amountPaise: number, months: number, rateChangeBps = 0, costRisePct = 0): Promise<StressView> {
    return this.request("GET", `/api/v1/insight/cases/${encodeURIComponent(caseId)}/stress`, { query: { amount_paise: amountPaise, months, rate_change_bps: rateChangeBps, cost_rise_pct: costRisePct } });
  }

  /** One question about one case. It changes nothing on the server. */
  askCase(caseId: string, question: string, after?: string): Promise<AnswerView> {
    return this.request("POST", `/api/v1/cases/${encodeURIComponent(caseId)}/questions`, { body: { question, after: after || null }, timeoutMs: 45_000 });
  }

  /** One page of a document, drawn by the server. The file itself is never sent to the browser. */
  async getDocumentPage(caseId: string, docId: string, page: number, evId?: string, signal?: AbortSignal): Promise<PagePicture> {
    const path = `/api/v1/cases/${encodeURIComponent(caseId)}/documents/${encodeURIComponent(docId)}/pages/${page}`;
    return this.request("GET", path, { query: { ev_id: evId }, picture: true, signal, timeoutMs: FILE_CHECK_TIMEOUT_MS });
  }

  /** Take a case off the list. The server refuses it once anything was decided; the audit trail keeps a record. */
  removeCase(caseId: string): Promise<void> {
    return this.request("DELETE", `/api/v1/cases/${encodeURIComponent(caseId)}`);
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

  /** The consent records of a case, oldest first, with the note that is shown with them. */
  getConsent(caseId: string): Promise<ConsentListView> {
    return this.request("GET", `/api/v1/cases/${encodeURIComponent(caseId)}/consent`);
  }

  /** Add one consent record (officers and admins). A record is never changed: a correction is a new one. */
  recordConsent(caseId: string, body: ConsentBody): Promise<ConsentView> {
    return this.request("POST", `/api/v1/cases/${encodeURIComponent(caseId)}/consent`, { body });
  }

  /** Up to 50 evidence rows of this case in one read, in the order asked. Another case's or an unknown id is only
   * listed in `missing`. */
  getEvidenceList(caseId: string, evIds: readonly string[]): Promise<EvidenceBatch> {
    const query = new URLSearchParams(evIds.map((ev) => ["ids", ev]));
    return this.request("GET", `/api/v1/cases/${encodeURIComponent(caseId)}/evidence?${query.toString()}`);
  }

  /**
   * Creates a draft case (201). The applicant label is sent exactly as given, as the only body field: the server
   * checks 1 to 120 characters. The requested amount is not part of creation (it comes from the loan application).
   */
  createCase(applicantLabel: string, idempotencyKey: string, email?: string): Promise<CaseDetail> {
    return this.request("POST", "/api/v1/cases", { body: { applicant_label: applicantLabel, ...(email ? { email } : {}) }, idempotencyKey });
  }

  /** The address of the business, drafts in three languages, and what was sent. An analyst gets only what was sent. */
  getMessageBox(caseId: string): Promise<MessageBoxView> {
    return this.request("GET", `/api/v1/cases/${encodeURIComponent(caseId)}/message`);
  }

  setContact(caseId: string, email: string): Promise<ContactView> {
    return this.request("PUT", `/api/v1/cases/${encodeURIComponent(caseId)}/contact`, { body: { email } });
  }

  /** One mail. The same key never sends twice. The mail server may take half a minute. */
  sendMessage(caseId: string, body: SendBody, idempotencyKey: string): Promise<SendResult> {
    return this.request("POST", `/api/v1/cases/${encodeURIComponent(caseId)}/message`, { body, idempotencyKey, timeoutMs: 60_000 });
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

  listAudit(filter: { page?: number; pageSize?: number; caseId?: string; decisions?: boolean } = {}): Promise<AuditListResponse> {
    return this.request("GET", "/api/v1/audit", {
      query: { case_id: filter.caseId, decisions: filter.decisions ? "true" : undefined, page: filter.page, page_size: filter.pageSize },
    });
  }

  verifyAudit(): Promise<AuditVerifyResponse> {
    return this.request("GET", "/api/v1/audit/verify");
  }

  /** The last line of the audit trail, to keep outside this computer. */
  auditCheckpoint(): Promise<AuditCheckpointView> {
    return this.request("GET", "/api/v1/audit/checkpoint");
  }
}
