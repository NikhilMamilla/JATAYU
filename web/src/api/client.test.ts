// T-UI-03..08: the API client.
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "../errors";
import { ApiClient } from "./client";

function json(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

function envelope(code: string, retryable = false) {
  return { error: { code, message: "m", retryable, request_id: "srv-req-123", details: { fields: "x" } } };
}

function make(fetchImpl: typeof fetch, token: string | null = "tok-abc") {
  const onUnauthorized = vi.fn();
  const client = new ApiClient({ getToken: () => token, onUnauthorized, fetchImpl, newRequestId: () => "req-0001" });
  return { client, onUnauthorized };
}

describe("ApiClient", () => {
  it("T-UI-03 attaches token in the Authorization header, never in the URL", async () => {
    const fetchImpl = vi.fn(async () => json(200, { items: [], page: 1, page_size: 20, total: 0, synthetic: true }));
    const { client } = make(fetchImpl as unknown as typeof fetch);
    await client.listCases({ page: 2 });
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    const headers = init.headers as Record<string, string>;
    expect(url).toBe("/api/v1/cases?page=2");
    expect(url).not.toContain("tok-abc");
    expect(headers.Authorization).toBe("Bearer tok-abc");
    expect(headers["X-Request-ID"]).toBe("req-0001");
    expect(init.credentials).toBe("same-origin");
  });

  it("T-UI-04 maps the error envelope to a typed ApiError", async () => {
    const fetchImpl = vi.fn(async () => json(409, envelope("E-DEC-001")));
    const { client, onUnauthorized } = make(fetchImpl as unknown as typeof fetch);
    const error = await client.getCase("CASE-A001").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      code: "E-DEC-001",
      status: 409,
      retryable: false,
      requestId: "srv-req-123",
      details: { fields: "x" },
    });
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it.each(["E-AUTH-002", "E-AUTH-004"])("T-UI-05 %s signs the user out", async (code) => {
    const fetchImpl = vi.fn(async () => json(401, envelope(code)));
    const { client, onUnauthorized } = make(fetchImpl as unknown as typeof fetch);
    await expect(client.me()).rejects.toMatchObject({ code });
    expect(onUnauthorized).toHaveBeenCalledOnce();
  });

  it("T-UI-05b a failed login (E-AUTH-001) does not trigger sign-out handling", async () => {
    const fetchImpl = vi.fn(async () => json(401, envelope("E-AUTH-001")));
    const { client, onUnauthorized } = make(fetchImpl as unknown as typeof fetch, null);
    await expect(client.login("officer1", "wrong")).rejects.toMatchObject({ code: "E-AUTH-001" });
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("T-UI-06 network failure becomes E-NET-001; non-envelope error becomes E-NET-002", async () => {
    const down = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    });
    await expect(make(down as unknown as typeof fetch).client.health()).rejects.toMatchObject({ code: "E-NET-001" });
    const proxyPage = vi.fn(async () => new Response("<html>Bad Gateway</html>", { status: 502 }));
    await expect(make(proxyPage as unknown as typeof fetch).client.health()).rejects.toMatchObject({
      code: "E-NET-002",
      status: 502,
    });
  });

  it("T-UI-07 never retries: one fetch per call, even for retryable server errors", async () => {
    const fetchImpl = vi.fn(async () => json(503, envelope("E-SYS-002", true)));
    const { client } = make(fetchImpl as unknown as typeof fetch);
    const body = {
      kind: "APPROVE" as const,
      case_version: 3,
      run_no: 1,
      proposal_hash: "a".repeat(64),
      cam_hash: "b".repeat(64),
      reason_text: "",
    };
    await expect(client.submitDecision("CASE-A001", body, "key-0123456789abcdef")).rejects.toMatchObject({
      code: "E-SYS-002",
      retryable: true,
    });
    expect(fetchImpl).toHaveBeenCalledOnce();
    const [, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect((init.headers as Record<string, string>)["Idempotency-Key"]).toBe("key-0123456789abcdef");
  });

  it("T-UI-57 starts a run with the idempotency key and no body", async () => {
    const fetchImpl = vi.fn(async () => json(202, { case_id: "CASE-A001", run_no: 2, status: "QUEUED", case_version: 5 }));
    const { client } = make(fetchImpl as unknown as typeof fetch);
    await expect(client.startRun("CASE-A001", "key-0123456789abcdef")).resolves.toMatchObject({ run_no: 2 });
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/cases/CASE-A001/runs");
    expect(init.method).toBe("POST");
    expect(init.body).toBeUndefined();
    expect((init.headers as Record<string, string>)["Idempotency-Key"]).toBe("key-0123456789abcdef");
  });

  it("T-UI-58 creates a case with a POST, the applicant label as the only body field, and the idempotency key", async () => {
    const detail = { case_id: "CASE-N001", applicant_label: "Meruva Textiles", status: "DRAFT" };
    const fetchImpl = vi.fn(async () => json(201, detail));
    const { client } = make(fetchImpl as unknown as typeof fetch);
    await expect(client.createCase("Meruva Textiles", "key-0123456789abcdef")).resolves.toMatchObject({
      case_id: "CASE-N001",
    });
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/cases");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ applicant_label: "Meruva Textiles" });
    expect((init.headers as Record<string, string>)["Idempotency-Key"]).toBe("key-0123456789abcdef");
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  });

  it("T-UI-59 sends the label as given: no trimming, no case change, no extra field", async () => {
    const fetchImpl = vi.fn(async () => json(201, {}));
    const { client } = make(fetchImpl as unknown as typeof fetch);
    await client.createCase("  Talari & Sons <b>  ", "key-0123456789abcdef");
    const [, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(JSON.parse(init.body as string)).toEqual({ applicant_label: "  Talari & Sons <b>  " });
  });

  it("T-UI-60 a refused case creation becomes a typed ApiError with the server's code", async () => {
    const fetchImpl = vi.fn(async () => json(422, envelope("E-API-002")));
    const { client, onUnauthorized } = make(fetchImpl as unknown as typeof fetch);
    const error = await client.createCase("", "key-0123456789abcdef").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ code: "E-API-002", status: 422, requestId: "srv-req-123" });
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("T-UI-61 the same key sent twice is the server's replay; a conflict (E-API-003) is passed on, not retried", async () => {
    const fetchImpl = vi.fn(async () => json(409, envelope("E-API-003")));
    const { client } = make(fetchImpl as unknown as typeof fetch);
    await expect(client.createCase("Meruva Textiles", "key-0123456789abcdef")).rejects.toMatchObject({
      code: "E-API-003",
    });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it("T-UI-08 refuses absolute or foreign URLs and encodes path ids", async () => {
    const fetchImpl = vi.fn(async () => json(200, {}));
    const { client } = make(fetchImpl as unknown as typeof fetch);
    await expect(client.request("GET", "https://evil.example/api/v1/cases")).rejects.toThrow(/same-origin/);
    await client.getCase("../../auth/me");
    const [url] = fetchImpl.mock.calls[0] as unknown as [string];
    expect(url).toBe("/api/v1/cases/..%2F..%2Fauth%2Fme");
  });

  it("T-UI-47 reads one evidence row with a GET under the case, both ids encoded", async () => {
    const fetchImpl = vi.fn(async () => json(200, {}));
    const { client } = make(fetchImpl as unknown as typeof fetch);
    await client.getEvidence("CASE-A001", "ev:A1B2C3:T:p002:r014");
    await client.getEvidence("../x", "../../audit");
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/cases/CASE-A001/evidence/ev%3AA1B2C3%3AT%3Ap002%3Ar014");
    expect(init.method).toBe("GET");
    expect(init.body).toBeUndefined();
    const [url2] = fetchImpl.mock.calls[1] as unknown as [string];
    expect(url2).toBe("/api/v1/cases/..%2Fx/evidence/..%2F..%2Faudit");
  });
});
