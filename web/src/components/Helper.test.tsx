import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import { spoken } from "../lib/voice";
import { caseHere, caseParts, Helper, pageHere } from "./Helper";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const answer = (how: string, text: string, link: string | null = null) => ({ how, lines: [{ text, link }], case_id: null, dropped: 0 });
const getGuide = vi.fn(async () => ({ set_up: true, on: true }));
const setGuide = vi.fn(async (on: boolean) => ({ set_up: true, on }));
const show = (askHelper: unknown, at = "/desk", admin = false) => render(<MemoryRouter initialEntries={[at]}><Helper client={{ askHelper, getGuide, setGuide } as never} admin={admin} /></MemoryRouter>);

it("answers a question, links to the case and says where the answer comes from", async () => {
  const askHelper = vi.fn(async () => answer("CASES", "Talari Traders: grade E.", "/cases/C1"));
  show(askHelper);
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  await userEvent.click(screen.getByRole("button", { name: "What should I do next?" }));
  expect((await screen.findByRole("link", { name: "Talari Traders: grade E." })).getAttribute("href")).toBe("/cases/C1");
  expect(screen.getByText("Counted now from the stored cases")).toBeTruthy();
  expect(askHelper).toHaveBeenCalledWith("What should I do next?", undefined, "desk");
});

it("tells the server which case page it was asked on", async () => {
  const askHelper = vi.fn(async () => answer("CASE", "Blocked."));
  show(askHelper, "/cases/CASE-1/steps");
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  await userEvent.type(screen.getByLabelText("Your question"), "why{Enter}");
  expect(askHelper).toHaveBeenCalledWith("why", "CASE-1", "steps");
  expect(caseHere("/cases/new")).toBeUndefined();
});

it("offers the way to another page, not to the one that is open", async () => {
  show(vi.fn().mockResolvedValueOnce(answer("HELP", "The list.", "/sanctions")).mockResolvedValueOnce(answer("HELP", "The desk.", "/desk")));
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  await userEvent.type(screen.getByLabelText("Your question"), "one{Enter}");
  expect((await screen.findByRole("link", { name: "Take me there" })).getAttribute("href")).toBe("/sanctions");
  await userEvent.type(screen.getByLabelText("Your question"), "two{Enter}");
  await screen.findByText("The desk.");
  expect(screen.getAllByRole("link").length).toBe(1);
});

it("never links outside the app, whatever the answer holds", async () => {
  show(vi.fn(async () => answer("HELP", "Look", "https://bad.example")));
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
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
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  await userEvent.click(screen.getByRole("button", { name: "Speak" }));
  expect(await screen.findByText(/sends the sound to its own speech service/)).toBeTruthy();
  expect(started).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Start speaking" }));
  await waitFor(() => expect(askHelper).toHaveBeenCalledWith("how many are blocked", undefined, "desk"));
});

