// T-UI-10: one idempotency key per decision attempt; T-UI-11: the submit button disables on first click.
import { act, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SubmitOnceButton, useIdempotencyKey } from "./idempotency";

describe("useIdempotencyKey (T-UI-10)", () => {
  it("keeps the same key across re-renders (retries) and changes it only on reset", () => {
    const { result, rerender } = renderHook(() => useIdempotencyKey());
    const first = result.current.key;
    expect(first).toMatch(/^[0-9a-f-]{36}$/);
    rerender();
    rerender();
    expect(result.current.key).toBe(first);
    act(() => result.current.reset());
    expect(result.current.key).not.toBe(first);
  });
});

describe("SubmitOnceButton (T-UI-11)", () => {
  it("calls the action once for a double click and disables while in flight", async () => {
    let finish: () => void = () => undefined;
    const action = vi.fn(() => new Promise<void>((resolve) => (finish = resolve)));
    render(<SubmitOnceButton onSubmit={action}>Approve for sanction</SubmitOnceButton>);
    const button = screen.getByRole("button", { name: "Approve for sanction" });
    const user = userEvent.setup();
    await user.dblClick(button);
    expect(action).toHaveBeenCalledTimes(1);
    expect((button as HTMLButtonElement).disabled).toBe(true);
    await act(async () => finish());
    expect((button as HTMLButtonElement).disabled).toBe(false);
  });

  it("becomes usable again after a failed action (the error is shown by the caller)", async () => {
    const action = vi.fn(async () => {
      throw new Error("E-DEC-001");
    });
    render(<SubmitOnceButton onSubmit={action}>Decide</SubmitOnceButton>);
    await userEvent.setup().click(screen.getByRole("button", { name: "Decide" }));
    expect(action).toHaveBeenCalledTimes(1);
    expect((screen.getByRole("button", { name: "Decide" }) as HTMLButtonElement).disabled).toBe(false);
  });
});
