// The agents at work: a replay says that it is one, the live view shows only what the server sent, and nobody can decide
// before the end. Synthetic data.
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CaseDetail, ReviewPacket, WorkflowView } from "../../api/types";
import css from "../../styles/agents.css?raw";
import { AgentsAtWork } from "./AgentsAtWork";
import { ORDER } from "./replay";

const EV = "ev:112660:T:p001:r005";
const ASK = { frm: "fraud", to: "cash_flow", kind: "REQUEST_RECHECK", code: "RECHECK_INFLOW_EXCLUDING", text: "Count <b>again</b>", ev_ids: [EV] };
const TOLD = { frm: "cash_flow", to: "fraud", kind: "ANSWER", code: "RECHECK_ANSWER", text: "Counted again.", ev_ids: [EV] };
const workflow = (over: object = {}) => ({ case_id: "C1", run_no: 1, status: "AWAITING_APPROVAL", documents: [], months: [], metrics: [], risk: null, messages: [ASK, TOLD], synthetic: true, steps: ORDER.map((agent) => ({ agent, state: "DONE" })), ...over }) as unknown as WorkflowView;
const detail = (over: object = {}) => ({ case_id: "C1", applicant_label: "Talari Traders", status: "AWAITING_APPROVAL", status_history: [], ...over }) as unknown as CaseDetail;
const packet = {
  proposal: { amount_paise: 200000000, tenure_months: 36, emi_paise: 7638091, rate_bp: 2200, risk_grade: "E", binding_constraint: "REQUESTED" },
  cam: { sentences: [] }, objections: [], findings: [], policy_results: [{ rule_id: "POL-FRD-001", rule_kind: "HARD", outcome: "FAIL", ev_ids: [] }], blocking: { blocked: true, open_hard: 0 },
} as unknown as ReviewPacket;

let calm = false;
beforeEach(() => { vi.useFakeTimers(); calm = false; vi.stubGlobal("matchMedia", () => ({ matches: calm })); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

function show(over: Partial<Parameters<typeof AgentsAtWork>[0]> = {}) {
  const spies = { onEvidence: vi.fn(), onCode: vi.fn() };
  const ui = (more: object = {}) => (
    <MemoryRouter><AgentsAtWork workflow={workflow()} packet={packet} detail={detail()} live={false} covered={false} admin={false} canDecide {...spies} {...over} {...more} /></MemoryRouter>
  );
  const view = render(ui());
  return { ...spies, again: (more: object) => view.rerender(ui(more)) };
}
const pass = (ms: number) => act(() => { vi.advanceTimersByTime(ms); });
/** Each beat sets the timer of the next one, so time passes in small pieces. */
const playToEnd = () => { for (let i = 0; i < 400; i++) pass(200); };
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));

