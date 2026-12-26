import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it } from "vitest";

import type { ActivityView } from "../api/types";
import { Log, timeText } from "./LogPage";

afterEach(cleanup);
const line = (over: Partial<ActivityView["lines"][number]>): ActivityView["lines"][number] => ({ after_ms: 5, agent: "fraud", kind: "FIGURE", count: 1, text: "", to: null, ...over });

it("shows each record in order, and a message with its sender and receiver", async () => {
  const view: ActivityView = { run_no: 1, status: "AWAITING_APPROVAL", total_ms: 8140, lines: [line({ agent: "intake", kind: "DOCUMENT", text: "KYC" }), line({ kind: "FINDING", text: "Money that went in a circle (critical)" }), line({ kind: "MESSAGE", text: "Count again.", to: "cash_flow" }), line({ agent: "policy", kind: "RULE", count: 12 })] };
  render(<MemoryRouter><Log caseId="C1" client={{ getActivity: async () => view }} /></MemoryRouter>);
  const figure = async (name: string) => (await screen.findByText(name)).nextElementSibling?.textContent;
  expect([await figure("Agents"), await figure("Records written"), await figure("Messages between them"), await figure("Time taken")]).toEqual(["3", "15", "1", "8.14 s"]);
  const rows = within(screen.getByRole("table")).getAllByRole("row").map((r) => r.textContent);
  expect(rows[0]).toBe("TimeAgentTypeWhat happened");
  expect(rows[1]).toContain("Read: KYC record");
  expect(screen.getByText(/A person approves or rejects it/)).toBeTruthy();
  expect(screen.getByText("Fraud to Cash flow:")).toBeTruthy();
  expect(screen.getByText("Checked 12 rules")).toBeTruthy();
  expect(screen.getAllByRole("rowheader", { name: /^Fraud/ })).toHaveLength(1); // the name once for each turn
});

it("writes short times in milliseconds", () => {
  expect([timeText(9), timeText(999), timeText(1500)]).toEqual(["9 ms", "999 ms", "1.50 s"]);
});
