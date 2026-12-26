import { useState, type FormEvent, type KeyboardEvent, type MouseEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { Icon, ThemeSwitch } from "../ui";

export function LoginPage() {
  const { session, login } = useAuth();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [shown, setShown] = useState(false);
  const [caps, setCaps] = useState(false);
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

  const ready = username !== "" && password !== "";
  const noteCaps = (event: KeyboardEvent) => setCaps(event.getModifierState("CapsLock"));
  /** The soft light in the card follows the mouse. */
  const light = (event: MouseEvent<HTMLElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    event.currentTarget.style.setProperty("--x", `${event.clientX - box.left}px`);
    event.currentTarget.style.setProperty("--y", `${event.clientY - box.top}px`);
  };

  return (
    <div className="login-cover">
      <div className="login-brand">
        <h1 className="login-name">
          Saakshya<span className="brand-dot">.</span>
        </h1>
        <p className="login-mark" lang="sa">
          साक्ष्य
        </p>
        <p className="login-line">Every number has a source. Every decision has a person.</p>
      </div>
      <section className="login-card" aria-labelledby="login-title" onMouseMove={light}>
        <div className="login-beam" aria-hidden="true" />
        <div className="login-glow" aria-hidden="true" />
        <div className="login-in">
          <ThemeSwitch className="round login-theme" />
          <h2 id="login-title">Sign in</h2>
          <p className="login-who">For bank staff. Your admin gives you the account.</p>
          <form onSubmit={handleSubmit} noValidate>
            <div className="login-field">
              <input
                id="username"
                name="username"
                autoComplete="username"
                placeholder=" "
                required
                maxLength={64}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
              />
              <label htmlFor="username">Username</label>
              <Icon name="user" size={18} />
            </div>
            <div className="login-field">
              <input
                id="password"
                name="password"
                type={shown ? "text" : "password"}
                autoComplete="current-password"
                placeholder=" "
                required
                maxLength={128}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                onKeyDown={noteCaps}
                onKeyUp={noteCaps}
                onBlur={() => setCaps(false)}
              />
              <label htmlFor="password">Password</label>
              <Icon name="lock" size={18} />
              <button
                type="button"
                className="login-eye"
                aria-label={shown ? "Hide password" : "Show password"}
                aria-pressed={shown}
                onClick={() => setShown((value) => !value)}
              >
                <Icon name="eye" size={18} />
              </button>
            </div>
            <p className="login-caps" aria-live="polite">{caps ? "Caps Lock is on" : ""}</p>
            <button type="submit" className="login-go" data-busy={submitting || undefined} disabled={submitting || !ready}>
              {submitting && <span className="login-spin" aria-hidden="true" />}
              {submitting ? "Signing in…" : "Sign in"}
              <span className="login-arrow" aria-hidden="true">→</span>
            </button>
          </form>
        </div>
        <div className="login-error" aria-live="assertive">{error ? <ErrorNotice error={error} /> : null}</div>
      </section>
    </div>
  );
}
