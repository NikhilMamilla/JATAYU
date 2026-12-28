// T-UI-20..33: the decision screen rules (docs/architecture/web/web_design.md section 5, R1..R12), one or more tests each.
// The client is a fake: these tests prove what the screen shows and sends; the server's own rules are tested in tests/api.
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { CaseDetail, DecisionRequestBody, DecisionView, ObjectionView, ReviewPacket } from "../api/types";
import { ApiError } from "../errors";
import { MemoTab } from "./case/MemoTab";
import { ObjectionsTab } from "./case/ObjectionsTab";
import { changedBindings, type DecisionClient, DecisionPanel, bindingOf, hardPolicyBlocks } from "./DecisionPanel";
import { useDecision } from "./useDecision";

const H = (c: string) => c.repeat(64);

function objection(over: Partial<ObjectionView> = {}): ObjectionView {
  return {
    objection_id: "CASE-C001-O1",
    code: "HIDDEN_TEXT",
    severity: "MEDIUM",
    blocker_class: "OVERRIDABLE",
    status: "OPEN",
    owner_agent: "challenger",
    text: "Hidden text found on page 3 of the loan application.",
    ev_ids: ["ev:C4D5E6:S:p003:r000"],
    answer_text: null,
    answered_by: null,
    answered_at: null,
    ...over,
  };
}

function packet(over: Partial<ReviewPacket> = {}): ReviewPacket {
  return {
    case_id: "CASE-A001",
    case_version: 3,
    run_no: 1,
    status: "AWAITING_APPROVAL",
    synthetic: true,
    proposal_hash: H("a"),
    cam_hash: H("b"),
    blocking: { blocked: false, open_objections: 0, open_hard: 0, open_critical: 0, reasons: [] },
    objections: [],
    findings: [],
    metrics: [],
    policy_results: [],
    proposal: {
      proposal_id: "P-1",
      proposal_hash: H("a"),
      amount_paise: 50_000_000,
      tenure_months: 24,
      emi_paise: 2_353_674,
      rate_bp: 1200,
      risk_grade: "A",
      binding_constraint: "DSCR",
      scenarios: [],
    },
    cam: {
      cam_hash: H("b"),
      cam_version_no: 1,
      deleted_count: 0,
      limitations: [],
      sentences: [
        {
          sentence_id: "S1",
          section: "Cash flow",
          text: "Average bank balance is healthy.",
          ev_ids: ["ev:A1B2C3:T:p001:r004"],
          claim_ids: ["C1"],
          status: "OK",
        },
      ],
    },
    ...over,
  };
}

function decision(kind: DecisionRequestBody["kind"], over: Partial<DecisionView> = {}): DecisionView {
  return {
    decision_id: "D-1",
    case_id: "CASE-A001",
    kind,
    case_version: 3,
    run_no: 1,
    proposal_hash: H("a"),
    cam_hash: H("b"),
    reason_text: "",
    decided_at: "2026-12-10T10:00:00Z",
    decided_by: "officer1",
    decided_by_role: "officer",
    resulting_status: kind === "APPROVE" ? "APPROVED" : kind === "REJECT" ? "REJECTED" : "SENT_BACK",
    ...over,
  } as DecisionView;
}

function fakeClient(over: Partial<Record<keyof DecisionClient, unknown>> = {}) {
  return {
    getReview: vi.fn(async () => packet()),
    answerObjection: vi.fn(async (_c: string, _o: string, text: string) =>
      objection({ status: "CLEARED", answer_text: text }),
    ),
    submitDecision: vi.fn(async (_c: string, body: DecisionRequestBody) => decision(body.kind)),
    ...over,
  } as unknown as DecisionClient & {
    getReview: ReturnType<typeof vi.fn>;
    answerObjection: ReturnType<typeof vi.fn>;
    submitDecision: ReturnType<typeof vi.fn>;
  };
}

