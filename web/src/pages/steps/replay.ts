// "The agents at work": the finished run told again, one beat at a time. Nothing is made up here. The order is the fixed
// order of the code (orchestrator/graph.py), the results are the stored results, the messages are the stored messages.
import type { CaseDetail, ReviewPacket, WorkflowView } from "../../api/types";
import { hardStopClause } from "../../lib/ruleOutcome";
import { officerTitle } from "./brief";
import { NAMES, type Step, type Tone } from "./story";

export type Message = WorkflowView["messages"][number];

export type Beat = { ms: number; say: string; rule: string } & (
  | { kind: "job" | "work"; agent: string }
  | { kind: "done"; agent: string; result: string; tone: Tone }
  | { kind: "message"; message: Message }
);

export const ORDER = Object.keys(NAMES);
const nameOf = (id: string) => NAMES[id] ?? id;
const isRequest = (m: Message) => m.kind === "REQUEST_RECHECK" || m.kind === "OBJECTION";

/** Each question with its stored answer; a message that got none stands alone. */
export function talksOf(messages: readonly Message[]): [Message, Message | null][] {
  const answers = new Set<Message>();
  const reply = (m: Message, i: number) => {
    const found = messages.slice(i + 1).find(
      (a) => !answers.has(a) && (a.code === `${m.code}_ANSWER` || (isRequest(m) && a.kind === "ANSWER" && a.frm === m.to && a.to === m.frm)),
    );
    if (found) answers.add(found);
    return found ?? null;
  };
  const talks = messages.map((m, i): [Message, Message | null] => (answers.has(m) ? [m, null] : [m, reply(m, i)]));
  return talks.filter(([m]) => !answers.has(m));
}

function verb(m: Message): string {
  return m.kind === "ANSWER" ? "answers" : isRequest(m) ? "asks" : "tells";
}
/** "Fraud asks Cash flow". */
export function saidBy(m: Message): string {
  return `${nameOf(m.frm)} ${verb(m)} ${nameOf(m.to)}`;
}

export function buildBeats(workflow: WorkflowView, steps: readonly Step[]): Beat[] {
  const beats: Beat[] = [];
  const known = workflow.messages.filter((m) => m.frm in NAMES && m.to in NAMES);
  const talks = talksOf(known);
  const replies = new Map(talks.filter(([m, a]) => isRequest(m) && a).map(([m, a]) => [m, a as Message]));
  const answered = new Set(replies.values());
  const step = (id: string) => steps.find((s) => s.id === id);
  const job = (agent: string, rule: string) => beats.push({ kind: "job", agent, ms: 900, say: `Next job: ${nameOf(agent)}`, rule });
  const work = (agent: string) => beats.push({ kind: "work", agent, ms: 1100, say: `${nameOf(agent)} is working`, rule: "waiting for its result" });
  const done = (agent: string, result = step(agent)?.result ?? "Finished", tone: Tone = step(agent)?.tone ?? "plain") =>
    beats.push({ kind: "done", agent, result, tone, ms: 700, say: `${nameOf(agent)}: ${result}`, rule: "result saved in the case file" });
  const send = (message: Message, rule: string) => beats.push({ kind: "message", message, ms: 3200, say: saidBy(message), rule });

  for (const agent of ORDER) {
    if (step(agent)?.state !== "DONE") break;
    const firstPass = agent === "policy" && step("structuring")?.state === "DONE";
    job(agent, firstPass ? "rules, first pass" : agent === "cam_writer" ? "last agent" : "next in order");
    work(agent);
    for (const m of known.filter((x) => x.frm === agent && !answered.has(x))) {
      const answer = replies.get(m);
      send(m, isRequest(m) ? `the code sends the work back to ${nameOf(m.to)}` : "stored for the agents after it");
      if (!answer) continue;
      work(m.to);
      send(answer, m.to === "structuring" ? "every step after it runs again" : `after a recheck, ${nameOf(agent)} runs again`);
      done(m.to);
      if (m.to === "structuring") {
        work("policy");
        done("policy");
      }
      work(agent);
    }
    if (firstPass) done(agent, "First pass done", "plain");
    else done(agent);
    if (agent === "structuring" && step("policy")?.state === "DONE") {
      job("policy", "rules, second pass");
      work("policy");
      done("policy");
    }
  }
  return beats;
}

export interface CardState {
  look: "wait" | "work" | "done";
  tone: Tone;
  result: string;
}

/** How the eight cards stand at one beat; past the last beat, how the run ended. */
export function cardsAt(steps: readonly Step[], beats: readonly Beat[], at: number): Record<string, CardState> {
  const cards: Record<string, CardState> = {};
  const set = (id: string, look: CardState["look"], result: string, tone: Tone = "plain") => (cards[id] = { look, result, tone });
  for (const id of ORDER) set(id, "wait", "Waiting");
  if (at >= beats.length) {
    for (const s of steps) if (s.id in cards) set(s.id, s.state === "DONE" ? "done" : "wait", s.result, s.tone);
    return cards;
  }
  beats.slice(0, at + 1).forEach((b, n) => {
    const now = n === at;
    if (b.kind === "work" || (b.kind === "job" && !now)) set(b.agent, "work", "Working…");
    if (b.kind === "done") set(b.agent, "done", b.result, b.tone);
    if (b.kind === "message") {
      const { frm, to } = b.message;
      const waits = isRequest(b.message);
      if (now) {
        set(frm, "work", "Speaking");
        if (waits || b.message.kind === "ANSWER") set(to, "work", "Listening");
      } else if (waits) set(frm, "wait", "Waiting");
      else set(frm, "work", "Working…");
    }
  });
  return cards;
}

export interface Verdict {
  words: string;
  tone: Tone;
}

/** The bar under the replay: what the run ended with. The same facts as the last step, in one line. */
export function verdictOf(detail: CaseDetail, packet: ReviewPacket | null): Verdict {
  switch (officerTitle(detail, packet)) {
    case "Approved":
      return { words: "Approved by a person", tone: "good" };
    case "Rejected":
      return { words: "Rejected by a person", tone: "bad" };
    case "Sent back":
      return { words: "Sent back by a person", tone: "warn" };
    case "Blocked": {
      const stopped = packet?.policy_results.filter((r) => r.rule_kind === "HARD" && r.outcome !== "PASS") ?? [];
      if (stopped.length > 0) return { words: `Cannot approve: ${hardStopClause(stopped, false).replace(/\.$/, "")}`, tone: "bad" };
      if (packet?.blocking.open_hard) return { words: "Cannot approve: a hard objection stands", tone: "bad" };
      return { words: "The open objections need an answer first", tone: "warn" };
    }
    case "Your decision":
      return { words: "Nothing blocks this case", tone: "good" };
    case "Nothing to approve":
      return { words: "There is no loan to approve", tone: "warn" };
    default:
      return { words: detail.status === "NEEDS_DOCS" ? "The run stopped: a needed document is missing" : "The run stopped before the end", tone: "warn" };
  }
}
