// Every error the UI can show: the API's catalogue codes (generated enum) plus two client-side codes.
// The Record type makes the TypeScript compiler fail if the API adds a code without a message here.
import type { ErrorCode } from "./api/types";

export type ClientErrorCode =
  | "E-NET-001" // the API could not be reached
  | "E-NET-002" // the API answered with something that is not our error envelope / expected body
  | "E-NET-003"; // the API did not answer within the client's time limit (no screen waits forever)

export type AnyErrorCode = ErrorCode | ClientErrorCode;

export const ERROR_MESSAGES: Record<AnyErrorCode, string> = {
  "E-AUTH-001": "The username or password is not correct.",
  "E-AUTH-002": "Your session has expired. Please sign in again.",
  "E-AUTH-003": "Your role does not allow this action.",
  "E-AUTH-004": "Please sign in to continue.",
  "E-AUTH-005": "Too many failed sign-in attempts. Wait 15 minutes and try again.",
  "E-AUTH-006": "This account has been disabled. Contact an administrator.",
  "E-API-001": "The request is too large.",
  "E-API-002": "Some of the entered information is not valid.",
  "E-API-003": "This request was already sent with different content. Reload and try again.",
  "E-API-004": "Too many requests. Please wait and try again.",
  "E-API-005": "This item was not found.",
  "E-API-006": "This action is not available here.",
  "E-API-007": "The request was missing its safety key. Reload and try again.",
  "E-API-008": "This action is not possible in the case's current state.",
  "E-API-009": "This username is already taken. Choose another one.",
  "E-DEC-001":
    "The case changed after you opened it. The latest version has been loaded; review it again before deciding.",
  "E-DEC-002": "There is an open objection. Answer or resolve it before approving.",
  "E-DEC-003": "Only an officer or administrator can decide.",
  "E-DEC-004": "This decision was already submitted with different content.",
  "E-DEC-005": "This objection cannot be answered. Hard objections can only lead to reject or send back.",
  "E-DEC-006": "A hard policy rule failed or could not be checked. The case cannot be approved; reject or send it back.",
  "E-DEC-007": "An objection was answered on this case. Write a reason before approving.",
  "E-DEC-008": "The officer who opened this case cannot approve it. Another officer must approve it.",
  "E-SYS-001": "Something went wrong on the server. Try again; if it repeats, report the request id.",
  "E-SYS-002": "The service is starting or unavailable. Try again shortly.",
  "E-SYS-003": "Stored data for this case could not be read under the current schema. Report the request id.",
  // Upload (E-UPL) and document-processing (E-ING) codes, contracts 0.2.3. Wording reviewed 4 Dec against CCR-001
  // and docs/architecture/ingestion/ingestion.md. E-ING codes never come back as an HTTP error; the UI shows them
  // for a document whose status carries the code.
  "E-UPL-001": "This upload was not found or has expired. Start the upload again.",
  "E-UPL-002": "This file is not a PDF. Upload the document as a PDF.",
  "E-UPL-003": "This PDF is password-protected and the password is missing or wrong.",
  "E-UPL-004": "This file is damaged and could not be read. Upload a fresh copy.",
  "E-UPL-005": "This file is too large.",
  "E-UPL-006": "This file is not the same as the one that was sent. Upload it again.",
  "E-UPL-007": "This file is empty.",
  "E-UPL-008": "Part of this upload was sent twice with different content. Start the upload again.",
  "E-UPL-009": "Too many wrong passwords for this file. Wait and try again later.",
  "E-UPL-010": "This file's short id matches another file in this case. Re-save the file and upload it again.",
  "E-ING-001": "Reading this document took too long and was stopped.",
  "E-ING-002": "Reading this document needed too much memory and was stopped.",
  "E-ING-003": "Reading this document failed unexpectedly.",
  "E-ING-004": "The layout of this document was not recognised.",
  "E-ING-005": "This file has a structure that could not be read safely.",
  "E-ING-006": "This document has too many rows or statements to read.",
  "E-ING-007": "This document is not in Indian rupees, which is not supported.",
  "E-ING-008": "Some amounts in this document are ambiguous and were not read.",
  "E-ING-009": "Some figures in this document contradict each other.",
  "E-ING-010": "Some fields in this document are not valid.",
  "E-ING-011": "Some text in this document could not be read.",
  "E-ING-012": "This document's account does not match one already recorded.",
  // Language model (E-LLM) and lending policy (E-POL) codes, contracts 0.2.4. Never an HTTP error today: a failed
  // run or a bad policy file carries them.
  "E-LLM-001": "The language model service could not be reached. Try again shortly.",
  "E-LLM-002": "The language model service did not answer in time. Try again shortly.",
  "E-LLM-003": "The configured language model is not installed. Contact an administrator.",
  "E-LLM-004": "The language model's answer was not in the expected format and was not used.",
  "E-LLM-005": "This step went over its language model token budget.",
  "E-LLM-006": "The language model returned an empty answer.",
  "E-LLM-007": "The input is too long for the language model.",
  "E-LLM-008": "The prompt for the language model is not valid. Contact an administrator.",
  "E-POL-001": "The lending policy file is not valid. Contact an administrator.",
  "E-POL-002": "The lending policy file uses a rule id twice. Contact an administrator.",
  "E-POL-003": "A lending policy rule refers to a fact the system does not know. Contact an administrator.",
  "E-POL-004": "A lending policy rule has a threshold range that no value can meet. Contact an administrator.",
  "E-POL-005": "A lending policy rule uses an operator that does not fit its value type. Contact an administrator.",
  "E-POL-006": "A hard lending policy rule must fail when its fact is unknown. Contact an administrator.",
  "E-POL-007": "The lending policy file is over a size or rule-count limit. Contact an administrator.",
  "E-POL-008": "A lending policy rule names an unknown section. Contact an administrator.",
  "E-NET-001": "The server cannot be reached. Check that the API is running.",
  "E-NET-002": "The server sent an unexpected answer.",
  "E-NET-003": "The server did not answer in time. Try again; the same request will be sent.",
};

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly retryable: boolean;
  readonly requestId: string | null;
  readonly details: Readonly<Record<string, string>>;

  constructor(
    code: string,
    status: number,
    retryable: boolean,
    requestId: string | null,
    details: Record<string, string> = {},
  ) {
    super(code);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.retryable = retryable;
    this.requestId = requestId;
    this.details = details;
  }
}

export function isKnownCode(code: string): code is AnyErrorCode {
  return Object.prototype.hasOwnProperty.call(ERROR_MESSAGES, code);
}

/** The text shown to the officer. Unknown codes get a safe generic message (and still show the code). */
export function friendlyMessage(code: string): string {
  return isKnownCode(code) ? ERROR_MESSAGES[code] : "Something unexpected happened.";
}

export function toApiError(error: unknown): ApiError {
  return error instanceof ApiError ? error : new ApiError("E-NET-002", 0, false, null);
}