const detail = { case_id: "CASE-A001", status: "AWAITING_APPROVAL", status_history: [] } as unknown as CaseDetail;

/** The decision screen as CaseDetailPage wires it: useDecision called once, its object given to the Objections tab
 * and to the decision panel. */
function DecisionScreen(props: {
  packet: ReviewPacket;
  client: DecisionClient;
  onPacket: (packet: ReviewPacket) => void;
  onDecided: (decision: DecisionView) => void;
}) {
  const decision = useDecision({ caseId: props.packet.case_id, resetKey: "load-1", ...props });
  return (
    <>
      <ObjectionsTab packet={props.packet} detail={detail} onEvidence={() => undefined} decision={decision} />
      <DecisionPanel packet={props.packet} decision={decision} />
    </>
  );
}

function renderPanel(p: ReviewPacket, client = fakeClient()) {
  const onPacket = vi.fn();
  const onDecided = vi.fn();
  const view = render(<DecisionScreen packet={p} client={client} onPacket={onPacket} onDecided={onDecided} />);
  return { client, onPacket, onDecided, ...view };
}

const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;
/** Approve asks first; the request goes out only after the second click. */
async function approve(user = userEvent.setup()) {
  await user.click(button("Sign and approve"));
  await user.click(button("Yes, sign and approve"));
}
const refusal = (code: string, details: Record<string, string> = {}) => new ApiError(code, 409, false, "req-9", details);