it("knows which page is open and offers questions about it", async () => {
  expect(["/desk", "/cases", "/cases/new", "/cases/C1", "/cases/C1/steps", "/cases/C1/upload", "/cases/C1/log", "/compare/A/B", "/sanctions", "/audit", "/try", "/engine", "/somewhere"].map(pageHere))
    .toEqual(["desk", "cases", "new", "case", "steps", "upload", "log", "compare", "sanctions", "audit", "try", "engine", undefined]);
  show(vi.fn(), "/sanctions");
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  expect(screen.getByRole("button", { name: "What is this list?" })).toBeTruthy();
  expect(screen.getByText("Your guide")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Ask me about your work" })).toBeTruthy();
  expect(screen.getByText("How this app works, what a word means, or how to say something to a customer.")).toBeTruthy();
  expect(screen.getByText("I only answer. I never approve or change anything.")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Who is Sarathi?" }));
  expect(screen.getByText("Sarathi means charioteer. In the Mahabharata, Krishna guides the chariot and Arjuna decides. Here I guide, and you decide.")).toBeTruthy();
});

it("marks an answer from the online model and an answer that stays here", async () => {
  const askHelper = vi.fn().mockResolvedValueOnce(answer("ONLINE", "Listen first.")).mockResolvedValueOnce(answer("STAYS", "This is about a customer, so it stays on this computer. Here is what I know:"));
  show(askHelper);
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  await userEvent.type(screen.getByLabelText("Your question"), "one{Enter}");
  expect(await screen.findByText("General answer from an online model. Not from your cases. Check it before you use it.")).toBeTruthy();
  await userEvent.type(screen.getByLabelText("Your question"), "two{Enter}");
  expect(await screen.findByText("Nothing was sent to the internet")).toBeTruthy();
});

it("says only once that wider answers need the internet", async () => {
  const none = { ...answer("NOT_FOUND", "I don't have an answer to that."), wider: "NOT_SET_UP" };
  show(vi.fn(async () => none));
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  for (const n of [1, 2]) {
    await userEvent.type(screen.getByLabelText("Your question"), "why{Enter}");
    await waitFor(() => expect(screen.getAllByText("I don't have an answer to that.").length).toBe(n));
  }
  expect(screen.getAllByText("My wider answers need the internet. I can still help with the app, the words and our rules.").length).toBe(1);
});

it("lets only the admin switch the wider answers", async () => {
  show(vi.fn());
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  await userEvent.click(screen.getByRole("button", { name: "Who is Sarathi?" }));
  expect(await screen.findByText("For general questions I can ask an online model. Questions about your customers stay here. Please don't write a person's name in a general question.")).toBeTruthy();
  expect(screen.queryByRole("checkbox", { name: "Wider answers for everybody" })).toBeNull();
  cleanup();
  show(vi.fn(), "/desk", true);
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  await userEvent.click(screen.getByRole("button", { name: "Who is Sarathi?" }));
  await userEvent.click(await screen.findByRole("checkbox", { name: "Wider answers for everybody" }));
  expect(setGuide).toHaveBeenCalledWith(false);
  expect(await screen.findByText("The admin switched my wider answers off. I can still help with the app, the words and our rules.")).toBeTruthy();
});

it("shows a case as a row with its parts, and keeps every other line as it is", async () => {
  expect(caseParts({ text: "Talari Traders: ₹20,00,000, grade E, blocked.", link: "/cases/C1" })).toEqual({ id: "C1", name: "Talari Traders", amount: "₹20,00,000", grade: "E", state: "blocked" });
  expect(caseParts({ text: "Ganga: ₹5,00,000, waiting for documents.", link: "/cases/C2" })?.grade).toBeUndefined();
  expect(caseParts({ text: 'Ganga: ₹5,00,000, rejected. The officer wrote: "No."', link: "/cases/C2" })).toBeNull();
  expect(caseParts({ text: "And 3 more.", link: "/cases" })).toBeNull();
  show(vi.fn(async () => answer("CASES", "Talari Traders: ₹20,00,000, grade E, blocked.", "/cases/C1")));
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  await userEvent.type(screen.getByLabelText("Your question"), "riskiest{Enter}");
  const row = await screen.findByRole("link", { name: "Talari Traders: ₹20,00,000, grade E, blocked." });
  expect(row.textContent).toBe("Talari TradersC1₹20,00,000Grade Eblocked");
});

it("closes with Escape", async () => {
  show(vi.fn());
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("reads money as a person says it and leaves out rule codes", () => {
  expect(spoken("Loan (POL-AMT-001, clause 4.1), ₹50,00,000.00 or less, EMI ₹65,477.44")).toBe("Loan, 50 lakh rupees or less, E M I 65477 rupees");
});

it("does not offer to explain a page it does not know", async () => {
  show(vi.fn(), "/settings");
  await userEvent.click(screen.getByRole("button", { name: "Sarathi" }));
  expect(screen.getByRole("button", { name: "What is the minimum credit score?" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "What is this page?" })).toBeNull();
});
