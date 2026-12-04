// T-UI-13: login screen signs in through the client and shows API errors with their code.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { LoginPage } from "./LoginPage";

function renderLogin(fetchImpl: typeof fetch) {
  render(
    <AuthProvider fetchImpl={fetchImpl}>
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/cases" element={<p>case list</p>} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  );
}

async function fillAndSubmit(password: string) {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Username"), "officer1");
  await user.type(screen.getByLabelText("Password"), password);
  await user.click(screen.getByRole("button", { name: "Sign in" }));
}

describe("LoginPage (T-UI-13)", () => {
  it("signs in and moves to the case list", async () => {
    const fetchImpl = vi.fn(async () =>
      new Response(
        JSON.stringify({
          access_token: "tok",
          token_type: "bearer",
          expires_in: 3600,
          user: { user_id: "u-1", username: "officer1", role: "officer" },
        }),
        { status: 200 },
      ),
    );
    renderLogin(fetchImpl as unknown as typeof fetch);
    await fillAndSubmit("correct-password");
    expect(await screen.findByText("case list")).toBeTruthy();
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/login");
    expect(JSON.parse(init.body as string)).toEqual({ username: "officer1", password: "correct-password" });
  });

  it("shows the friendly message and code on failure and clears the password", async () => {
    const fetchImpl = vi.fn(async () =>
      new Response(
        JSON.stringify({
          error: { code: "E-AUTH-001", message: "x", retryable: false, request_id: "req-9", details: {} },
        }),
        { status: 401 },
      ),
    );
    renderLogin(fetchImpl as unknown as typeof fetch);
    await fillAndSubmit("wrong");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("The username or password is not correct.");
    expect(alert.textContent).toContain("E-AUTH-001");
    expect((screen.getByLabelText("Password") as HTMLInputElement).value).toBe("");
  });
});