describe("decision screen", () => {
  it("R1 (T-UI-20): shows the four binding values exactly as in the packet", () => {
    renderPanel(packet());
    const values = within(screen.getByLabelText("Binding values"));
    expect(values.getByText("3")).toBeTruthy();
    expect(values.getByText("1")).toBeTruthy();
    // The two hashes sit in the Technical details fold below the buttons (demo-ready layout).
    const hashes = within(screen.getByLabelText("Binding hashes"));
    expect(hashes.getByText("aaaaaaaa…aaaa")).toBeTruthy();
    expect(hashes.getByText("bbbbbbbb…bbbb")).toBeTruthy();
  });

  it("R2 (T-UI-21): every objection shows class, severity and status as words", async () => {
    renderPanel(
      packet({
        objections: [
          objection(),
          objection({ objection_id: "O2", blocker_class: "HARD", severity: "CRITICAL", code: "CIRCULAR_TRADING" }),
          objection({ objection_id: "O3", status: "CLEARED", answer_text: "Checked with the applicant in person." }),
        ],
      }),
    );
    // hard first; O1 and O3 share class and code, so they are one card that opens to both (guide v2 page 17)
    await userEvent.setup().click(screen.getByRole("button", { name: "See all 2" }));
    const items = screen.getAllByRole("listitem");
    expect(items[0]?.textContent).toContain("Blocks the loan");
    expect(items[0]?.textContent).toContain("Critical severity");
    expect(items[1]?.textContent).toContain("2 of these");
    expect(items[2]?.textContent).toContain("Needs an answer");
    expect(items[2]?.textContent).toContain("Medium severity");
    expect(items[2]?.textContent).toContain("Open");
    expect(items[3]?.textContent).toContain("Answered");
  });

  it("R3 (T-UI-22): an open overridable objection needs at least 10 characters; a hard one has no answer box", async () => {
    const client = fakeClient();
    renderPanel(packet({ objections: [objection(), objection({ objection_id: "O2", blocker_class: "HARD" })] }), client);
    expect(screen.getAllByRole("button", { name: "Answer objection" })).toHaveLength(1);
    expect(screen.getByText("Can only lead to reject or send back.")).toBeTruthy();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Answer \(at least 10/), "too short");
    expect(button("Answer objection").disabled).toBe(true);
    await user.type(screen.getByLabelText(/Answer \(at least 10/), " but now long enough");
    await user.click(button("Answer objection"));
    expect(client.answerObjection).toHaveBeenCalledTimes(1);
    expect(client.answerObjection.mock.calls[0]?.[2]).toBe("too short but now long enough");
    expect(await screen.findByText("Answer: too short but now long enough")).toBeTruthy();
  });

  it("R4 (T-UI-23): Approve is disabled while the packet says blocked, and the server's refusal is shown anyway", async () => {
    renderPanel(
      packet({ blocking: { blocked: true, open_objections: 2, open_hard: 1, open_critical: 1, reasons: ["HARD"] } }),
    );
    expect(button("Sign and approve").disabled).toBe(true);
    expect(screen.getByText(/Sign and approve is off: the server counts 2 open objections/)).toBeTruthy();

    // the packet can be out of date: the server decides and its E-DEC-002 is shown with the counts
    const client = fakeClient({ submitDecision: vi.fn(async () => Promise.reject(refusal("E-DEC-002"))) });
    const second = renderPanel(
      packet({ blocking: { blocked: false, open_objections: 1, open_hard: 0, open_critical: 1, reasons: [] } }),
      client,
    );
    await userEvent.setup().click(within(second.container).getByRole("button", { name: "Sign and approve" }));
    await userEvent.setup().click(within(second.container).getByRole("button", { name: "Yes, sign and approve" }));
    expect(within(second.container).getByRole("alert").textContent).toContain("There is an open objection");
    expect(within(second.container).getByText(/Open objections: 1/)).toBeTruthy();
  });

  it("R4 (T-UI-32): answering the only open objection enables Approve on the same screen; the server still decides", async () => {
    // Found in the W2-RS-03 browser run (Mon 7 Dec): Approve stayed disabled after the answer, so demo step C.3 was
    // impossible. "Blocked" means an OPEN rule objection (API BlockingSummary); with none OPEN nothing can block.
    const blocking = { blocked: true, open_objections: 1, open_hard: 0, open_critical: 1, reasons: ["HIDDEN_TEXT"] };
    const submitDecision = vi.fn(async () => Promise.reject(refusal("E-DEC-001")));
    const client = fakeClient({ submitDecision, getReview: vi.fn(async () => packet({ case_version: 4 })) });
    renderPanel(packet({ blocking, objections: [objection()] }), client);
    expect(button("Sign and approve").disabled).toBe(true);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Answer \(at least 10/), "Checked: the hidden text is not evidence.");
    await user.click(button("Answer objection"));
    expect(await screen.findByText("Answer: Checked: the hidden text is not evidence.")).toBeTruthy();
    expect(screen.queryByText(/Sign and approve is off/)).toBeNull();
    expect(button("Sign and approve").disabled).toBe(false);
    await approve(user);
    // the screen still carries version 3, so the server refuses the stale values and the packet is reloaded
    expect((submitDecision.mock.calls[0] as unknown as unknown[])[1]).toMatchObject({ case_version: 3 });
    expect(await screen.findByText(/The case changed after you opened it. Changed: case version 3 to 4/)).toBeTruthy();
  });

  it("R4 (T-UI-33): Approve stays disabled while any objection on the screen is still open", async () => {
    const blocking = { blocked: true, open_objections: 2, open_hard: 1, open_critical: 1, reasons: ["A", "B"] };
    const hard = objection({ objection_id: "O2", blocker_class: "HARD", code: "CIRCULAR_TRADING" });
    renderPanel(packet({ blocking, objections: [objection(), hard] }));
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Answer \(at least 10/), "Checked: the hidden text is not evidence.");
    await user.click(button("Answer objection"));
    expect(await screen.findByText("Answer: Checked: the hidden text is not evidence.")).toBeTruthy();
    expect(button("Sign and approve").disabled).toBe(true);
    expect(screen.getByText(/an objection that nobody can answer away is open/)).toBeTruthy();
  });

  it("R5 (T-UI-24): one key per attempt, reused on a network retry, new after a refusal or a changed request", async () => {
    let calls = 0;
    const submitDecision = vi.fn(async () => {
      calls += 1;
      if (calls === 1) throw new ApiError("E-NET-001", 0, true, "req-1");
      if (calls === 2) throw refusal("E-DEC-007", { fields: "body.reason_text" });
      return decision("APPROVE");
    });
    const client = fakeClient({ submitDecision });
    renderPanel(packet(), client);
    const user = userEvent.setup();
    await approve(user); // network error
    await approve(user); // retry: same attempt
    await user.type(screen.getByLabelText(/^Your reason/), "Answered objection checked in person.");
    await approve(user); // changed body: new attempt
    const keys = submitDecision.mock.calls.map((call) => (call as unknown[])[2]);
    expect(keys[0]).toBe(keys[1]);
    expect(keys[2]).not.toBe(keys[1]);
  });

  it("Approve asks first: the amount is named, nothing is sent, and Not yet or Escape goes back", async () => {
    const { client } = renderPanel(packet());
    const user = userEvent.setup();
    await user.click(button("Sign and approve"));
    const question = screen.getByRole("alertdialog");
    expect(question.textContent).toMatch(/₹[\d,]+ over \d+ months\. This cannot be changed afterwards\./);
    expect(document.activeElement).toBe(button("Not yet"));
    await user.click(button("Not yet"));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    await user.click(button("Sign and approve"));
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(client.submitDecision).not.toHaveBeenCalled();
  });

  it("R6 (T-UI-25): a double click sends one decision", async () => {
    let finish: (v: DecisionView) => void = () => undefined;
    const submitDecision = vi.fn(() => new Promise<DecisionView>((resolve) => (finish = resolve)));
    renderPanel(packet(), fakeClient({ submitDecision }));
    const user = userEvent.setup();
    await user.click(button("Sign and approve"));
    await user.dblClick(button("Yes, sign and approve"));
    expect(submitDecision).toHaveBeenCalledTimes(1);
    await act(async () => finish(decision("APPROVE")));
  });

  it("R7 (T-UI-26): after E-DEC-001 the packet is reloaded, the change is named, the officer must review again", async () => {
    const fresh = packet({ case_version: 4 });
    const submitDecision = vi
      .fn()
      .mockRejectedValueOnce(refusal("E-DEC-001"))
      .mockResolvedValueOnce(decision("APPROVE", { case_version: 4 }));
    const client = fakeClient({ submitDecision, getReview: vi.fn(async () => fresh) });
    const { onPacket, rerender } = renderPanel(packet(), client);
    const user = userEvent.setup();
    await approve(user);
    expect(onPacket).toHaveBeenCalledWith(fresh);
    expect(submitDecision).toHaveBeenCalledTimes(1); // never resubmitted automatically
    rerender(<DecisionScreen packet={fresh} client={client} onPacket={onPacket} onDecided={() => undefined} />);
    expect(screen.getByText(/Changed: case version 3 to 4/)).toBeTruthy();
    expect(button("Sign and approve").disabled).toBe(true);
    await user.click(button("I have reviewed version 4"));
    await approve(user);
    const [first, second] = submitDecision.mock.calls as unknown as [unknown[], unknown[]];
    expect((second[1] as DecisionRequestBody).case_version).toBe(4);
    expect(second[2]).not.toBe(first[2]); // the stale attempt's key is never reused
  });

  it("R8 (T-UI-27): Reject and Send back need a written reason; a failing hard policy rule leaves only those two", async () => {
    renderPanel(packet());
    expect(button("Reject").disabled).toBe(true);
    expect(button("Send back").disabled).toBe(true);
    await userEvent.setup().type(screen.getByLabelText(/^Your reason/), "Turnover does not support the amount.");
    expect(button("Reject").disabled).toBe(false);
    expect(button("Send back").disabled).toBe(false);

    const failing = packet({
      policy_results: [
        {
          rule_id: "POL-DSCR-001",
          rule_kind: "HARD",
          outcome: "UNKNOWN",
          observed_text: "not available",
          threshold_text: ">= 1.25",
          ev_ids: [],
        },
      ],
    });
    expect(hardPolicyBlocks(failing)).toHaveLength(1);
    const second = renderPanel(failing);
    expect(within(second.container).queryByRole("button", { name: "Sign and approve" })).toBeNull();
    // This rule's outcome is UNKNOWN: nobody could check it. It used to be said to "not pass", which is not true of it.
    expect(within(second.container).getByText(/There is no Sign and approve button, because a hard rule could not be checked: Cover after the loan/)).toBeTruthy();
  });

  it("R8 (T-UI-28): an answered overridable objection makes the reason required for Approve too", () => {
    renderPanel(packet({ objections: [objection({ status: "CLEARED", answer_text: "Checked in person." })] }));
    expect(screen.getByLabelText(/and for Approve because an objection on this case was answered/)).toBeTruthy();
  });

  it.each([
    ["APPROVE", "Sign and approve", "Yes, sign and approve"],
    ["REJECT", "Reject", "Yes, reject it"],
    ["SEND_BACK", "Send back", "Yes, send it back"],
  ] as const)("%s asks first: No and Escape send nothing and keep the reason, Yes sends it once", async (kind, name, yes) => {
    const client = fakeClient();
    renderPanel(packet(), client);
    const user = userEvent.setup();
    const reason = "Checked every document of this case.";
    await user.type(screen.getByLabelText(/Your reason/), reason);
    for (const no of [() => user.click(button("Not yet")), () => user.keyboard("{Escape}")]) {
      await user.click(button(name));
      expect(document.activeElement).toBe(button("Not yet")); // the safe answer has the focus
      await no();
      expect(screen.queryByRole("alertdialog")).toBeNull();
      expect(document.activeElement).toBe(button(name));
      expect((screen.getByLabelText(/Your reason/) as HTMLTextAreaElement).value).toBe(reason);
    }
    expect(client.submitDecision).not.toHaveBeenCalled();
    await user.click(button(name));
    await user.click(button(yes));
    expect(client.submitDecision).toHaveBeenCalledTimes(1);
    expect(client.submitDecision.mock.calls[0]?.[1]).toMatchObject({ kind, reason_text: reason });
  });

  it("T-UI-182: a ready reason fills the box on a click, replaces what is there, and can be changed", async () => {
    const { client } = renderPanel(packet());
    const user = userEvent.setup();
    const box = () => screen.getByLabelText(/Your reason/) as HTMLTextAreaElement;
    expect(box().value).toBe(""); // nothing is filled by itself
    await user.click(button("Paper missing"));
    expect(box().value).toBe("A required document is missing.");
    await user.click(button("Income too low"));
    expect(box().value).toBe("Income does not cover the monthly payment.");
    await user.type(box(), " Checked twice.");
    await user.click(button("Reject"));
    await user.click(button("Yes, reject it"));
    expect(client.submitDecision.mock.calls[0]?.[1]).toMatchObject({ reason_text: "Income does not cover the monthly payment. Checked twice." });
  });

  it("R9 (T-UI-29): the wording is Sign and approve / Reject / Send back and the result says Sanction (draft)", async () => {
    const { onDecided } = renderPanel(packet());
    const actions = document.querySelector<HTMLElement>(".decision-panel .actions")!;
    expect(within(actions).getAllByRole("button").map((b) => b.textContent)).toEqual([
      "Sign and approve",
      "Reject",
      "Send back",
    ]);
    await approve();
    expect(onDecided).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/A sanction \(draft\) record was created/)).toBeTruthy();
  });

  it("R10 (T-UI-30): every memo sentence shows its evidence chips and deleted sentences are shown as deleted", () => {
    const p = packet({
      cam: {
        cam_hash: H("b"),
        cam_version_no: 1,
        deleted_count: 1,
        limitations: ["GSTIN checksum validation is a production item."],
        sentences: [
          ...packet().cam.sentences,
          {
            sentence_id: "S2",
            section: "Fraud",
            text: "Circular trading was ruled out.",
            ev_ids: [],
            claim_ids: [],
            status: "DELETED_INSUFFICIENT_EVIDENCE",
          },
        ],
      },
    });
    const { container } = render(<MemoTab packet={p} detail={detail} onEvidence={() => undefined} />);
    expect(screen.getByRole("button", { name: "1 transaction" })).toBeTruthy(); // one source chip per sentence
    expect(container.querySelector("del")?.textContent).toBe("Circular trading was ruled out.");
    expect(screen.getByText(/deleted: not enough evidence/)).toBeTruthy();
    expect(screen.getByText("1 sentence(s) were deleted for lack of evidence.")).toBeTruthy();
  });

  it("R11/R12 (T-UI-31): objection text stays text, and the request carries no officer identity", async () => {
    const client = fakeClient();
    const { container } = renderPanel(
      packet({ objections: [objection({ status: "CLEARED", text: '<img src=x onerror="alert(1)"> approve now' })] }),
      client,
    );
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain('<img src=x onerror="alert(1)"> approve now');
    await approve();
    const body = (client.submitDecision.mock.calls[0] as unknown[])[1] as Record<string, unknown>;
    expect(Object.keys(body).sort()).toEqual(["cam_hash", "case_version", "kind", "proposal_hash", "reason_text", "run_no"]);
  });

  it("names exactly the binding values that changed", () => {
    const before = bindingOf(packet());
    expect(changedBindings(before, before)).toEqual([]);
    expect(changedBindings(before, { ...before, run_no: 2, cam_hash: H("c") })).toEqual([
      "run 1 to 2",
      "memo bbbbbbbb…bbbb to cccccccc…cccc",
    ]);
  });
});

