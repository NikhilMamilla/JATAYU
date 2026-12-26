import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import loaderCss from "../styles/loader.css?raw";
import { Loader } from "./index";

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });

describe("Loader", () => {
  it("shows nothing for a quick answer, and after 300 ms says what is awaited", () => {
    render(<Loader kind="page">Opening the case…</Loader>);
    const box = screen.getByRole("status");
    expect(box.getAttribute("aria-live")).toBe("polite");
    act(() => { vi.advanceTimersByTime(299); });
    expect(box.textContent).toBe("");
    act(() => { vi.advanceTimersByTime(1); });
    expect(box.textContent).toBe("Opening the case…");
    expect(box.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
    expect(box.querySelectorAll("path")).toHaveLength(8);
  });
  it("moves only for people who did not ask for less movement", () => {
    const [still] = loaderCss.split("@media (prefers-reduced-motion: no-preference)");
    expect(still).not.toMatch(/animation/);
    expect(loaderCss).toMatch(/loader-build-ess 2\.4s/);
    expect(loaderCss).toMatch(/loader-light 1\.2s/);
  });
});
