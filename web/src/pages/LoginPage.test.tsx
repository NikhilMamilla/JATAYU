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

  it("T-UI-62 the cover is always dark and carries the name and the Sanskrit word in their own language", () => {
    window.localStorage.setItem("saakshya.theme", "light");
    renderLogin(vi.fn() as unknown as typeof fetch);
    const cover = document.querySelector(".login-cover");
    expect(cover?.getAttribute("data-theme")).toBe("dark");
    expect(screen.getByRole("heading", { name: /Saakshya/ })).toBeTruthy();
    const mark = document.querySelector('.login-mark[lang="sa"]');
    expect(mark?.textContent).toBe("साक्ष्य");
    expect(screen.getByText("Every number has a source. Every decision has a person.")).toBeTruthy();
  });

  it("T-UI-63 only the form follows the saved theme", () => {
    window.localStorage.setItem("saakshya.theme", "dark");
    const { unmount } = render(
      <AuthProvider fetchImpl={vi.fn() as unknown as typeof fetch}>
        <MemoryRouter initialEntries={["/login"]}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    );
    expect(document.querySelector(".login-cover")?.getAttribute("data-theme")).toBe("dark");
    expect(document.querySelector(".login-card")?.getAttribute("data-theme")).toBe("dark");
    unmount();
    window.localStorage.setItem("saakshya.theme", "light");
    renderLogin(vi.fn() as unknown as typeof fetch);
    expect(document.querySelector(".login-cover")?.getAttribute("data-theme")).toBe("dark");
    expect(document.querySelector(".login-card")?.getAttribute("data-theme")).toBe("light");
    window.localStorage.removeItem("saakshya.theme");
  });

  it("T-UI-64 the eye button shows and hides the password without changing what was typed", async () => {
    renderLogin(vi.fn() as unknown as typeof fetch);
    const user = userEvent.setup();
    const field = screen.getByLabelText("Password") as HTMLInputElement;
    await user.type(field, "abc");
    expect(field.type).toBe("password");
    await user.click(screen.getByRole("button", { name: "Show password" }));
    expect(field.type).toBe("text");
    expect(field.value).toBe("abc");
    await user.click(screen.getByRole("button", { name: "Hide password" }));
    expect(field.type).toBe("password");
  });

  it("T-UI-65 the page keeps the ids and words the browser checks look for", () => {
    renderLogin(vi.fn() as unknown as typeof fetch);
    expect(document.getElementById("username")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeTruthy();
  });

  it("T-UI-98 the sign-in box does not print where dev passwords are shown", () => {
    renderLogin(vi.fn() as unknown as typeof fetch);
    expect(document.body.textContent).not.toMatch(/Dev users|one-time passwords/i);
  });
});
