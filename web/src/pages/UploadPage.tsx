// Upload screen (W3-RS-03): one PDF per upload into a document slot of a case, then the password prompt when the file is
// password-protected. The file goes to the upload API through the session's ApiClient. The STUB client
// (web/src/upload/uploadClient.ts) runs only with VITE_UPLOAD_BACKEND=stub, and the screen then says STUB. Officers and admins only (the router's rule); an analyst sees
// why there is no form. Nothing here logs, keeps or shows a password, file bytes or a file name.
import { type ReactNode, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import type { DocType, FinalisedView, RunStarted } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { useIdempotencyKey } from "../lib/idempotency";
import { Chip } from "../ui";
import {
  ACCOUNT_TYPE_LABELS,
  BANK_ACCOUNT_TYPES,
  BANK_ROLES,
  type BankSlotValues,
  EMPTY_BANK_SLOT,
  ROLE_LABELS,
  slotIsComplete,
  slotProblems,
  toBankSlot,
} from "../upload/bankSlot";
import {
  MAX_PASSWORD_ATTEMPTS,
  StubUploadClient,
  UPLOAD_BACKEND,
  type UploadClient,
  type UploadProgress,
  runUpload,
} from "../upload/uploadClient";

export const SLOT_LABELS: Readonly<Record<Exclude<DocType, "UNKNOWN">, string>> = {
  BANK_STATEMENT: "Bank statement",
  GST_RETURN_1: "GST return (GSTR-1)",
  GST_RETURN_3B: "GST return (GSTR-3B)",
  ITR: "Income tax return",
  FINANCIAL_STATEMENTS: "Financial statements",
  KYC: "KYC record",
  UDYAM: "Udyam certificate",
  BUREAU_REPORT: "Credit bureau report",
  LOAN_APPLICATION: "Loan application",
};
const SLOTS = Object.keys(SLOT_LABELS) as Exclude<DocType, "UNKNOWN">[];

/** The next document type, after `current` in list order and wrapping round, that has not been uploaded in this visit.
 * If every type is uploaded the current one stays. The officer can still choose any type by hand. */
export function nextSlot(
  current: Exclude<DocType, "UNKNOWN">,
  uploaded: ReadonlySet<DocType>,
): Exclude<DocType, "UNKNOWN"> {
  const start = SLOTS.indexOf(current);
  for (let step = 1; step <= SLOTS.length; step += 1) {
    const candidate = SLOTS[(start + step) % SLOTS.length] as Exclude<DocType, "UNKNOWN">;
    if (!uploaded.has(candidate)) return candidate;
  }
  return current;
}

export const STUB_NOTE =
  "STUB: this screen uses an in-browser stand-in for the upload service. Nothing is stored or sent to the server, and " +
  "a password-protected file cannot be opened.";
/** What an upload does today (#374, #380, #381, PR-B). The worker reads a Udyam certificate, a KYC record, a credit bureau
 * report, a financial statement and a loan application, and a bank statement when whose account it is has been stated
 * here (R-HK-13). Every other type is stored and refused with E-ING-004 (no parser wired). Change this text when that
 * changes. */
export const API_NOTE =
  "The file is checked and stored with this case. Udyam certificates, KYC records, credit bureau reports, financial " +
  "statements and loan applications are read by the analysis. A bank statement is read when you state its account " +
  "details here. Other documents are stored but not read yet.";
export const ANALYST_NOTE = "Only officers and admins can upload documents. You can view this case.";

export type UploadState =
  | { kind: "idle" }
  | { kind: "busy"; step: string; progress: UploadProgress | null }
  | { kind: "password"; sessionId: string; wrong: number }
  | { kind: "done"; view: FinalisedView }
  | { kind: "error"; error: ApiError };

/** The attempt line under the password field. The server counts too and decides; this is the screen's own count. */
export function attemptsText(wrong: number): string {
  const left = Math.max(0, MAX_PASSWORD_ATTEMPTS - wrong);
  return `Wrong passwords so far: ${wrong} of ${MAX_PASSWORD_ATTEMPTS}. ${left} ${left === 1 ? "attempt" : "attempts"} left.`;
}

export function progressText(progress: UploadProgress | null): string {
  return progress === null ? "" : `Sent part ${progress.sent} of ${progress.total}.`;
}

const STUB_CLIENT = new StubUploadClient(); // one per page load, so a password prompt survives a re-render

/** What Start analysis needs from the API client (a test passes a fake). */
export interface RunClient {
  startRun(caseId: string, idempotencyKey: string): Promise<RunStarted>;
}

export function UploadPage({ uploadClient, runClient }: { uploadClient?: UploadClient; runClient?: RunClient }) {
  const { caseId = "" } = useParams();
  const { client, session } = useAuth();
  const target = useMemo<UploadClient>(
    () => uploadClient ?? (UPLOAD_BACKEND === "api" ? client : STUB_CLIENT),
    [uploadClient, client],
  );
  const isStub = target instanceof StubUploadClient;
  const canUpload = session?.user.role === "officer" || session?.user.role === "admin";

  return (
    <section aria-labelledby="upload-title">
      <p>
        <Link to={`/cases/${encodeURIComponent(caseId)}`}>← Back to {caseId}</Link>
      </p>
      <h1 id="upload-title">Upload documents for {caseId}</h1>
      <div className={isStub ? "stub" : "muted"} role="note">
        {isStub ? STUB_NOTE : API_NOTE}
      </div>
      {canUpload ? <UploadForm caseId={caseId} client={target} runClient={runClient ?? client} /> : <p className="muted">{ANALYST_NOTE}</p>}
    </section>
  );
}

export function UploadForm({ caseId, client, runClient }: { caseId: string; client: UploadClient; runClient?: RunClient }) {
  const [slot, setSlot] = useState<Exclude<DocType, "UNKNOWN">>("BANK_STATEMENT");
  const [file, setFile] = useState<File | null>(null);
  const [bank, setBank] = useState<BankSlotValues>(EMPTY_BANK_SLOT); // held in this form only: never in a URL, storage or log
  const [state, setState] = useState<UploadState>({ kind: "idle" });
  // what this visit uploaded: the only thing the checklist knows (nothing is read back from the server)
  const [uploaded, setUploaded] = useState<ReadonlySet<DocType>>(new Set());
  const busy = state.kind === "busy";
  const isBank = slot === "BANK_STATEMENT";
  const slotMissing = isBank && !slotIsComplete(bank);
  const slotRefused = state.kind === "error" && state.error.code === "E-API-002" && isBank;

  function finish(view: FinalisedView) {
    setUploaded((before) => new Set(before).add(view.document.doc_type));
    setState({ kind: "done", view });
  }

  async function start() {
    if (!file) return;
    setState({ kind: "busy", step: "Checking the file…", progress: null });
    try {
      const outcome = await runUpload(client, { caseId, slot, file, bankSlot: isBank ? toBankSlot(bank) : undefined }, (progress) =>
        setState({ kind: "busy", step: "Sending…", progress }),
      );
      if (outcome.kind === "done") finish(outcome.view);
      else setState({ kind: "password", sessionId: outcome.sessionId, wrong: 0 });
    } catch (err: unknown) {
      setState({ kind: "error", error: toApiError(err) });
    }
  }

  function reset() {
    setFile(null);
    setBank(EMPTY_BANK_SLOT);
    setSlot((current) => nextSlot(current, uploaded)); // the officer does not pick the next type each time
    setState({ kind: "idle" });
  }

  const why = slotMissing ? "Fill in the account details first." : file === null ? "Choose a PDF file first." : null;
  let content;
  // One Start analysis button on the page, always where the officer is looking: in the Uploaded box beside Upload another
  // document right after an upload, and at the top of the form column once the form is open again.
  const analysis = (extra?: ReactNode) =>
    uploaded.size > 0 && runClient ? <StartAnalysis caseId={caseId} client={runClient} extra={extra} /> : null;
  if (state.kind === "done") content = <UploadDone view={state.view} onAnother={reset} analysis={analysis} />;
  else if (state.kind === "password") {
    content = (
      <PasswordPrompt
        client={client}
        sessionId={state.sessionId}
        wrong={state.wrong}
        onWrong={(wrong) => setState({ kind: "password", sessionId: state.sessionId, wrong })}
        onDone={finish}
        onError={(error) => setState({ kind: "error", error })}
      />
    );
  } else {
    content = (
      <form
        className="box upload-form"
        onSubmit={(event) => {
          event.preventDefault();
          void start();
        }}
      >
        <div className="upload-head">
          <h2 className="box-title">{SLOT_LABELS[slot]}</h2>
          <div className="field">
            <label htmlFor="slot">Document</label>
            <select id="slot" value={slot} disabled={busy} onChange={(e) => setSlot(e.target.value as typeof slot)}>
              {SLOTS.map((value) => (
                <option key={value} value={value}>
                  {SLOT_LABELS[value]}
                </option>
              ))}
            </select>
          </div>
        </div>
        {isBank && (
          <BankSlotFields
            values={bank}
            onChange={(values) => {
              setBank(values);
              if (state.kind === "error") setState({ kind: "idle" });
            }}
            disabled={busy}
            refused={slotRefused}
          />
        )}
        <div className="field">
          <label htmlFor="file">PDF file</label>
          <input
            id="file"
            type="file"
            accept=".pdf,application/pdf"
            disabled={busy}
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              if (state.kind === "error") setState({ kind: "idle" });
            }}
          />
        </div>
        <div className="upload-actions">
          <button
            type="submit"
            className={uploaded.size > 0 ? undefined : "btn-main"}
            disabled={busy || file === null || slotMissing}
          >
            Upload
          </button>
          {why && !busy && <span className="field-help">{why}</span>}
        </div>
        {state.kind === "busy" && (
          <p aria-live="polite">
            {state.step} {progressText(state.progress)}
          </p>
        )}
        {state.kind === "error" && !slotRefused && (
          <>
            <ErrorNotice error={state.error} />
            <p className="muted">Press Upload to try again: a new upload starts from the beginning.</p>
          </>
        )}
      </form>
    );
  }

  return (
    <div className="upload-layout">
      <div className="upload-side">
        <Checklist uploaded={uploaded} current={slot} bankNeedsDetails={!slotIsComplete(bank)} />
      </div>
      <div className="upload-main">
        {state.kind !== "done" && analysis()}
        {content}
      </div>
    </div>
  );
}

