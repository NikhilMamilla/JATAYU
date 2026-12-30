// "Tell the customer": the officer reads a draft, says yes twice, and it goes out once. An analyst only reads.
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import type { MessageBoxView } from "../../api/types";
import { ApiError } from "../../errors";
import { MessageBox } from "./MessageBox";

const TO = "accounts@meruva.example";
const draft = (language: "en" | "te" | "hi", text: string, reason: string | null = null) => ({ language, reason, subject: `Subject ${language}`, text });
const base: MessageBoxView = {
  kind: "APPROVED", can_send: true, email: TO, note: null, added_line: null, reasons: [], reason: null, warn_words: ["fraud", "KAVYA AGENCIES"], messages: [],
  drafts: [draft("en", "Dear Meruva, approved."), draft("te", "మెరువా గారికి"), draft("hi", "प्रिय मेरुवा")],
};
const sent = { message_id: "MSG-1", state: "SENT" as const, note: null, language: "te" as const, to: TO, subject: "S", text: "మెరువా గారికి", by_name: "officer1", at: "2026-12-26T05:50:00Z" };

let client: { getMessageBox: ReturnType<typeof vi.fn>; setContact: ReturnType<typeof vi.fn>; sendMessage: ReturnType<typeof vi.fn> };
beforeEach(() => {
  client = { getMessageBox: vi.fn().mockResolvedValue(base), setContact: vi.fn().mockResolvedValue({ email: TO, added_line: null }), sendMessage: vi.fn().mockResolvedValue({ sent: true, note: null, message: sent }) };
});
const show = (box: Partial<MessageBoxView> = {}) => {
  client.getMessageBox.mockResolvedValue({ ...base, ...box });
  return render(<MessageBox caseId="C1" client={client as never} />);
};
const text = () => screen.getByLabelText("The message") as HTMLTextAreaElement;
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;

it("shows the draft in three languages and sends the chosen one after a second yes", async () => {
  show();
  expect(await screen.findByText(TO)).toBeTruthy();
  expect(text().value).toBe("Dear Meruva, approved.");
  await userEvent.click(button("తెలుగు"));
  expect(text().value).toBe("మెరువా గారికి");
  expect(text().lang).toBe("te");
  await userEvent.click(button("Send"));
  expect(client.sendMessage).not.toHaveBeenCalled();
  expect(screen.getByText(`Send this to ${TO}?`)).toBeTruthy();
  await userEvent.click(button("Not yet"));
  expect(client.sendMessage).not.toHaveBeenCalled();
  await userEvent.click(button("Send"));
  client.getMessageBox.mockResolvedValue({ ...base, messages: [sent] });
  await userEvent.dblClick(button("Yes, send it"));
  expect(await screen.findByText(/^Sent on 26 December 2026, \d\d:\d\d by officer1, in Telugu/)).toBeTruthy();
  expect(client.sendMessage).toHaveBeenCalledTimes(1);
  expect(client.sendMessage.mock.calls[0]?.[1]).toEqual({ to: TO, language: "te", subject: "Subject te", text: "మెరువా గారికి" });
  expect(screen.queryByLabelText("The message")).toBeNull(); // it was told: the form is closed
  await userEvent.click(button("Write another message"));
  expect(text()).toBeTruthy();
});

it("keeps what the officer typed in each language", async () => {
  show();
  await screen.findByText(TO);
  await userEvent.type(text(), " Hello");
  await userEvent.click(button("हिन्दी"));
  await userEvent.click(button("English"));
  expect(text().value).toBe("Dear Meruva, approved. Hello");
});

it("warns about a word that could help a cheat, and the officer decides", async () => {
  show();
  await screen.findByText(TO);
  expect(screen.queryByText(/may warn a dishonest customer/)).toBeNull();
  await userEvent.type(text(), " We saw Fraud with Kavya Agencies");
  expect(screen.getByText(/This may warn a dishonest customer: fraud, KAVYA AGENCIES\./)).toBeTruthy();
  expect(button("Send").disabled).toBe(false);
});

it("a rejection starts with the reason that fits, and the officer can pick another", async () => {
  show({ kind: "REJECTED", reason: "STATEMENT", reasons: [{ key: "STATEMENT", text: "we could not accept the bank statement." }, { key: "YOUNG", text: "the business is too young." }], drafts: [draft("en", "Statement text", "STATEMENT"), draft("en", "Young text", "YOUNG")] });
  await screen.findByText(TO);
  expect(text().value).toBe("Statement text");
  await userEvent.selectOptions(screen.getByLabelText("Main reason"), "YOUNG");
  expect(text().value).toBe("Young text");
});

