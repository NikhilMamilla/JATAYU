// Every error the UI can show: the API's catalogue codes (generated enum) plus two client-side codes.
// The Record type makes the TypeScript compiler fail if the API adds a code without a message here.
import type { ErrorCode } from "./api/types";

export type ClientErrorCode =
  | "E-NET-001" // the API could not be reached
  | "E-NET-002"; // the API answered with something that is not our error envelope / expected body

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
  "E-DEC-001":
    "The case changed after you opened it. The latest version has been loaded; review it again before deciding.",
  "E-DEC-002": "There is an open objection. Answer or resolve it before approving.",
  "E-DEC-003": "Only an officer or administrator can decide.",
  "E-DEC-004": "This decision was already submitted with different content.",
  "E-DEC-005": "This objection cannot be answered. Hard objections can only lead to reject or send back.",
  "E-DEC-006": "A hard policy rule failed or could not be checked. The case cannot be approved; reject or send it back.",
  "E-DEC-007": "An objection was answered on this case. Write a reason before approving.",
  "E-SYS-001": "Something went wrong on the server. Try again; if it repeats, report the request id.",
  "E-SYS-002": "The service is starting or unavailable. Try again shortly.",
  "E-NET-001": "The server cannot be reached. Check that the API is running.",
  "E-NET-002": "The server sent an unexpected answer.",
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
