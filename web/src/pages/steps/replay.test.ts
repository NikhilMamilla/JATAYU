// The replay of a finished run: only stored messages, in the order of the code, and every card ends as the run ended.
import { describe, expect, it } from "vitest";

import type { WorkflowView } from "../../api/types";
import { buildBeats, cardsAt, ORDER, talksOf } from "./replay";
import type { Step } from "./story";

type Message = WorkflowView["messages"][number];
const m = (frm: string, to: string, kind: string, code: string): Message => ({ frm, to, kind, code, text: `${code} text`, ev_ids: [] }) as unknown as Message;
const ASK = m("fraud", "cash_flow", "REQUEST_RECHECK", "RECHECK_INFLOW_EXCLUDING");
const TOLD = m("cash_flow", "fraud", "ANSWER", "RECHECK_ANSWER");
const DOUBT = m("intake", "cash_flow", "FINDING", "ROW_IN_DOUBT");
const STRESS = m("challenger", "structuring", "OBJECTION", "STRESS_COVER");
const COVER = m("structuring", "challenger", "ANSWER", "STRESS_COVER_ANSWER");
const steps = (done = ORDER.length): Step[] => ORDER.map((id, i) => ({ id, name: id, state: i < done ? "DONE" : "NOT_RUN", result: `${id} result`, tone: "plain" }));
const run = (messages: Message[]) => ({ messages }) as unknown as WorkflowView;
const order = (beats: ReturnType<typeof buildBeats>) => beats.map((b) => (b.kind === "message" ? `${b.message.frm}>${b.message.to}` : `${b.kind} ${b.agent}`));

describe("the replay", () => {
  it("puts each question next to its answer, and leaves a note alone", () => {
    expect(talksOf([DOUBT, ASK, TOLD, STRESS])).toEqual([[DOUBT, null], [ASK, TOLD], [STRESS, null]]);
  });

  it("without a message every agent still has its turn, and Policy has two", () => {
    const jobs = buildBeats(run([]), steps()).filter((b) => b.kind === "job").map((b) => ("agent" in b ? b.agent : ""));
    expect(jobs).toEqual(["intake", "cash_flow", "fraud", "credit_risk", "policy", "structuring", "policy", "challenger", "cam_writer"]);
  });

  it("shows a recheck and a challenge where they happened, each message once", () => {
    const said = order(buildBeats(run([ASK, TOLD, STRESS, COVER]), steps()));
    expect(said.filter((s) => s.includes(">"))).toEqual(["fraud>cash_flow", "cash_flow>fraud", "challenger>structuring", "structuring>challenger"]);
    expect(said.indexOf("fraud>cash_flow")).toBeGreaterThan(said.indexOf("job fraud"));
    expect(said.indexOf("cash_flow>fraud")).toBeLessThan(said.indexOf("done fraud"));
  });

  it("stops where the run stopped, and invents nothing for the agents after it", () => {
    const beats = buildBeats(run([STRESS]), steps(2));
    expect(order(beats)).toEqual(["job intake", "work intake", "done intake", "job cash_flow", "work cash_flow", "done cash_flow"]);
  });

  it("starts with every card waiting and ends with the stored results", () => {
    const beats = buildBeats(run([ASK, TOLD]), steps());
    expect(Object.values(cardsAt(steps(), beats, 0)).every((c) => c.look === "wait")).toBe(true);
    const end = cardsAt(steps(), beats, beats.length);
    expect(ORDER.map((id) => [end[id]?.look, end[id]?.result])).toEqual(ORDER.map((id) => ["done", `${id} result`]));
  });
});
