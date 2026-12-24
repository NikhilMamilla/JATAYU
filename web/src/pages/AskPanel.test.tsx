import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AnswerView } from "../api/types";
import { AskCase, starters } from "./AskPanel";

afterEach(cleanup);
const answer = (over: Partial<AnswerView> = {}): AnswerView => ({ how: "FACTS", lines: [{ text: "Talari Traders is blocked.", ev_ids: ["ev:0000AA:T:p001:r003"] }], rows: [], dropped: 0, ...over });
const show = (askCase: (id: string, q: string) => Promise<AnswerView>, onEvidence = vi.fn()) => {
  render(<AskCase caseId="C1" client={{ askCase }} questions={starters(true, true)} onEvidence={onEvidence} />);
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