it("asks for the address first, and says at the field when it is wrong", async () => {
  show({ email: null });
  const field = (await screen.findByLabelText("E-mail of the business")) as HTMLInputElement;
  expect(screen.getByText("We use it only to tell them the decision.")).toBeTruthy();
  expect(button("Send").disabled).toBe(true);
  await userEvent.type(field, "accounts");
  await userEvent.click(button("Save"));
  expect(screen.getByText(/This is not an e-mail address/)).toBeTruthy();
  expect(client.setContact).not.toHaveBeenCalled();
  await userEvent.type(field, "@meruva.example");
  await userEvent.click(button("Save"));
  expect(client.setContact).toHaveBeenCalledWith("C1", TO);
  expect(await screen.findByText(TO)).toBeTruthy();
  expect(button("Send").disabled).toBe(false);
});

it.each(["E-mail is not set up on this computer. You can copy the text."])("no mail from here: %s", async (note) => {
  show({ note });
  expect(await screen.findByText(note)).toBeTruthy();
  expect(button("Send").disabled).toBe(true);
  expect(button("Copy the text").disabled).toBe(false);
});

it("says before the second yes which line is added for an address that is not listed", async () => {
  const added_line = "This is a student demo with made-up data. It is not a real loan decision.";
  show({ email: null });
  client.setContact.mockResolvedValue({ email: "owner@shop.example", added_line });
  await userEvent.type(await screen.findByLabelText("E-mail of the business"), "owner@shop.example");
  await userEvent.click(button("Save"));
  await userEvent.click(button("Send"));
  expect(screen.getByText(`This line is added at the end: “${added_line}”`)).toBeTruthy();
  await userEvent.click(button("Not yet"));
  client.setContact.mockResolvedValue({ email: TO, added_line: null });
  await userEvent.click(button("Change"));
  await userEvent.clear(screen.getByLabelText("E-mail of the business"));
  await userEvent.type(screen.getByLabelText("E-mail of the business"), TO);
  await userEvent.click(button("Save"));
  await userEvent.click(button("Send"));
  expect(screen.queryByText(/This line is added/)).toBeNull();
});

it("shows why it was not sent, and a second try has a new key", async () => {
  show();
  await screen.findByText(TO);
  client.sendMessage.mockResolvedValue({ sent: false, note: "Not sent. Try again.", message: null });
  for (let i = 0; i < 2; i++) {
    await userEvent.click(button("Send"));
    await userEvent.click(button("Yes, send it"));
    expect(await screen.findByText("Not sent. Try again.")).toBeTruthy();
  }
  const [a, b] = client.sendMessage.mock.calls.map((c) => c[2] as string);
  expect(a).toBeTruthy();
  expect(a).not.toBe(b);
});

it("a lost answer keeps the key, so the server can tell what happened", async () => {
  show();
  await screen.findByText(TO);
  client.sendMessage.mockRejectedValueOnce(new ApiError("E-NET-001", 0, true, null, {}));
  await userEvent.click(button("Send"));
  await userEvent.click(button("Yes, send it"));
  await waitFor(() => expect(client.sendMessage).toHaveBeenCalledTimes(1));
  await userEvent.click(button("Send"));
  await userEvent.click(button("Yes, send it"));
  await waitFor(() => expect(client.sendMessage).toHaveBeenCalledTimes(2));
  expect(client.sendMessage.mock.calls[0]?.[2]).toBe(client.sendMessage.mock.calls[1]?.[2]);
});

it("after a crash it says that nobody knows", async () => {
  const note = "We don't know if it was sent. Look into the mailbox before you try again.";
  show({ messages: [{ ...sent, state: "UNSURE", note }] });
  expect(await screen.findByText(note)).toBeTruthy();
  expect(text()).toBeTruthy();
});

it("the analyst reads what was sent and has nothing to press", async () => {
  show({ can_send: false, email: null, drafts: [], warn_words: [], messages: [{ ...sent, to: "a•••@meruva.example" }] });
  expect(await screen.findByText(/by officer1, in Telugu/)).toBeTruthy();
  expect(screen.getByText("మెరువా గారికి")).toBeTruthy();
  expect(screen.queryAllByRole("button")).toHaveLength(0);
  expect(screen.queryAllByRole("textbox")).toHaveLength(0);
});

it("a case with nothing to tell shows no box", async () => {
  const { container } = show({ kind: null, drafts: [] });
  await waitFor(() => expect(client.getMessageBox).toHaveBeenCalled());
  expect(container.textContent).toBe("");
});