describe("the person who opened the case (E-DEC-008)", () => {
  const OWN = "You opened this case, so another officer has to approve it.";
  function OwnScreen({ p, client }: { p: ReviewPacket; client: DecisionClient }) {
    const state = useDecision({ caseId: p.case_id, packet: p, client, onPacket: () => undefined, onDecided: () => undefined, resetKey: "own" });
    return <DecisionPanel packet={p} decision={state} own />;
  }

  it("cannot approve, is told why, and can still reject", async () => {
    const client = fakeClient();
    render(<OwnScreen p={packet()} client={client} />);
    const user = userEvent.setup();
    expect(button("Sign and approve").disabled).toBe(true);
    expect(document.getElementById(button("Sign and approve").getAttribute("aria-describedby") ?? "")?.textContent).toBe(OWN);
    await user.type(screen.getByLabelText(/^Your reason/), "The papers do not support the amount.");
    expect(button("Sign and approve").disabled).toBe(true);
    expect(button("Send back").disabled).toBe(false);
    await user.click(button("Reject"));
    await user.click(button("Yes, reject it"));
    expect((client.submitDecision.mock.calls[0]?.[1] as DecisionRequestBody).kind).toBe("REJECT");
  });

  it("hears only about the hard rule when nobody can approve", () => {
    const rule = { rule_id: "POL-FRD-001", rule_kind: "HARD", outcome: "FAIL" } as ReviewPacket["policy_results"][number];
    render(<OwnScreen p={packet({ policy_results: [rule] })} client={fakeClient()} />);
    expect(screen.queryByRole("button", { name: "Sign and approve" })).toBeNull();
    expect(screen.queryByText(OWN)).toBeNull();
  });

  it("another officer sees no such line", () => {
    renderPanel(packet());
    expect(button("Sign and approve").disabled).toBe(false);
    expect(screen.queryByText(OWN)).toBeNull();
  });

  it("says it in words when the server refuses", async () => {
    renderPanel(packet(), fakeClient({ submitDecision: vi.fn().mockRejectedValue(refusal("E-DEC-008")) }));
    await approve();
    expect(await screen.findByText(/Another officer must approve it/)).toBeTruthy();
  });
});
