// "The agents at work" (/cases/:caseId/steps): while a run is going, who works now, from the polled workflow; when it has
// finished, a replay of what was stored, slowed down. One timer moves the beats; the moving dot is CSS.
import { type CSSProperties, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import type { CaseDetail, ReviewPacket, WorkflowView } from "../../api/types";
import { BackLink } from "../../components/BackLink";
import { Icon, SourceChip } from "../../ui";
import { evidenceWord } from "../EvidencePanel";
import { briefOf } from "./brief";
import { buildBeats, cardsAt, type Message, ORDER, saidBy, talksOf, verdictOf } from "./replay";
import { buildSteps, NAMES, resultHidden } from "./story";

const ICONS: Record<string, string> = {
  intake: "M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6",
  cash_flow: "M4 19h16M7 16v-5M12 16V6M17 16v-8",
  fraud: "M10.5 17a6.5 6.5 0 1 1 0-13 6.5 6.5 0 0 1 0 13zM15.5 15.5L21 21",
  credit_risk: "M4 16a8 8 0 0 1 16 0M12 16l4-5",
  policy: "M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6zM8.5 12l2.5 2.5 4.5-5",
  structuring: "M4 7h16M4 12h16M4 17h10M15 15v4",
  challenger: "M4 5h16v11H9l-5 4zM12 8v3M12 13.5v.2",
  cam_writer: "M5 4h14v16H5zM8 9h8M8 13h8M8 17h5",
};
const MIDDLE = (ORDER.length - 1) / 2;
/** Where the middle of card `n` is, on a row that is `whole` wide: eight equal cards, 12px apart. */
const x = (n: number, whole = "100%") => `calc((${whole} - 84px) / 8 * ${n + 0.5} + ${n * 12}px)`;

const still = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

interface Props {
  workflow: WorkflowView;
  packet: ReviewPacket | null;
  detail: CaseDetail;
  live: boolean;
  /** The page is covered by a proof or by the questions: the replay waits. */
  covered: boolean;
  admin: boolean;
  canDecide: boolean;
  /** Buttons of the title row while a run is going. */
  children?: React.ReactNode;
  onEvidence: (evIds: string[]) => void;
  onCode: (agent: string) => void;
}

export function AgentsAtWork({ workflow, packet, detail, live, covered, admin, canDecide, children, onEvidence, onCode }: Props) {
  const steps = useMemo(() => buildSteps(workflow, packet, detail), [workflow, packet, detail]);
  const beats = useMemo(() => (live ? [] : buildBeats(workflow, steps)), [live, workflow, steps]);
  const [at, setAt] = useState(() => (still() ? Number.MAX_SAFE_INTEGER : 0));
  const [run, setRun] = useState(true);
  const [fast, setFast] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const beat = live ? undefined : beats[at];
  const ended = !live && beat === undefined;
  const speed = fast ? 2 : 1;
  const moving = run && !covered;

  useEffect(() => {
    if (!beat || !moving) return;
    const timer = window.setTimeout(() => setAt((n) => n + 1), beat.ms / speed);
    return () => window.clearTimeout(timer);
  }, [beat, moving, speed]);

  const cards = cardsAt(steps, beats, live ? 1 : at);
  if (live) {
    for (const s of steps) if (s.id in cards) cards[s.id] = { look: s.state === "DONE" ? "done" : s.state === "WORKING" ? "work" : "wait", result: s.result, tone: s.tone };
  }
  const working = live ? steps.find((s) => s.state === "WORKING" && s.id !== "officer") : undefined;
  const from = beat?.kind === "message" ? ORDER.indexOf(beat.message.frm) : beat?.kind === "done" ? ORDER.indexOf(beat.agent) : MIDDLE;
  const to = beat?.kind === "message" ? ORDER.indexOf(beat.message.to) : beat === undefined ? (working ? ORDER.indexOf(working.id) : null) : beat.kind === "done" ? MIDDLE : ORDER.indexOf(beat.agent);
  const lit = (n: number) => to !== null && (from === n || to === n);
  const reached = live
    ? steps.filter((s) => s.id !== "officer" && (s.state === "DONE" || s.state === "WORKING")).length
    : ended
      ? steps.filter((s) => s.id !== "officer" && s.state === "DONE").length
      : new Set(beats.slice(0, at + 1).flatMap((b) => ("agent" in b ? [b.agent] : []))).size;

  const complete = ORDER.every((id) => steps.find((s) => s.id === id)?.state === "DONE");
  const [say, rule] = live
    ? working ? [`${NAMES[working.id]} is working`, "the order is fixed in the code"] : ["Waiting for a free worker", "the case is in the queue"]
    : beat ? [beat.say, beat.rule]
    : complete ? ["All agents are done", "no agent can approve a loan"]
    : ["The run stopped here", "the agents after it did not run"];

  const talks = talksOf(workflow.messages);
  const said = (m: Message) => live || ended || beats.slice(0, at + 1).some((b) => b.kind === "message" && b.message === m);
  const passed = (agent: string) => ended || beats.slice(0, at + 1).some((b) => b.kind === "done" && b.agent === agent);
  const ran = (agent: string) => steps.some((s) => s.id === agent && s.state === "DONE");
  const isChallenge = ([m]: [Message, Message | null]) => m.frm === "challenger" && m.kind === "OBJECTION";
  const verdict = verdictOf(detail, packet);
  const waiting = detail.status === "AWAITING_APPROVAL";
  const caseUrl = `/cases/${encodeURIComponent(detail.case_id)}`;
  const name = detail.applicant_label ?? detail.case_id;
  const agentOpen = open === null ? null : steps.find((s) => s.id === open);
  const seen = open !== null && cards[open]?.look === "done" && !resultHidden(open, packet);
  const brief = seen && open !== null ? briefOf(open, { workflow, packet, detail }) : null;

  return (
    <div className="agents">
      <div className="case-head">
        {live ? <BackLink to={caseUrl}>Back to case</BackLink> : <BackLink to={`${caseUrl}/steps`}>Step by step</BackLink>}
        <div className="agents-title">
          <h1 id="steps-title">{name}, the agents at work</h1>
          <p>{live ? "Every message is stored with its proof. Nothing here can approve a loan." : "A replay of what the agents stored, slowed down so you can follow it."}</p>
        </div>
        <div className="case-actions">
          {live ? children : (
            <>
              <button type="button" className="agents-control" disabled={ended} onClick={() => setRun(!run)}>{run ? "Pause" : "Play"}</button>
              <button type="button" className="agents-control" onClick={() => { setAt(0); setRun(true); setOpen(null); }}><Icon name="rotate-cw" size={16} /> Replay</button>
              <button type="button" className="agents-control" aria-pressed={fast} onClick={() => setFast(!fast)}>2× speed</button>
              <button type="button" className="agents-control" disabled={ended} onClick={() => setAt(beats.length)}>Skip to end</button>
            </>
          )}
        </div>
      </div>

      <div className="orchestrator">
        <p className="orchestrator-id"><span className={ended ? "orchestrator-ring orchestrator-ring-still" : "orchestrator-ring"} aria-hidden="true" />Orchestrator</p>
        <p className="orchestrator-say" aria-live="polite">{say}{admin && <small>{rule}</small>}</p>
        <p className="orchestrator-count">{reached} of {ORDER.length} agents</p>
      </div>

      <div className="bus" aria-hidden="true">
        <i className="bus-line bus-h" style={{ left: x(0), right: x(0) }} />
        {to !== null && <i className="bus-line bus-h bus-on" style={{ left: x(Math.min(from, to)), width: `calc((100% - 84px) / 8 * ${Math.abs(from - to)} + ${Math.abs(from - to) * 12}px)` }} />}
        <i className={`bus-line bus-top${to !== null && (from === MIDDLE || to === MIDDLE) ? " bus-on" : ""}`} />
        {ORDER.map((id, n) => <i key={id} className={`bus-line bus-v${lit(n) ? " bus-on" : ""}`} style={{ left: x(n) }} />)}
        {beat && beat.kind !== "work" && to !== null && moving && (
          <i
            key={`${at} ${speed}`}
            className="bus-dot"
            style={{ "--x0": x(from, "100cqw"), "--x1": x(to, "100cqw"), "--y0": from === MIDDLE ? "0px" : "48px", "--y1": to === MIDDLE ? "0px" : "48px", animationDuration: `${(beat.kind === "message" ? 1900 : beat.ms) / speed}ms` } as CSSProperties}
          />
        )}
      </div>

      <ul className="agent-cards" aria-label="The eight agents">
        {ORDER.map((id) => {
          const card = cards[id];
          return (
            <li key={id}>
              <button type="button" className={`agent-card agent-${card?.look} agent-tone-${card?.tone}`} aria-pressed={open === id} onClick={() => setOpen(open === id ? null : id)}>
                <span className="agent-icon"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICONS[id]} /></svg></span>
                <span className="agent-name">{NAMES[id]}</span>
                <span className="agent-result">{card?.result}</span>
              </button>
            </li>
          );
        })}
      </ul>

      {agentOpen ? (
        <section className="agent-detail" aria-label={agentOpen.name}>
          <h2>{agentOpen.name}<button type="button" onClick={() => setOpen(null)}><Icon name="arrow-left" size={14} /> Back to the talk</button></h2>
          <dl>
            <dt>Looked at</dt>
            <dd>{brief?.looked ?? (cards[agentOpen.id]?.look === "wait" ? "It has not started." : "It is still working.")}</dd>
            <dt>Found</dt>
            <dd>{brief?.found ?? (agentOpen.state === "NOT_RUN" ? "It did not run, because the case stopped before it." : cards[agentOpen.id]?.look === "done" ? "It is done. What it found is shown when all eight are done." : "Not finished yet.")}</dd>
            {admin && !live && (<><dt>Admin only</dt><dd><button type="button" className="agent-code" onClick={() => onCode(agentOpen.id)}>Idea and code <Icon name="arrow-right" size={14} /></button></dd></>)}
          </dl>
        </section>
      ) : (
        <div className="talks">
          <Talks title="The recount" who="Fraud and Cash flow" asks={["Fraud asks Cash flow", "Cash flow answers"]} talks={talks.filter((t) => !isChallenge(t))} said={said} over={ended} silent={passed("fraud")} ran={ran("fraud")} onEvidence={onEvidence} />
          <Talks title="The challenge" who="Challenger and Structuring" asks={["Challenger asks Structuring", "Structuring answers"]} talks={talks.filter(isChallenge)} said={said} over={ended} silent={passed("challenger")} ran={ran("challenger")} onEvidence={onEvidence} />
        </div>
      )}

      <div className={`agents-end${ended ? ` agents-end-${verdict.tone}` : ""}`}>
        <p><strong>{live ? "The agents are working" : ended ? verdict.words : "This is a replay"}</strong>
          {live ? (canDecide ? "You decide when they finish." : "An officer decides when they finish.") : !ended ? "The result comes at the end." : waiting && canDecide ? "Your turn. Only a person can decide." : waiting ? "An officer decides. Only a person can." : detail.last_decision ? "A person decided this case." : "Nobody can approve it before a full run."}</p>
        {ended ? <Link className="btn btn-main" to={caseUrl}>{waiting && canDecide ? "Review and decide" : "Open the case"} <Icon name="arrow-right" /></Link>
          : <button type="button" className="btn-main" disabled>{canDecide ? "Review and decide" : "Open the case"} <Icon name="arrow-right" /></button>}
      </div>
    </div>
  );
}

