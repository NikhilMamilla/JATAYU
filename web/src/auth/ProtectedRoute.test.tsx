// T-UI-09: protected routes redirect when signed out; a stored valid session is restored on refresh.
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { AuthProvider, SESSION_STORAGE_KEY } from "./AuthContext";
import { ProtectedRoute } from "./ProtectedRoute";

function renderAt(path: string) {
  render(
    <AuthProvider fetchImpl={(async () => new Response("{}")) as unknown as typeof fetch}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/login" element={<p>login page</p>} />
          <Route
            path="/cases"
            element={
              <ProtectedRoute>
                <p>secret cases</p>
              </ProtectedRoute>
            }
          />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  );
}

describe("ProtectedRoute (T-UI-09)", () => {
  it("redirects to /login when signed out", () => {
    renderAt("/cases");
    expect(screen.getByText("login page")).toBeTruthy();
    expect(screen.queryByText("secret cases")).toBeNull();
  });

  it("shows the page for a stored, unexpired session", () => {
    const session = { token: "t", user: { user_id: "u-1", username: "officer1", role: "officer" }, expiresAt: Date.now() + 60_000 };
    window.sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
    renderAt("/cases");
    expect(screen.getByText("secret cases")).toBeTruthy();
  });

  it("ignores an expired or malformed stored session", () => {
    window.sessionStorage.setItem(
      SESSION_STORAGE_KEY,
      JSON.stringify({ token: "t", user: { username: "x" }, expiresAt: Date.now() - 1 }),
    );
    renderAt("/cases");
    expect(screen.getByText("login page")).toBeTruthy();
    window.sessionStorage.setItem(SESSION_STORAGE_KEY, "{not json");
    renderAt("/cases");
    expect(screen.getAllByText("login page").length).toBeGreaterThan(0);
  });
});
