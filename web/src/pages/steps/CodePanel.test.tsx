import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";

import type { CodeIdea, CodeView, WorkflowView } from "../../api/types";
import { CodePanel, colour } from "./CodePanel";

afterEach(cleanup);
const idea = (over: Partial<CodeIdea>): CodeIdea => ({
  idea_id: "x", title: "Does it hold?", plain: "Compared with the limit.", path: "src/saakshya/kernel/policy/engine.py", function: "f",
  first_line: 10, lines: ["def f():", "    # why", "    a = 1", "    b = 2", "    return None", "    done()"], mark_from: 12, mark_to: 14, sha256: "ab".repeat(32),
  notes: [{ text: "First note.", from_line: 12, to_line: 12 }, { text: "Second note.", from_line: 13, to_line: 14 }],
  goes_in: "A cover of 1.10", comes_out: "FAIL", why: "Nobody gets a special road.", ...over,
});
const view: CodeView = {
  agents: [
    { agent: "policy", ideas: [idea({}), idea({ idea_id: "y", title: "Which ones stop it?", plain: "Hard ones." })] },
    { agent: "system", ideas: [idea({ idea_id: "z", title: "Can it be changed later?", plain: "Not without being noticed." })] },
  ],
};
const workflow = { documents: [], metrics: [], steps: [], risk: null } as unknown as WorkflowView;
const open = () => render(<CodePanel client={{ getCode: async () => view }} agent="policy" workflow={workflow} packet={null} />);
const lit = () => [...document.querySelectorAll(".code-lit .code-no")].map((e) => e.textContent);

it("shows the marked lines with their real numbers, and the whole function on request", async () => {
  open();
  expect(await screen.findByText("Compared with the limit.")).toBeTruthy();
  expect(screen.getByText("kernel/policy/engine.py:12")).toBeTruthy();
  expect(document.querySelectorAll(".code-lines > code")).toHaveLength(3);
  await userEvent.click(screen.getByRole("button", { name: /Whole function \(6 lines\)/ }));
  expect(document.querySelectorAll(".code-lines > code")).toHaveLength(6);
  expect(document.querySelectorAll(".code-mark")).toHaveLength(3);
});

it("lights up the lines of a note when it is chosen or reached by keyboard", async () => {
  open();
  const notes = await screen.findByRole("list", { name: "Step by step" });
  expect(lit()).toEqual(["12"]);
  await userEvent.click(within(notes).getByRole("button", { name: /Second note/ }));
  expect(lit()).toEqual(["13", "14"]);
  await userEvent.tab({ shift: true });
  expect(lit()).toEqual(["12"]);
});

it("shows the example and the reason, and goes on and back through the pieces of this step only", async () => {
  open();
  expect(await screen.findByText("A cover of 1.10")).toBeTruthy();
  expect(screen.getByText("FAIL")).toBeTruthy();
  expect(screen.getByText("Nobody gets a special road.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Previous piece" })).toHaveProperty("disabled", true);
  await userEvent.click(screen.getByRole("button", { name: "Next piece" }));
  expect(screen.getByText("Hard ones.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Next piece" })).toHaveProperty("disabled", true);
  expect(within(screen.getByRole("list", { name: "Pieces" })).getAllByRole("button")).toHaveLength(2);
});

it("has the pieces about the whole system behind a switch", async () => {
  open();
  await userEvent.click(await screen.findByRole("button", { name: "The system" }));
  expect(screen.getByText("Not without being noticed.")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "This step" }));
  expect(screen.getByText("Compared with the limit.")).toBeTruthy();
});

it("builds no markup from code", () => {
  render(<p data-testid="c">{colour('x = "<b>hi</b>"  # <i>note</i>')}</p>);
  expect(screen.getByTestId("c").textContent).toBe('x = "<b>hi</b>"  # <i>note</i>');
  expect(document.querySelector("b, i")).toBeNull();
});