/** Start analysis: shown only once a document was uploaded in this visit. It queues the run (the server refuses a state
 * that cannot start, E-API-008) and goes to the case page. It only starts the reading: a person makes every decision. */
export function StartAnalysis({ caseId, client, extra }: { caseId: string; client: RunClient; extra?: ReactNode }) {
  const navigate = useNavigate();
  const { key, reset } = useIdempotencyKey();
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function start() {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      await client.startRun(caseId, key);
      reset();
      navigate(`/cases/${encodeURIComponent(caseId)}`);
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
    <div className="start-analysis">
      <div className="actions">
        <button type="button" className="btn-main" disabled={busy} onClick={() => void start()}>
          Start analysis
        </button>
        {extra}
      </div>
      <p className="muted">Starting the analysis reads the documents uploaded for this case. A person makes every decision.</p>
      {error && <ErrorNotice error={error} />}
    </div>
  );
}

/** The document checklist (guide page 18). It shows only what this screen knows: the files uploaded in this visit, and
 * whether a bank statement still needs its account details. It never says a document was read or verified. */
export function Checklist({
  uploaded,
  current,
  bankNeedsDetails,
}: {
  uploaded: ReadonlySet<DocType>;
  current: Exclude<DocType, "UNKNOWN">;
  bankNeedsDetails: boolean;
}) {
  return (
    <ul className="checklist" aria-label="Documents for this case">
      {SLOTS.map((value) => {
        const done = uploaded.has(value);
        const needs = !done && value === "BANK_STATEMENT" && bankNeedsDetails;
        return (
          <li key={value} className={value === current ? "checklist-current" : undefined}>
            <span className="checklist-name">{SLOT_LABELS[value]}</span>
            <span className="checklist-status">
              {done ? (
                <Chip tone="pass" icon="check">
                  Uploaded
                </Chip>
              ) : needs ? (
                <Chip tone="warn" icon="triangle-alert">
                  Needs account details
                </Chip>
              ) : (
                <Chip icon="circle">Not uploaded</Chip>
              )}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** The four things the officer states about a bank statement (R-HK-13). Nothing is chosen at the start: a wrong default
 * would silently decide whose account a statement is. */
export function BankSlotFields({
  values,
  onChange,
  disabled,
  refused,
}: {
  values: BankSlotValues;
  onChange: (values: BankSlotValues) => void;
  disabled: boolean;
  refused: boolean;
}) {
  const problems = slotProblems(values);
  const set = (key: keyof BankSlotValues, value: string) => onChange({ ...values, [key]: value });
  // a field is called wrong only once something is typed in it; an empty one is explained by the disabled button
  const invalid = (key: keyof BankSlotValues) => values[key] !== "" && problems[key] !== null;
  const hint = (key: keyof BankSlotValues) => (invalid(key) ? problems[key] : null);
  return (
    <fieldset className="bank-fields" disabled={disabled}>
      <legend>Account details</legend>
      <div className="field">
        <label htmlFor="bank-role">Whose account</label>
        <select id="bank-role" value={values.role} onChange={(e) => set("role", e.target.value)}>
          <option value="">Choose…</option>
          {BANK_ROLES.map((value) => (
            <option key={value} value={value}>
              {ROLE_LABELS[value]}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor="bank-account-type">Account type</label>
        <select
          id="bank-account-type"
          value={values.account_type}
          onChange={(e) => set("account_type", e.target.value)}
        >
          <option value="">Choose…</option>
          {BANK_ACCOUNT_TYPES.map((value) => (
            <option key={value} value={value}>
              {ACCOUNT_TYPE_LABELS[value]}
            </option>
          ))}
        </select>
      </div>
      <div className={invalid("holder") ? "field field-invalid" : "field"}>
        <label htmlFor="bank-holder">Account holder</label>
        <input
          id="bank-holder"
          type="text"
          autoComplete="off"
          value={values.holder}
          aria-invalid={invalid("holder")}
          aria-describedby="bank-holder-hint"
          onChange={(e) => set("holder", e.target.value)}
        />
        <span id="bank-holder-hint" className="error">
          {hint("holder")}
        </span>
      </div>
      <div className={invalid("bank_ifsc") ? "field field-invalid" : "field"}>
        <label htmlFor="bank-ifsc">Bank IFSC</label>
        <input
          id="bank-ifsc"
          type="text"
          autoComplete="off"
          value={values.bank_ifsc}
          aria-invalid={invalid("bank_ifsc")}
          aria-describedby="bank-ifsc-hint"
          onChange={(e) => set("bank_ifsc", e.target.value.toUpperCase())}
        />
        <span id="bank-ifsc-hint" className="error">
          {hint("bank_ifsc")}
        </span>
      </div>
      {refused && (
        <p className="error bank-refused" role="alert">
          The account details were not accepted. Check each field and press Upload again.
        </p>
      )}
    </fieldset>
  );
}

export function PasswordPrompt({
  client,
  sessionId,
  wrong,
  onWrong,
  onDone,
  onError,
}: {
  client: UploadClient;
  sessionId: string;
  wrong: number;
  onWrong: (wrong: number) => void;
  onDone: (view: FinalisedView) => void;
  onError: (error: ApiError) => void;
}) {
  const [value, setValue] = useState("");
  const [sending, setSending] = useState(false);

  async function submit() {
    const password = value;
    setValue(""); // the field is cleared at once; the value lives only in this call
    setSending(true);
    try {
      onDone(await client.submitPassword(sessionId, password));
    } catch (err: unknown) {
      const error = toApiError(err);
      if (error.code === "E-UPL-003") onWrong(wrong + 1);
      else onError(error); // E-UPL-009 (attempts used up) and anything else end the prompt
    } finally {
      setSending(false);
    }
  }

  return (
    <form
      className="box upload-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (value !== "" && !sending) void submit();
      }}
    >
      <h2 className="box-title">This PDF is password-protected</h2>
      <p>Enter the password the borrower gave for this file. It is used once to open the file and is not stored.</p>
      {wrong > 0 && (
        <p className="error" role="alert">
          The password was not accepted.
        </p>
      )}
      <div className="field">
        <label htmlFor="pdf-password">Password</label>
        <input
          id="pdf-password"
          type="password"
          autoComplete="off"
          value={value}
          disabled={sending}
          onChange={(e) => setValue(e.target.value)}
        />
      </div>
      <p className="muted">{attemptsText(wrong)}</p>
      <button type="submit" className="btn-main" disabled={sending || value === ""}>
        Open the file
      </button>
    </form>
  );
}

export function UploadDone({
  view,
  onAnother,
  analysis,
}: {
  view: FinalisedView;
  onAnother: () => void;
  analysis: (extra?: ReactNode) => ReactNode;
}) {
  const { document } = view;
  const slot = document.doc_type === "UNKNOWN" ? "Document" : SLOT_LABELS[document.doc_type];
  const another = (
    <button type="button" onClick={onAnother}>
      Upload another document
    </button>
  );
  const withAnalysis = analysis(another);
  return (
    <div className="ok" role="status">
      <p>
        Uploaded: {slot} · {document.page_count} {document.page_count === 1 ? "page" : "pages"} · document{" "}
        <code>{document.doc_id}</code>
      </p>
      {view.duplicate && <p>This file was already uploaded to this case; the existing document is kept.</p>}
      {withAnalysis ?? another}
    </div>
  );
}
