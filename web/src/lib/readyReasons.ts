// Ready sentences for the reason box of a decision. A click only fills the box; the officer can change every word. An
// Approve sentence is offered only when the packet on the screen shows that it is true.
import type { ObjectionView, ReviewPacket } from "../api/types";

type Reason = readonly [short: string, sentence: string];
export interface ReasonGroup {
  label: string;
  reasons: readonly Reason[];
}

const REJECT: readonly Reason[] = [
  ["Income too low", "Income does not cover the monthly payment."],
  ["Money circle", "Money moved in a circle between related accounts."],
  ["Papers differ", "The papers do not match each other."],
  ["Rule not passed", "A hard policy rule did not pass."],
  ["Bounces", "Too many returned payments in the account."],
];
const SEND_BACK: readonly Reason[] = [
  ["Paper missing", "A required document is missing."],
  ["Unclear copy", "Need a fresh, clear copy of a document."],
  ["Large deposits", "Need proof for large or unusual deposits."],
  ["Related companies", "Need details of related companies."],
];

const SERIOUS = new Set(["HIGH", "CRITICAL"]);
/** Any sign that a paper does not fit another one, or was changed. */
const DOUBT = /MISMATCH|CONTRADICTION|BALANCE_BREAK|TAMPER|HIDDEN_TEXT|SCAN_SIGNAL|INJECTION|ACTIVE_CONTENT|KYC_IDENTITY|DUPLICATE/;
/** The first number of a server text such as "1.4431" or ">= 1.25"; NaN when it has none. */
const number = (text: string) => Number(/\d+(\.\d+)?/.exec(text)?.[0]);

export function readyReasons(packet: ReviewPacket, objections: readonly ObjectionView[], canApprove: boolean): ReasonGroup[] {
  const rule = (id: string) => packet.policy_results.find((r) => r.rule_id === id);
  const passed = (id: string) => rule(id)?.outcome === "PASS";
  const cover = rule("POL-DSCR-001");
  const signs = packet.findings && [...packet.findings, ...objections];
  const approve: Reason[] = [];
  if (canApprove && passed("POL-DSCR-001")) approve.push(["Rules and income", "All hard rules passed and income covers the payment."]);
  if (canApprove && !packet.two_papers && passed("POL-KYC-001") && passed("POL-REC-001") && signs && !signs.some((s) => SERIOUS.has(s.severity) || DOUBT.test(s.code)))
    approve.push(["Papers match", "The papers match and no serious flag was found."]);
  if (canApprove && objections.some((o) => o.answer_text) && objections.every((o) => o.status !== "OPEN"))
    approve.push(["Points answered", "Open points were checked and answered with proof."]);
  if (canApprove && cover?.outcome === "PASS" && number(cover.observed_text) > number(cover.threshold_text))
    approve.push(["Cover is enough", "Cover after this loan is above the minimum."]);
  return [
    ...(approve.length > 0 ? [{ label: "Approve", reasons: approve }] : []),
    { label: "Reject", reasons: REJECT },
    { label: "Send back", reasons: SEND_BACK },
  ];
}
