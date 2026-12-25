import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";

import type { CodeView, WorkflowView } from "../../api/types";
import { CodePanel, colour } from "./CodePanel";

afterEach(cleanup);
const view: CodeView = { agents: [{ agent: "policy", ideas: [{ idea_id: "x", title: "Does it hold?", plain: "Compared with the limit.", path: "src/saakshya/kernel/policy/engine.py", function: "f", first_line: 10, lines: ["def f():", "    # why", "    return None", "    done()"], mark_from: 12, mark_to: 12, sha256: "ab".repeat(32) }] }] };
const workflow = { documents: [], metrics: [], steps: [], risk: null } as unknown as WorkflowView;

it("shows the marked lines with their real numbers, and the whole function on request", async () => {
  render(<CodePanel client={{ getCode: async () => view }} agent="policy" workflow={workflow} packet={null} />);
  expect(await screen.findByText("Compared with the limit.")).toBeTruthy();
  expect(screen.getByText("kernel/policy/engine.py:12")).toBeTruthy();
  expect(document.querySelectorAll(".code-lines > code")).toHaveLength(1);
  await userEvent.click(screen.getByRole("button", { name: /Whole function \(4 lines\)/ }));
  expect(document.querySelectorAll(".code-lines > code")).toHaveLength(4);
  expect(document.querySelectorAll(".code-mark")).toHaveLength(1);
});

it("builds no markup from code", () => {
  render(<p data-testid="c">{colour('x = "<b>hi</b>"  # <i>note</i>')}</p>);
  expect(screen.getByTestId("c").textContent).toBe('x = "<b>hi</b>"  # <i>note</i>');
  expect(document.querySelector("b, i")).toBeNull();
});
