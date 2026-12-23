import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { Icon, readTheme } from "../ui";

export function LoginPage() {
  const { session, login } = useAuth();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [shown, setShown] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  if (session) {
    const from = (location.state as { from?: string } | null)?.from;
    return <Navigate to={from && from !== "/login" ? from : "/cases"} replace />;
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await login(username.trim(), password);
    } catch (err) {
      setError(toApiError(err));
      setPassword("");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    // The cover is always dark (guide page 14); only the form card follows the saved theme.
    <div className="login-cover" data-theme="dark">
      <div className="login-brand">
        <h1 className="login-name">
          Saakshya<span className="brand-dot">.</span>
        </h1>
        <p className="login-mark" lang="sa">
          साक्ष्य
        </p>
        <p className="login-line">Every number has a source. Every decision has a person.</p>
      </div>
      <section className="card login-card" data-theme={readTheme()} aria-labelledby="login-title">
        <h2 id="login-title">Sign in</h2>
        <form onSubmit={handleSubmit} noValidate>
          <div className="field">
            <label htmlFor="username">Username</label>
            <input
              id="username"
              name="username"
              autoComplete="username"
              required
              maxLength={64}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="password">Password</label>
            <div className="password-row">
              <input
                id="password"
                name="password"
                type={shown ? "text" : "password"}
                autoComplete="current-password"
                required
                maxLength={128}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button
                type="button"
                className="password-eye"
                aria-label={shown ? "Hide password" : "Show password"}
                aria-pressed={shown}
                onClick={() => setShown((value) => !value)}
              >
                <Icon name="eye" size={16} />
              </button>
            </div>
          </div>
          <button type="submit" className="btn-main" disabled={submitting || !username || !password}>
            {submitting ? "Signing in…" : "Sign in"}
          </button>
        </form>
        <div aria-live="assertive">{error ? <ErrorNotice error={error} /> : null}</div>
        <p className="muted">Dev users and their one-time passwords are printed in the API terminal at start-up.</p>
      </section>
    </div>
  );
}