describe("the replay", () => {
  it("says that it is a replay, hides the result until the end, and then lets a person decide", () => {
    show();
    expect(screen.getByText("A replay of what the agents stored, slowed down so you can follow it.")).toBeTruthy();
    expect((screen.getByRole("button", { name: /Review and decide/ }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByText("Count <b>again</b>")).toBeNull();
    playToEnd();
    expect(screen.getByText("Cannot approve: a hard rule did not pass")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Review and decide/ }).getAttribute("href")).toBe("/cases/C1");
    expect(screen.getByText("Count <b>again</b>")).toBeTruthy(); // shown as text, never as markup
    expect(screen.getByText("Nothing had to be asked in this run.")).toBeTruthy(); // no challenge was stored
  });

  it("T-UI-180: a clean run says that nothing had to be asked as soon as the replay has passed the agent", () => {
    show({ workflow: workflow({ messages: [] }) });
    const talk = (name: string) => screen.getByRole("region", { name }).textContent ?? "";
    const seen: string[] = [];
    for (let i = 0; i < 400 && !document.body.textContent?.includes("All agents are done"); i++) {
      const now = document.querySelector(".orchestrator-say")?.textContent ?? "";
      for (const [title, agent] of [["The recount", "Fraud"], ["The challenge", "Challenger"]] as const) {
        const said = talk(title); // asked once: this query is slow, and three for each step took 5 seconds
        const over = said.includes("Nothing had to be asked in this run.");
        expect(said.includes("So there was nothing to answer.")).toBe(over); // both lines change together
        expect(said.includes("Not said yet.")).toBe(!over);
        if (over && !seen.includes(title)) { seen.push(title); expect(now).toMatch(new RegExp(`^${agent}: `)); }
      }
      pass(100);
    }
    expect(seen).toEqual(["The recount", "The challenge"]);
  });

  it("waits on Pause and while a proof covers it, and Skip to end ends it", () => {
    const { again } = show();
    const say = () => document.querySelector(".orchestrator-say")?.textContent;
    const first = say();
    click("Pause");
    pass(60_000);
    expect(say()).toBe(first);
    click("Play");
    again({ covered: true });
    pass(60_000);
    expect(say()).toBe(first);
    again({ covered: false });
    pass(1000);
    expect(say()).not.toBe(first);
    click("Skip to end");
    expect(say()).toBe("All agents are done");
    click("Replay");
    expect(say()).toBe(first);
  });

  it("opens a proof with the stored ids", () => {
    calm = true; // with less motion it opens at the end
    const { onEvidence } = show();
    fireEvent.click(screen.getAllByRole("button", { name: "1 transaction" })[0] as HTMLElement);
    expect(onEvidence).toHaveBeenCalledWith([EV]);
  });

  it("a click on an agent shows what it looked at and found; only the admin gets the code and the rule line", () => {
    calm = true;
    show();
    click(/^Intake/);
    expect(screen.getByText("Looked at")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Idea and code/ })).toBeNull();
    expect(document.body.textContent).not.toContain("no agent can approve a loan");
    cleanup();
    const { onCode } = show({ admin: true });
    expect(document.body.textContent).toContain("no agent can approve a loan");
    click(/^Intake/);
    click(/Idea and code/);
    expect(onCode).toHaveBeenCalledWith("intake");
  });

  it("the analyst is not told to decide", () => {
    calm = true;
    show({ canDecide: false });
    expect(screen.getByText(/An officer decides/)).toBeTruthy();
    expect(screen.queryByText(/Review and decide/)).toBeNull();
  });

  it("a run that stopped ends where it stopped", () => {
    calm = true;
    show({ packet: null, detail: detail({ status: "INTERRUPTED" }), workflow: workflow({ status: "INTERRUPTED", messages: [], steps: ORDER.map((agent, i) => ({ agent, state: i < 2 ? "DONE" : "NOT_RUN" })) }) });
    expect(screen.getByText("The run stopped here")).toBeTruthy();
    expect(screen.getByText("The run stopped before the end")).toBeTruthy();
    expect(screen.getByText("2 of 8 agents")).toBeTruthy();
    expect(screen.getAllByText("The run stopped before this.")).toHaveLength(2); // neither agent ran
    expect(screen.queryByText("Nothing had to be asked in this run.")).toBeNull();
  });
});

it("live: shows who works now and no player buttons, and never moves by itself", () => {
  show({ live: true, packet: null, detail: detail({ status: "RUNNING" }), workflow: workflow({ status: "RUNNING", messages: [], steps: ORDER.map((agent, i) => ({ agent, state: i < 2 ? "DONE" : i === 2 ? "WORKING" : "WAITING" })) }) });
  expect(screen.getByText("Fraud is working")).toBeTruthy();
  expect(screen.getByText("3 of 8 agents")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Pause" })).toBeNull();
  expect(document.body.textContent).not.toMatch(/replay/i);
  pass(60_000);
  expect(screen.getByText("Fraud is working")).toBeTruthy();
});

it("the motion is off for people who ask for less", () => {
  expect(css).toMatch(/prefers-reduced-motion/);
});
