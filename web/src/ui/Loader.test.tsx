import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import index from "../../index.html?raw";
import loaderCss from "../styles/loader.css?raw";
import tokens from "../styles/tokens.css?raw";
import { Loader } from "./index";
import { THEME_KEY } from "./theme";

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

describe("a refresh (T-UI-177)", () => {
  const page = new DOMParser().parseFromString(index, "text/html");
  it("index.html holds the loader itself, inside the element that React fills", () => {
    const boot = page.querySelector("#root > .boot");
    expect(boot?.getAttribute("role")).toBe("status");
    expect(boot?.querySelector(".boot-logo")).toBeTruthy();
  });
  it("uses the saved theme and the page colours of both themes, before any other script", () => {
    const head = page.head.querySelector("script:not([src])")?.textContent ?? "";
    const root = { setAttribute: vi.fn() };
    const run = (saved: string | null, pathname: string) => {
      root.setAttribute.mockClear();
      new Function("localStorage", "document", "location", head)({ getItem: (key: string) => (key === THEME_KEY ? saved : null) }, { documentElement: root }, { pathname });
      return root.setAttribute.mock.calls;
    };
    expect(run("dark", "/cases")).toEqual([["data-theme", "dark"]]);
    expect(run(null, "/cases")).toEqual([]);
    expect(run("light", "/login")).toEqual([["data-boot", "login"]]); // the sign-in page has no logo
    const style = page.head.querySelector("style")?.textContent ?? "";
    const colours = [...tokens.matchAll(/--(?:page|text): (#[0-9a-f]{6})/g)].map((m) => m[1]!);
    expect(new Set(colours).size).toBeGreaterThan(1);
    for (const colour of colours) expect(style).toContain(colour);
  });
  it("the first loader of the app follows at once, and after a click a loader waits 300 ms again", async () => {
    document.body.innerHTML = '<div id="root"><div class="boot"></div></div>';
    vi.resetModules();
    const { Loader: Fresh } = await import("./Loader");
    const first = render(<Fresh>Loading cases…</Fresh>);
    expect(screen.getByRole("status").textContent).toBe("Loading cases…");
    first.unmount();
    window.dispatchEvent(new Event("pointerdown"));
    render(<Fresh>Loading cases…</Fresh>);
    expect(screen.getByRole("status").textContent).toBe("");
  });
});
