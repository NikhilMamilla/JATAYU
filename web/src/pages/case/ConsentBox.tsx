// The record of the applicant's consent (H6), on the case: the records, oldest first, the note that goes with them, and
// for an officer or admin a short form to add one. It records; it blocks nothing. A record is never changed: a
// correction is a new record.
import { type FormEvent, useCallback, useEffect, useState } from "react";

import type { ApiClient } from "../../api/client";
import type { ConsentBody, ConsentListView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { formatWhen } from "../../lib/when";
import { Loader } from "../../ui";

export type Basis = ConsentBody["basis"];
export const BASIS_LABELS: Record<Basis, string> = {
  SIGNED_FORM: "A signed form",
  ELECTRONIC: "Electronically",
  ON_A_CALL: "On a call",
};
export const DEFAULT_PURPOSE = "Assess this loan application";
export const DEFAULT_NOTICE = "v1";
export const NOTICE_PATTERN = /^[A-Za-z0-9._-]{1,20}$/;

type ConsentClient = Pick<ApiClient, "getConsent" | "recordConsent">;
type State = { kind: "loading" } | { kind: "ready"; list: ConsentListView } | { kind: "error"; error: ApiError };

export function ConsentBox({ caseId, client, canRecord }: { caseId: string; client: ConsentClient; canRecord: boolean }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const load = useCallback(() => {
    let active = true;
    client.getConsent(caseId).then(
      (list) => active && setState({ kind: "ready", list }),
      (err: unknown) => active && setState({ kind: "error", error: toApiError(err) }),
    );
    return () => {
      active = false;
    };
  }, [caseId, client]);
  useEffect(load, [load]);

  return (
    <section className="box cn-box" aria-labelledby="cn-title">
      <h2 id="cn-title" className="box-title">Consent of the applicant</h2>
      {state.kind === "loading" && <Loader>Reading the consent records</Loader>}
      {state.kind === "error" && <ErrorNotice error={state.error} />}
      {state.kind === "ready" && (
        <>
          {state.list.records.length === 0 ? (
            <p className="muted">No consent has been recorded for this case.</p>
          ) : (
            <ul className="cn-list">
              {state.list.records.map((r) => (
                <li key={r.consent_id}>
                  <strong>{BASIS_LABELS[r.basis]}</strong>, notice {r.notice_version}: {r.purpose}
                  <span className="muted cn-who">
                    {" "}
                    Recorded by {r.recorded_by_name ?? "a user who is no longer known"}, {formatWhen(r.recorded_at)}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p className="muted">{state.list.note}</p>
        </>
      )}
      {canRecord && state.kind === "ready" && <ConsentForm caseId={caseId} client={client} onAdded={load} />}
    </section>
  );
}

/** The three fields of a record. Shared with the New case screen. */
export function ConsentFields({
  idPrefix,
  basis,
  notice,
  disabled,
  onBasis,
  onNotice,
}: {
  idPrefix: string;
  basis: Basis | "";
  notice: string;
  disabled: boolean;
  onBasis: (b: Basis | "") => void;
  onNotice: (n: string) => void;
}) {
  const wrongNotice = notice !== "" && !NOTICE_PATTERN.test(notice);
  return (
    <>
      <div className="field">
        <label htmlFor={`${idPrefix}-basis`}>How the applicant gave consent</label>
        <select id={`${idPrefix}-basis`} value={basis} disabled={disabled} onChange={(e) => onBasis(e.target.value as Basis | "")}>
          <option value="">Choose</option>
          {(Object.keys(BASIS_LABELS) as Basis[]).map((b) => (
            <option key={b} value={b}>{BASIS_LABELS[b]}</option>
          ))}
        </select>
      </div>
      <div className={`field${wrongNotice ? " field-invalid" : ""}`}>
        <label htmlFor={`${idPrefix}-notice`}>Version of the notice shown</label>
        <input
          id={`${idPrefix}-notice`}
          type="text"
          autoComplete="off"
          maxLength={20}
          value={notice}
          disabled={disabled}
          aria-invalid={wrongNotice}
          aria-describedby={`${idPrefix}-notice-help`}
          onChange={(e) => onNotice(e.target.value)}
        />
        <span id={`${idPrefix}-notice-help`} className={wrongNotice ? "field-error" : "field-help"}>
          {wrongNotice ? "Letters, digits, dots, dashes and underscores only, up to 20." : `For what purpose: ${DEFAULT_PURPOSE}.`}
        </span>
      </div>
    </>
  );
}

function ConsentForm({ caseId, client, onAdded }: { caseId: string; client: ConsentClient; onAdded: () => void }) {
  const [basis, setBasis] = useState<Basis | "">("");
  const [notice, setNotice] = useState(DEFAULT_NOTICE);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const valid = basis !== "" && NOTICE_PATTERN.test(notice);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid || busy) return;
    setBusy(true);
    setError(null);
    try {
      await client.recordConsent(caseId, { basis, purpose: DEFAULT_PURPOSE, notice_version: notice });
      setBasis("");
      onAdded();
    } catch (err: unknown) {
      setError(toApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="cn-form" onSubmit={(event) => void submit(event)} noValidate aria-label="Record consent">
      <ConsentFields idPrefix="cn" basis={basis} notice={notice} disabled={busy} onBasis={setBasis} onNotice={setNotice} />
      {error && <ErrorNotice error={error} />}
      <button type="submit" className="btn" disabled={!valid || busy}>Record consent</button>
    </form>
  );
}
