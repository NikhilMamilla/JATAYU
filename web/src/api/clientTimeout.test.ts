// T-UI-16: no screen waits forever. A call that does not answer within the time limit fails with E-NET-003
// (retryable, so the decision screen keeps the same idempotency key for the officer's retry).
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "../errors";
import { ApiClient } from "./client";

describe("request time limit (T-UI-16)", () => {
  it("aborts a call that hangs and reports E-NET-003", async () => {
    const fetchImpl = vi.fn(
      (_url: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
        }),
    );
    const client = new ApiClient({
      getToken: () => "tok",
      onUnauthorized: () => undefined,
      fetchImpl: fetchImpl as unknown as typeof fetch,
      newRequestId: () => "req-0001",
      timeoutMs: 20,
    });
    const error = await client.getCase("CASE-A001").catch((err: unknown) => err);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("E-NET-003");
    expect((error as ApiError).retryable).toBe(true);
  });

  it("still reports E-NET-001 when the network fails before the limit", async () => {
    const fetchImpl = vi.fn(async () => {
      throw new TypeError("failed to fetch");
    });
    const client = new ApiClient({
      getToken: () => "tok",
      onUnauthorized: () => undefined,
      fetchImpl: fetchImpl as unknown as typeof fetch,
      timeoutMs: 1000,
    });
    const error = (await client.health().catch((err: unknown) => err)) as ApiError;
    expect(error.code).toBe("E-NET-001");
  });
});