/** One conversation of two agents: the question and the answer, both always there, so the card never changes its height. */
function Talks({ title, who, asks, talks, said, over: ended, silent, ran, onEvidence }: { title: string; who: string; asks: [string, string]; talks: [Message, Message | null][]; said: (m: Message) => boolean; over: boolean; silent: boolean; ran: boolean; onEvidence: (ids: string[]) => void }) {
  const over = talks.length === 0 ? silent : ended; // a talk that never comes is over as soon as its agent is done
  const [picked, setPicked] = useState<number | null>(null);
  const reached = talks.reduce((last, [m], i) => (said(m) ? i : last), 0);
  const at = picked === null ? reached : Math.min(picked, talks.length - 1);
  const [question, answer] = talks[at] ?? [null, null];
  const other = question !== null && !(question.kind === "REQUEST_RECHECK" || question.kind === "OBJECTION");
  const names = question ? `${NAMES[question.frm] ?? question.frm} and ${NAMES[question.to] ?? question.to}` : who;
  const line = (m: Message | null, label: string, none: string) => {
    const shown = m !== null && said(m);
    return (
      <div className={shown ? "talk-line" : "talk-line talk-off"}>
        <p className="talk-who">{m ? saidBy(m) : label}{shown && m.ev_ids.length > 0 && <SourceChip evIds={m.ev_ids} noun={evidenceWord(m.ev_ids)} onOpen={onEvidence} />}</p>
        <p key={String(shown)} className="talk-text" title={shown ? m.text : undefined}>{shown ? m.text : m === null && over ? none : "Not said yet."}</p>
      </div>
    );
  };
  return (
    <section className="talk" aria-label={title}>
      <h2>
        {question?.code === "ROW_IN_DOUBT" ? "A row in doubt" : other ? "A note" : title}
        <span>
          {names}
          {talks.length > 1 && (
            <span className="talk-pages">
              <button type="button" aria-label="Previous message" disabled={at === 0} onClick={() => setPicked(at - 1)}><Icon name="chevron-left" size={14} /></button>
              {at + 1} of {talks.length}
              <button type="button" aria-label="Next message" disabled={at === talks.length - 1} onClick={() => setPicked(at + 1)}><Icon name="chevron-right" size={14} /></button>
            </span>
          )}
        </span>
      </h2>
      {line(question, asks[0], ran ? "Nothing had to be asked in this run." : "The run stopped before this.")}
      {line(answer, other ? "Answer" : asks[1], question ? (other ? "No answer was needed." : "No answer is stored.") : "So there was nothing to answer.")}
    </section>
  );
}
