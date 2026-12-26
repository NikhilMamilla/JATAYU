import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AnswerView } from "../api/types";
import { AskCase, starters } from "./AskPanel";

afterEach(cleanup);
const answer = (over: Partial<AnswerView> = {}): AnswerView => ({ how: "FACTS", lines: [{ text: "Talari Traders is blocked.", ev_ids: ["ev:0000AA:T:p001:r003"] }], rows: [], dropped: 0, about: "", next: [], ...over });
const show = (askCase: (id: string, q: string) => Promise<AnswerView>, onEvidence = vi.fn()) => {
  render(<AskCase caseId="C1" client={{ askCase }} questions={starters("AWAITING_APPROVAL", true, true)} onEvidence={onEvidence} />);
  return onEvidence;
};

describe("Ask about this case", () => {
  it("sends the question, shows the answer with its source, and says who wrote it", async () => {
    const askCase = vi.fn(async () => answer());
    const onEvidence = show(askCase);
    await userEvent.click(screen.getByRole("button", { name: /Ask about this case/ }));
    await userEvent.type(screen.getByLabelText("Your question"), "why is it blocked{Enter}");
    expect(await screen.findByText(/Talari Traders is blocked/)).toBeTruthy();
    expect(askCase).toHaveBeenCalledWith("C1", "why is it blocked");
    expect(screen.getByText("From this case's stored results")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: /1 transaction/ }));
    expect(onEvidence).toHaveBeenCalledWith(["ev:0000AA:T:p001:r003"]);
  });

  it("introduces Hetu, keeps what the last answer was about, and offers two next questions", async () => {
    const askCase = vi.fn().mockResolvedValueOnce(answer({ about: "Why is it blocked?", next: ["Show me the rows", "What should I tell the customer now?"] })).mockResolvedValue(answer({ about: "" }));
    show(askCase);
    await userEvent.click(screen.getByRole("button", { name: /Ask about this case/ }));
    expect(screen.getByRole("heading", { name: "Hetu The reason" })).toBeTruthy();
    expect(screen.getByText("I explain this case. Ask me why.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Why is it blocked?" }));
    await userEvent.click(await screen.findByRole("button", { name: "Show me the rows" }));
    expect(askCase).toHaveBeenLastCalledWith("C1", "Show me the rows", "Why is it blocked?");
    await waitFor(() => expect(screen.queryByRole("button", { name: "Show me the rows" })).toBeNull());
    await userEvent.type(screen.getByLabelText("Your question"), "hello there{Enter}");
    expect(askCase).toHaveBeenLastCalledWith("C1", "hello there"); // it forgot
  });

  it("shows money that came in with a plus and money that went out with a minus", async () => {
    const row = (ev_id: string, way: string) => ({ ev_id, way, date: "2026-05-03", party: ev_id, text: "", paise: 9_000_000 });
    show(async () => answer({ rows: [row("A", "in"), row("B", "out")] }));
    await userEvent.click(screen.getByRole("button", { name: /Ask about/ }));
    await userEvent.click(screen.getByRole("button", { name: "Why is it blocked?" }));
    await screen.findByText(/Talari Traders is blocked/);
    expect([...document.querySelectorAll(".ask-rows .mono")].map((x) => x.textContent?.[0])).toEqual(["+", "−"]);
  });

  it("fits the first questions to the state of the case", () => {
    expect(starters("REJECTED", true, true)[0]).toBe("Why was it decided this way?");
    expect(starters("NEEDS_DOCS", false, false)[0]).toBe("What stops this loan?");
    expect(starters("AWAITING_APPROVAL", false, true)[0]).toBe("Summarise this in 2 lines");
  });

  it("shows text from the server as text, never as markup", async () => {
    show(async () => answer({ lines: [{ text: "<img src=x onerror=alert(1)>", ev_ids: [] }] }));
    await userEvent.click(screen.getByRole("button", { name: /Ask about/ }));
    await userEvent.click(screen.getByRole("button", { name: "Why is it blocked?" }));
    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeTruthy();
    expect(document.querySelector("img")).toBeNull();
  });

  it("keeps the talk when one question fails", async () => {
    show(vi.fn().mockRejectedValueOnce(new Error("down")).mockResolvedValueOnce(answer()));
    await userEvent.click(screen.getByRole("button", { name: /Ask about/ }));
    const box = screen.getByLabelText("Your question");
    await userEvent.type(box, "first one{Enter}");
    await waitFor(() => expect(document.querySelector(".error")).not.toBeNull());
    await userEvent.type(box, "second one{Enter}");
    expect(await screen.findByText(/Talari Traders is blocked/)).toBeTruthy();
    expect(screen.getByText("first one")).toBeTruthy();
  });
});
