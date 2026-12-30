// Upload screen (W3-RS-03): one PDF per upload into a document slot of a case, then the password prompt when the file is
// password-protected. The file goes to the upload API through the session's ApiClient. The STUB client
// (web/src/upload/uploadClient.ts) runs only with VITE_UPLOAD_BACKEND=stub, and the screen then says STUB. Officers and admins only (the router's rule); an analyst sees
// why there is no form. Nothing here logs, keeps or shows a password, file bytes or a file name.
import { type DragEvent, type ReactNode, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import type { CaseDetail, DocType, FinalisedView, RunStarted } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { CaseSteps } from "../components/CaseSteps";
import { BackLink } from "../components/BackLink";
import { ErrorNotice, NO_CASE, StatusChip } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { DOCUMENT_KINDS, isLoadedData, missingKinds, NO_APPLICATION, OPTIONAL_KINDS, REQUIRED_KINDS } from "../lib/documents";
import { useIdempotencyKey } from "../lib/idempotency";
import { Chip, Icon, Loader, Message } from "../ui";
import { UPLOAD_FROM } from "./CaseDetailPage";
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

export const SLOT_LABELS = Object.fromEntries(DOCUMENT_KINDS.map((k) => [k.type, k.name])) as Readonly<
  Record<Exclude<DocType, "UNKNOWN">, string>
>;
/** The order on the screen: the needed documents first. */
const SLOTS = [...REQUIRED_KINDS, ...OPTIONAL_KINDS].map((k) => k.type);

/** The next document type, after `current` in that order and wrapping round, that has not been uploaded in this visit:
 * first one that an approval needs, then an optional one. If every type is uploaded the current one stays. The officer can still choose any type by hand. */
export function nextSlot(
  current: Exclude<DocType, "UNKNOWN">,
  uploaded: ReadonlySet<DocType>,
): Exclude<DocType, "UNKNOWN"> {
  const start = SLOTS.indexOf(current);
  const missing = [...SLOTS.slice(start + 1), ...SLOTS.slice(0, start + 1)].filter((type) => !uploaded.has(type));
  return missing.find((type) => REQUIRED_KINDS.some((k) => k.type === type)) ?? missing[0] ?? current;
}

export const STUB_NOTE =
  "STUB: this screen uses an in-browser stand-in for the upload service. Nothing is stored or sent to the server, and " +
  "a password-protected file cannot be opened.";
/** What an upload does today (#374, #380, #381, PR-B). The worker reads a Udyam certificate, a KYC record, a credit bureau
 * report, a GSTR-3B return, a financial statement and a loan application, and a bank statement when whose account it is has been stated
 * here (R-HK-13). Every other type is stored and refused with E-ING-004 (no parser wired). Change this text when that
 * changes. */
export const API_NOTE =
  "Every file is checked and stored with this case. The agents read bank statements, GST returns (GSTR-3B), financial " +
  "statements, KYC, Udyam, bureau reports and loan applications. Income tax returns and GSTR-1 are stored but not read.";
export const ANALYST_NOTE = "Only officers and admins can upload documents. You can view this case.";

export type UploadState =
  | { kind: "idle" }
  | { kind: "busy"; step: string; progress: UploadProgress | null }
  | { kind: "password"; sessionId: string; wrong: number }
  | { kind: "opened"; view: FinalisedView } // a locked file, after the right password
  | { kind: "error"; error: ApiError };

/** The tries line under the password field. The server counts too and decides; this is the screen's own count. */
export function attemptsText(wrong: number): string {
  const left = Math.max(0, MAX_PASSWORD_ATTEMPTS - wrong);
  return `${left} ${left === 1 ? "try" : "tries"} left`;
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
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  // What the case already has. Read before the form is shown, so the ticks are right after a refresh too. When it cannot
  // be read the form still works and knows only this visit.
  const [unknown, setUnknown] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [here, setHere] = useState<ReadonlySet<DocType> | null>(null);
  useEffect(() => {
    let active = true;
    const ask = async () => {
      const [found, workflow] = await Promise.all([
        Promise.resolve(client.getCase?.(caseId)).catch((err: unknown) => {
          if (active && toApiError(err).code === "E-API-005") setUnknown(true);
          return undefined;
        }),
        Promise.resolve(client.getWorkflow?.(caseId)).catch(() => undefined),
      ]);
      if (!active) return;
      setDetail(found ?? null);
      setLoaded(isLoadedData(workflow?.documents ?? []));
      setHere(new Set((workflow?.documents ?? []).map((d) => d.doc_type as DocType)));
    };
    void ask();
    return () => {
      active = false;
    };
  }, [client, caseId]);
  const name = detail?.applicant_label ?? null;
  const closed = detail === null ? null : (closedText(detail.status) ?? (loaded ? LOADED_TEXT : null));

  if (unknown) {
    return (
      <section>
        <BackLink />
        <Message tone="note">{NO_CASE}</Message>
      </section>
    );
  }
  const title = `Upload documents for ${name ?? caseId}`;
  if (canUpload && here !== null && closed === null) {
    return (
      <section aria-labelledby="upload-title">
        <UploadForm caseId={caseId} client={target} runClient={runClient ?? client} here={here} title={title} status={detail?.status} />
        <p className={isStub ? "stub" : "muted upload-note"} role="note">{isStub ? STUB_NOTE : API_NOTE}</p>
      </section>
    );
  }
  return (
    <section aria-labelledby="upload-title">
      <CaseSteps now={stepOf(detail?.status)} to={`/cases/${encodeURIComponent(caseId)}`} back="Back to case" />
      <h1 id="upload-title" className="upload-title">{title}</h1>
      {!canUpload ? <p className="muted">{ANALYST_NOTE}</p> : here === null ? <Loader>Loading the documents…</Loader> : <Message tone="note">{closed}</Message>}
    </section>
  );
}

/** Which of the four steps a case that takes no documents is in. */
function stepOf(status: CaseDetail["status"] | undefined): 2 | 3 | 4 {
  if (status === undefined || UPLOAD_FROM.has(status)) return 2;
  return status === "QUEUED" || status === "RUNNING" ? 3 : 4;
}

/** Why nothing can be added now, or null when it can. The server starts a run from the same states. */
export function closedText(status: CaseDetail["status"]): string | null {
  if (UPLOAD_FROM.has(status)) return null;
  if (status === "APPROVED" || status === "REJECTED") return "This case is decided, so no document can be added.";
  if (status === "AWAITING_APPROVAL")
    return "The agents have finished and the case waits for a decision. To add documents, an officer sends it back first.";
  return "The agents are working on this case. Documents can be added when they have finished.";
}

const LOADED_TEXT =
  "This demo case was loaded as ready data, so the agents cannot read it again. Make a new case to see an analysis from files.";

const NOTHING: ReadonlySet<DocType> = new Set();

const sizeText = (bytes: number) => (bytes < 1_000_000 ? `${Math.max(1, Math.round(bytes / 1000))} KB` : `${(bytes / 1_000_000).toFixed(1)} MB`);

export function UploadForm({
  caseId,
  client,
  runClient,
  here = NOTHING,
  title,
  status,
}: {
  caseId: string;
  client: UploadClient;
  runClient?: RunClient;
  /** The kinds of document the case already has. */
  here?: ReadonlySet<DocType>;
  title: string;
  status?: CaseDetail["status"];
}) {
  const [slot, setSlot] = useState<Exclude<DocType, "UNKNOWN">>(() => SLOTS.find((s) => !here.has(s)) ?? "BANK_STATEMENT");
  const [file, setFile] = useState<File | null>(null);
  const [bank, setBank] = useState<BankSlotValues>(EMPTY_BANK_SLOT); // held in this form only: never in a URL, storage or log
  const [state, setState] = useState<UploadState>({ kind: "idle" });
  const [last, setLast] = useState<FinalisedView | null>(null); // what was uploaded a moment ago
  // what the case has: read from the server when the page opened, plus what this visit uploaded
  const [uploaded, setUploaded] = useState<ReadonlySet<DocType>>(here);
  const heading = useRef<HTMLHeadingElement>(null);
  useLayoutEffect(() => {
    if (last) heading.current?.focus(); // the Upload button is off now, so the next document gets the focus
  }, [last]);
  const busy = state.kind === "busy";
  const isBank = slot === "BANK_STATEMENT";
  const slotMissing = isBank && !slotIsComplete(bank);
  const slotRefused = state.kind === "error" && state.error.code === "E-API-002" && isBank;
  const kind = DOCUMENT_KINDS.find((k) => k.type === slot)!;

  /** The document is in the case: the form is empty again and the next missing document is open. */
  function finish(view: FinalisedView) {
    const all = new Set(uploaded).add(view.document.doc_type);
    setUploaded(all);
    setSlot(nextSlot(slot, all));
    setFile(null);
    setBank(EMPTY_BANK_SLOT);
    setLast(view);
  }

  async function start() {
    if (!file) return;
    setLast(null);
    setState({ kind: "busy", step: "Checking the file…", progress: null });
    try {
      const outcome = await runUpload(client, { caseId, slot, file, bankSlot: isBank ? toBankSlot(bank) : undefined }, (progress) =>
        setState({ kind: "busy", step: "Sending…", progress }),
      );
      if (outcome.kind === "done") {
        finish(outcome.view);
        setState({ kind: "idle" });
      } else setState({ kind: "password", sessionId: outcome.sessionId, wrong: 0 });
    } catch (err: unknown) {
      setState({ kind: "error", error: toApiError(err) });
    }
  }

  function choose(next: File | null | undefined) {
    if (!next) return;
    setFile(next);
    setLast(null);
    if (state.kind === "error") setState({ kind: "idle" });
  }

  function pick(next: typeof slot) {
    setSlot(next);
    setFile(null); // a file belongs to the document it was chosen for
    setLast(null);
    setState({ kind: "idle" });
  }

  const refused = state.kind === "error" && state.error.code === "E-UPL-009" ? state.error : null;
  if (state.kind === "password" || state.kind === "opened" || refused) {
    return (
      <>
        <div className="lock-head">
          <BackLink />
          <h1 id="upload-title">Upload documents</h1>
          <span className="case-id">{caseId}</span>
          {status && <StatusChip status={status} />}
        </div>
        <div className="lock">
          {state.kind === "password" ? (
            <PasswordPrompt
              client={client}
              sessionId={state.sessionId}
              name={SLOT_LABELS[slot]}
              wrong={state.wrong}
              onWrong={(wrong) => setState({ kind: "password", sessionId: state.sessionId, wrong })}
              onDone={(view) => {
                finish(view);
                setState({ kind: "opened", view });
              }}
              onError={(error) => setState({ kind: "error", error })}
              onOther={() => {
                setFile(null);
                setState({ kind: "idle" });
              }}
            />
          ) : (
            <section className="lock-card" aria-labelledby="lock-title">
              <h2 id="lock-title">{state.kind === "opened" ? "File opened" : "File refused"}</h2>
              <div className="lock-body">
                {state.kind === "opened" ? (
                  <>
                    <Chip tone="pass" icon="check">Opened</Chip>
                    <p role="status">{doneText(state.view)}</p>
                    <p>The file is stored as it came, still locked, so the agents cannot read it. Ask the borrower for a copy without a password too.</p>
                  </>
                ) : (
                  <>
                    <Chip tone="stop" icon="x">Not opened</Chip>
                    {refused && <ErrorNotice error={refused} />}
                    <p>Ask the borrower for the right password, then upload the file again.</p>
                  </>
                )}
                <div className="lock-actions">
                  <button
                    type="button"
                    className="btn-main"
                    autoFocus
                    onClick={() => {
                      setFile(null);
                      setLast(null);
                      setState({ kind: "idle" });
                    }}
                  >
                    {state.kind === "opened" ? "Upload another document" : "Upload it again"}
                  </button>
                </div>
              </div>
            </section>
          )}
          <section className="lock-card" aria-labelledby="lock-what">
            <h2 id="lock-what">What happens to the password</h2>
            <ol className="lock-body lock-steps">
              <li>It is used once, to open this file.</li>
              <li>It is not saved, and not written in any log.</li>
              <li>After {MAX_PASSWORD_ATTEMPTS} wrong tries the file is refused.</li>
            </ol>
          </section>
        </div>
      </>
    );
  }

  const why = slotMissing ? "Fill in the account details first." : file === null ? "Choose a PDF file first." : null;
  return (
    <>
      <CaseSteps now={2} to={`/cases/${encodeURIComponent(caseId)}`} back="Back to case" />
      <StartAnalysis caseId={caseId} client={runClient} title={title} uploaded={uploaded} sending={busy} />
      <div className="case-two upload-two">
        <Checklist uploaded={uploaded} current={slot} bankNeedsDetails={!slotIsComplete(bank)} onPick={pick} disabled={busy} />
        <form
          className="box upload-form"
          onSubmit={(event) => {
            event.preventDefault();
            void start();
          }}
        >
          {last && (
            <p className="ok upload-ok" role="status">
              <Icon name="check" /> {doneText(last)} {uploaded.has(slot) ? "Every document is here." : "The next one is open."}
            </p>
          )}
          <h2 ref={heading} tabIndex={-1}>{kind.name}</h2>
          <dl className="upload-facts">
            <div><dt>What it tells</dt><dd>{kind.tells}</dd></div>
            <div><dt>Without it</dt><dd>{kind.without}</dd></div>
            <div><dt>How it is read today</dt><dd>{kind.uploads}</dd></div>
          </dl>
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
          <DropBox file={file} disabled={busy} onFile={choose} />
          {state.kind === "error" && !slotRefused && (
            <div className="upload-error">
              <ErrorNotice error={state.error} />
              <p className="muted">Press Upload to try again: a new upload starts from the beginning.</p>
            </div>
          )}
          <div className="upload-actions">
            <button type="submit" className="btn-main" disabled={busy || file === null || slotMissing}>
              Upload
            </button>
            <span className="muted" aria-live="polite">
              {state.kind === "busy" ? `${state.step} ${progressText(state.progress)}` : why}
            </span>
          </div>
        </form>
      </div>
    </>
  );
}

/** One PDF, dropped or chosen. The name of the file is the borrower's, so the screen shows only its size. */
function DropBox({ file, disabled, onFile }: { file: File | null; disabled: boolean; onFile: (file: File | null | undefined) => void }) {
  const [over, setOver] = useState(false);
  const drag = (on: boolean) => (event: DragEvent) => {
    event.preventDefault(); // else the browser opens the PDF instead of this page
    setOver(on && !disabled);
  };
  return (
    <label
      className={`drop${file ? " drop-has" : ""}${over ? " drop-over" : ""}`}
      onDragOver={drag(true)}
      onDragLeave={drag(false)}
      onDrop={(event) => {
        drag(false)(event);
        if (!disabled) onFile(event.dataTransfer.files[0]);
      }}
    >
      <input
        id="file"
        className="sr-only"
        type="file"
        aria-label="PDF file"
        aria-describedby="file-help"
        accept=".pdf,application/pdf"
        disabled={disabled}
        onChange={(e) => onFile(e.target.files?.[0])}
        key={file ? "chosen" : "empty"}
      />
      <Icon name={file ? "file-text" : "upload"} size={28} />
      <strong>{file ? `A PDF is chosen (${sizeText(file.size)})` : "Drop the PDF here, or click to choose"}</strong>
      <span id="file-help">{file ? "Click to choose another file" : "One PDF for one document"}</span>
    </label>
  );
}

/** The head of the page: what is still missing, how many of the needed documents are here, and Start analysis. It queues
 * the run (the server refuses a state that cannot start, E-API-008) and goes to the agents at work. The run may start with
 * other documents missing; the case then cannot be approved. Without a loan application it stays off. It only starts the reading: a person makes every decision. */
export function StartAnalysis({ caseId, client, title, uploaded, sending = false }: { caseId: string; client?: RunClient; title: string; uploaded: ReadonlySet<DocType>; sending?: boolean }) {
  const navigate = useNavigate();
  const { key, reset } = useIdempotencyKey();
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const [error, setError] = useState<ApiError | null>(null);
  const missing = missingKinds(uploaded).map((k) => k.name);
  const here = REQUIRED_KINDS.length - missing.length;
  const bank = uploaded.has("BANK_STATEMENT");
  const application = uploaded.has("LOAN_APPLICATION");

  async function start() {
    if (!client || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      await client.startRun(caseId, key);
      reset();
      navigate(`/cases/${encodeURIComponent(caseId)}/steps?watch=1`); // live now, and played once when it has ended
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
      <div>
        <h1 id="upload-title" className="upload-title">{title}</h1>
        <p className="muted" id="start-help">
          {missing.length === 0
            ? "All needed documents are here. You can start the analysis. A person makes every decision."
            : here === 0
              ? `Add the ${REQUIRED_KINDS.length} needed documents. ${NO_APPLICATION}`
              : `Still missing: ${missing.join(", ")}. ${
                  !application
                    ? `${NO_APPLICATION}${bank ? "" : " Without the bank statement the agents stop at the first step."}`
                    : bank
                    ? `You can start now, but without ${missing.length === 1 ? "it" : "them"} the case cannot be approved.`
                    : "Without the bank statement the agents stop at the first step, so add it first."
                }`}
        </p>
      </div>
      <div className="start-go">
        <progress max={REQUIRED_KINDS.length} value={here} aria-label="Needed documents that are here" />
        <strong>{here} of {REQUIRED_KINDS.length}</strong>
        <button type="button" className={bank && application ? "btn-main" : undefined} aria-describedby="start-help" disabled={busy || sending || !client || !application} onClick={() => void start()}>
          Start analysis
        </button>
      </div>
      {error && <ErrorNotice error={error} />}
    </div>
  );
}

/** The documents of the case (guide page 18), and the way to choose one. It shows which kinds the case has, and whether a
 * bank statement still needs its account details. It never says a document was read or verified. */
export function Checklist({
  uploaded,
  current,
  bankNeedsDetails,
  onPick,
  disabled,
}: {
  uploaded: ReadonlySet<DocType>;
  current: Exclude<DocType, "UNKNOWN">;
  bankNeedsDetails: boolean;
  onPick: (slot: Exclude<DocType, "UNKNOWN">) => void;
  disabled: boolean;
}) {
  const group = (name: string, kinds: typeof REQUIRED_KINDS) => (
    <>
      <div className="checklist-group">
        <strong>{name}</strong> <span>{kinds.filter((k) => uploaded.has(k.type)).length} of {kinds.length}</span>
      </div>
      <ul aria-label={name}>
        {kinds.map((k) => (
          <li key={k.type}>
            <button type="button" id={`slot-${k.type}`} aria-current={k.type === current || undefined} disabled={disabled} onClick={() => onPick(k.type)}>
              <span className="checklist-name">{k.name}</span>
              <span className="checklist-status">
                {uploaded.has(k.type) ? (
                  <Chip tone="pass" icon="check">Uploaded</Chip>
                ) : k.type === "BANK_STATEMENT" && k.type === current && bankNeedsDetails ? (
                  <Chip tone="warn">Add details</Chip>
                ) : (
                  <Chip>Not uploaded</Chip>
                )}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
  return (
    <div className="checklist" role="group" aria-label="Documents for this case">
      {group("Needed", REQUIRED_KINDS)}
      {group("Optional", OPTIONAL_KINDS)}
    </div>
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
      <legend className="sr-only">Account details</legend>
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
      </div>
      <p id="bank-holder-hint" className="error">{hint("holder")}</p>
      <p id="bank-ifsc-hint" className="error">{hint("bank_ifsc")}</p>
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
  name = "Document",
  wrong,
  onWrong,
  onDone,
  onError,
  onOther,
}: {
  client: UploadClient;
  sessionId: string;
  /** Which document it is. The name of the file is never shown. */
  name?: string;
  wrong: number;
  onWrong: (wrong: number) => void;
  onDone: (view: FinalisedView) => void;
  onError: (error: ApiError) => void;
  onOther?: () => void;
}) {
  const [value, setValue] = useState("");
  const [shown, setShown] = useState(false);
  const [sending, setSending] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  useLayoutEffect(() => field.current?.focus(), [wrong]);

  async function submit() {
    const password = value;
    setValue(""); // the field is cleared at once; the value lives only in this call
    setShown(false);
    setSending(true);
    try {
      onDone(await client.submitPassword(sessionId, password));
    } catch (err: unknown) {
      const error = toApiError(err);
      if (error.code === "E-UPL-003") onWrong(wrong + 1);
      else onError(error); // E-UPL-009 (tries used up) and anything else end the prompt
    } finally {
      setSending(false);
    }
  }

  return (
    <form
      className="lock-card"
      aria-labelledby="lock-title"
      onSubmit={(event) => {
        event.preventDefault();
        if (value !== "" && !sending) void submit();
      }}
    >
      <h2 id="lock-title">This PDF has a password</h2>
      <div className="lock-body">
        <p className="lock-file"><Chip icon="lock">PDF, locked</Chip> <strong>{name}</strong></p>
        <p>Enter the password the borrower gave for this file.</p>
        <div className="lock-row">
          <input
            ref={field}
            type={shown ? "text" : "password"}
            aria-label="Password"
            aria-describedby="lock-tries"
            placeholder="Password"
            autoComplete="off"
            spellCheck={false}
            value={value}
            disabled={sending}
            onChange={(e) => setValue(e.target.value)}
          />
          <button type="button" aria-label={shown ? "Hide the typed text" : "Show the typed text"} onClick={() => setShown(!shown)}>{shown ? "Hide" : "Show"}</button>
        </div>
        <p className="lock-bad" role="alert">
          {wrong > 0 && <span>That password did not open the file. Check it with the borrower.</span>}
        </p>
        <p className="lock-tries" id="lock-tries">
          {Array.from({ length: MAX_PASSWORD_ATTEMPTS }, (_, i) => <i key={i} className={i < wrong ? "used" : undefined} />)}
          <span>{attemptsText(wrong)}</span>
        </p>
        <div className="lock-actions">
          <button type="submit" className="btn-main" disabled={sending || value === ""}>
            {sending ? "Opening…" : "Open the file"}
          </button>
          {onOther && <button type="button" disabled={sending} onClick={onOther}>Choose another file</button>}
        </div>
      </div>
    </form>
  );
}

/** "Uploaded: KYC record, 2 pages. DOC-1", and whether the case had this file already. */
function doneText({ document, duplicate }: FinalisedView): ReactNode {
  const name = document.doc_type === "UNKNOWN" ? "Document" : SLOT_LABELS[document.doc_type];
  return (
    <>
      Uploaded: {name}, {document.page_count} {document.page_count === 1 ? "page" : "pages"}. <code>{document.doc_id}</code>
      {duplicate && " This file was already uploaded to this case; the existing document is kept."}
    </>
  );
}
