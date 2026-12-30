// New case (guide page 18): the business name and, if known, its e-mail address, then the case's upload page. The loan amount is not typed here: it
// is read from the loan application once one is uploaded. A new case is a DRAFT; this screen never says it can be
// approved. Officers and admins only (the server's rule); anyone else sees why there is no form.
import { type FormEvent, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { CaseDetail, ConsentBody, ConsentView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { CaseSteps } from "../components/CaseSteps";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { isEmail, WRONG_EMAIL } from "../lib/email";
import { type DocumentKind, OPTIONAL_KINDS, REQUIRED_KINDS } from "../lib/documents";
import { useIdempotencyKey } from "../lib/idempotency";
import { Icon } from "../ui";
import { type Basis, ConsentFields, DEFAULT_NOTICE, DEFAULT_PURPOSE, NOTICE_PATTERN } from "./case/ConsentBox";

export const NAME_MAX = 120;

/** What the screen needs from the API client (a test passes a fake). */
export interface NewCaseClient {
  createCase(applicantLabel: string, idempotencyKey: string, email?: string): Promise<CaseDetail>;
  recordConsent?(caseId: string, body: ConsentBody): Promise<ConsentView>;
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
  const [consent, setConsent] = useState(false);
  const [basis, setBasis] = useState<Basis | "">("");
  const [notice, setNotice] = useState(DEFAULT_NOTICE);
  const [unrecorded, setUnrecorded] = useState<string | null>(null); // a case made whose consent could not be recorded
  const label = name.trim();
  const consentReady = !consent || (basis !== "" && NOTICE_PATTERN.test(notice));
  const valid = label.length >= 1 && label.length <= NAME_MAX && consentReady && unrecorded === null;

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
      if (consent && basis !== "" && client.recordConsent) {
        try {
          await client.recordConsent(created.case_id, { basis, purpose: DEFAULT_PURPOSE, notice_version: notice });
        } catch (err: unknown) {
          setUnrecorded(created.case_id); // the case exists: never make a second one, say what is missing
          setError(toApiError(err));
          return;
        }
      }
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
      <CaseSteps now={1} />
      <div className="case-two">
        {canCreate ? (
          <form className="box new-case-form" onSubmit={(event) => void submit(event)} noValidate>
            <h1 id="new-case-title">New case</h1>
            <p className="muted">Only the name is needed. The amount is read from the loan application.</p>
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
              <span id="business-email-help" className={wrongEmail ? "field-error" : "field-help"} role={wrongEmail ? "alert" : undefined}>
                {wrongEmail ? WRONG_EMAIL : "Not required. We use it only to tell them the decision."}
              </span>
            </div>
            {client.recordConsent && (
              <fieldset className="cn-new">
                <legend>Consent of the applicant</legend>
                <label className="cn-check">
                  <input type="checkbox" checked={consent} disabled={busy || unrecorded !== null} onChange={(e) => setConsent(e.target.checked)} /> Record that the applicant gave consent
                </label>
                {consent && <ConsentFields idPrefix="new-cn" basis={basis} notice={notice} disabled={busy || unrecorded !== null} onBasis={setBasis} onNotice={setNotice} />}
                <p className="muted">This is a record of consent. It is not by itself compliance with the data protection law. It can also be added on the case later.</p>
              </fieldset>
            )}
            {error && <ErrorNotice error={error} />}
            {unrecorded !== null && (
              <p role="status">
                The case was made, but the consent was not recorded. Add it on the case page.{" "}
                <Link to={`/cases/${encodeURIComponent(unrecorded)}/upload`}>Go on to upload documents</Link>
              </p>
            )}
            <div className="new-case-actions">
              <button type="submit" className="btn-main" disabled={!valid || busy}>
                Create and upload documents <Icon name="arrow-right" />
              </button>
              <Link to="/cases">Cancel</Link>
            </div>
          </form>
        ) : (
          <div className="box new-case-form">
            <h1 id="new-case-title">New case</h1>
            <p className="muted">Only officers and admins can create cases.</p>
          </div>
        )}
        <section className="box ready" aria-labelledby="ready-title">
          <h2 id="ready-title">Keep these ready for the next step</h2>
          <p>{REQUIRED_KINDS.length} needed</p>
          <ReadyList kinds={REQUIRED_KINDS} />
          <p>{OPTIONAL_KINDS.length} optional</p>
          <ReadyList kinds={OPTIONAL_KINDS} />
        </section>
      </div>
    </section>
  );
}

/** What each document tells, or that it is only stored today. */
function ReadyList({ kinds }: { kinds: readonly DocumentKind[] }) {
  return (
    <ul className="ready-list">
      {kinds.map((k) => (
        <li key={k.type}>
          <strong>{k.name}</strong>
          <span>{k.uploads.startsWith("Stored") ? k.uploads : k.tells}</span>
        </li>
      ))}
    </ul>
  );
}
