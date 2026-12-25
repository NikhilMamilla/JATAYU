// New case (guide page 18): the business name and, if known, its e-mail address, then the case's upload page. The loan amount is not typed here: it
// is read from the loan application once one is uploaded. A new case is a DRAFT; this screen never says it can be
// approved. Officers and admins only (the server's rule); anyone else sees why there is no form.
import { type FormEvent, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { CaseDetail } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BackLink } from "../components/BackLink";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { isEmail, WRONG_EMAIL } from "../lib/email";
import { OPTIONAL_KINDS, REQUIRED_KINDS } from "../lib/documents";
import { useIdempotencyKey } from "../lib/idempotency";

export const NAME_MAX = 120;

/** What the screen needs from the API client (a test passes a fake). */
export interface NewCaseClient {
  createCase(applicantLabel: string, idempotencyKey: string, email?: string): Promise<CaseDetail>;
}

export function NewCasePage() {
  const { client, session } = useAuth();
  const canCreate = session?.user.role === "officer" || session?.user.role === "admin";
  return <NewCaseView client={client} canCreate={canCreate} />;
}

export function NewCaseView({ client, canCreate }: { client: NewCaseClient; canCreate: boolean }) {
  const navigate = useNavigate();
  // One key per attempt: kept for a retry after a lost answer, replaced after a refusal.
  const { key, reset } = useIdempotencyKey();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [wrongEmail, setWrongEmail] = useState(false);
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const [error, setError] = useState<ApiError | null>(null);
  const label = name.trim();
  const valid = label.length >= 1 && label.length <= NAME_MAX;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid || inFlight.current) return; // a second click before React re-renders is ignored too
    const address = email.trim();
    if (address !== "" && !isEmail(address)) return setWrongEmail(true);
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const created = await (address === "" ? client.createCase(label, key) : client.createCase(label, key, address));
      reset();
      navigate(`/cases/${encodeURIComponent(created.case_id)}/upload`);
    } catch (err: unknown) {
      const apiError = toApiError(err);
      if (!apiError.retryable) reset();
      setError(apiError);
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="new-case-title" className="new-case">
      <BackLink />
      {canCreate ? (
        <form className="box new-case-form" onSubmit={(event) => void submit(event)} noValidate>
          <h1 id="new-case-title" className="box-title">
            New case
          </h1>
          <p className="muted">
            Only the name is needed. The amount is read from the loan application. Next you add the documents:{" "}
            {REQUIRED_KINDS.length} are mandatory, {OPTIONAL_KINDS.length} are optional.
          </p>
          <div className="field">
            <label htmlFor="business-name">Business name</label>
            <input
              id="business-name"
              type="text"
              autoComplete="off"
              maxLength={NAME_MAX}
              value={name}
              disabled={busy}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div className={`field${wrongEmail ? " field-invalid" : ""}`}>
            <label htmlFor="business-email">E-mail of the business</label>
            <input
              id="business-email"
              type="email"
              autoComplete="off"
              maxLength={254}
              value={email}
              disabled={busy}
              aria-invalid={wrongEmail}
              aria-describedby="business-email-help"
              onChange={(e) => {
                setEmail(e.target.value);
                setWrongEmail(false);
              }}
            />
            <span id="business-email-help" className="field-help">
              Not required. We use it only to tell them the decision.
            </span>
            {wrongEmail && (
              <span className="field-error" role="alert">
                {WRONG_EMAIL}
              </span>
            )}
          </div>
          <div className="actions">
            <button type="submit" className="btn-main" disabled={!valid || busy}>
              Create and upload documents
            </button>
            <Link className="btn" to="/cases">
              Cancel
            </Link>
          </div>
          {error && <ErrorNotice error={error} />}
        </form>
      ) : (
        <div className="box new-case-form">
          <h1 id="new-case-title" className="box-title">
            New case
          </h1>
          <p className="muted">Only officers and admins can create cases.</p>
        </div>
      )}
    </section>
  );
}
