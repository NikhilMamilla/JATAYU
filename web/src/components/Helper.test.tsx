import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import { spoken } from "../lib/voice";
import { caseHere, Helper } from "./Helper";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const answer = (how: string, text: string, link: string | null = null) => ({ how, lines: [{ text, link }], case_id: null, dropped: 0 });
const show = (askHelper: unknown, at = "/desk") => render(<MemoryRouter initialEntries={[at]}><Helper client={{ askHelper } as never} /></MemoryRouter>);

it("answers a question, links to the case and says where the answer comes from", async () => {
  const askHelper = vi.fn(async () => answer("CASES", "Talari Traders: grade E.", "/cases/C1"));
  show(askHelper);
  await userEvent.click(screen.getByRole("button", { name: "Ask Saakshya" }));
  await userEvent.click(screen.getByRole("button", { name: "Which case is the riskiest?" }));
  expect((await screen.findByRole("link", { name: "Talari Traders: grade E." })).getAttribute("href")).toBe("/cases/C1");
  expect(screen.getByText("Counted now from the stored cases")).toBeTruthy();
  expect(askHelper).toHaveBeenCalledWith("Which case is the riskiest?", undefined);
});

it("tells the server which case page it was asked on", async () => {
  const askHelper = vi.fn(async () => answer("CASE", "Blocked."));
  show(askHelper, "/cases/CASE-1/steps");
  await userEvent.click(screen.getByRole("button", { name: "Ask Saakshya" }));
  await userEvent.type(screen.getByLabelText("Your question"), "why{Enter}");
  expect(askHelper).toHaveBeenCalledWith("why", "CASE-1");
  expect(caseHere("/cases/new")).toBeUndefined();
});

it("never links outside the app, whatever the answer holds", async () => {
  show(vi.fn(async () => answer("HELP", "Look", "https://bad.example")));
  await userEvent.click(screen.getByRole("button", { name: "Ask Saakshya" }));
  await userEvent.type(screen.getByLabelText("Your question"), "look{Enter}");
  await screen.findByText("Look");
  expect(screen.queryByRole("link")).toBeNull();
});

it("says where the sound goes before the microphone opens, then asks what was heard", async () => {
  const started = vi.fn();
  class Fake {
    onresult: ((e: unknown) => void) | null = null;
    onend: (() => void) | null = null;
    start() { started(); setTimeout(() => { this.onresult?.({ results: [Object.assign([{ transcript: "how many are blocked" }], { isFinal: true })] }); this.onend?.(); }, 0); }
    stop() {}
  }
  vi.stubGlobal("webkitSpeechRecognition", Fake);
  const askHelper = vi.fn(async () => answer("CASES", "1 case"));
  show(askHelper);
  await userEvent.click(screen.getByRole("button", { name: "Ask Saakshya" }));
  await userEvent.click(screen.getByRole("button", { name: "Speak" }));
  expect(await screen.findByText(/sends the sound to its own speech service/)).toBeTruthy();
  expect(started).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Start speaking" }));
  await waitFor(() => expect(askHelper).toHaveBeenCalledWith("how many are blocked", undefined));
});

it("reads money as a person says it and leaves out rule codes", () => {
  expect(spoken("Loan (POL-AMT-001, clause 4.1), ₹50,00,000.00 or less, EMI ₹65,477.44")).toBe("Loan, 50 lakh rupees or less, E M I 65477 rupees");
});
