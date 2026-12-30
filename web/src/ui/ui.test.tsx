// One short test per shared part, plus the rules for tokens and fonts (UI guide v2).
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import fontsCss from "../styles/fonts.css?raw";
import tokensCss from "../styles/tokens.css?raw";
import stylesCss from "../styles.css?raw";
import { Box, Chip, Icon, KeyBox, Message, SourceChip, Tabs, ThemeSwitch, readTheme, THEME_KEY } from "./index";
import { ICON_NODES } from "./iconNodes";

const uiSources = import.meta.glob("./*.tsx", { query: "?raw", import: "default", eager: true }) as Record<
  string,
  string
>;

const TOKENS = [
  "page", "card", "sunk", "field", "text", "muted", "rule", "edge", "accent", "atext", "ev", "evbg",
  "pass", "passbg", "warn", "warnbg", "stop", "stopbg", "solid", "onsolid", "btn", "onbtn", "model", "modelbg",
];

function block(css: string, selector: string): string {
  const start = css.indexOf(selector);
  return css.slice(start, css.indexOf("}", start));
}

describe("tokens and fonts", () => {
  it("defines every page 20 colour for light and dark", () => {
    for (const name of TOKENS) {
      expect(block(tokensCss, ':root,\n[data-theme="light"]')).toMatch(new RegExp(`--${name}: #[0-9a-f]{6};`));
      expect(block(tokensCss, '[data-theme="dark"]')).toMatch(new RegExp(`--${name}: #[0-9a-f]{6};`));
    }
  });

  it("keeps hex colours out of styles.css and the components", () => {
    expect(stylesCss).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
    for (const [file, source] of Object.entries(uiSources)) {
      if (file.endsWith(".test.tsx")) continue;
      expect(source, file).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
    }
  });

  it("self-hosts the fonts with no link to a font website", () => {
    expect(fontsCss).not.toMatch(/https?:/);
    expect(fontsCss.match(/@font-face/g)).toHaveLength(19);
    // The rupee sign (U+20B9) is only in latin-ext.
    expect(fontsCss).toContain("U+20A0-20AB,U+20AD-20C0");
  });
});

describe("Icon", () => {
  it("draws the 27 page 9 icons and the sixteen that came later as hidden inline SVG, 16px by default", () => {
    expect(Object.keys(ICON_NODES)).toHaveLength(45);
    const { container } = render(<Icon name="check" />);
    const svg = container.querySelector("svg")!;
    expect(svg.getAttribute("aria-hidden")).toBe("true");
    expect(svg.getAttribute("width")).toBe("16");
    expect(svg.querySelector("path")).not.toBeNull();
  });
});

describe("Chip", () => {
  it("shows the word with its tone class and an optional icon", () => {
    render(
      <Chip tone="pass" icon="check">
        Passed
      </Chip>,
    );
    const chip = screen.getByText("Passed");
    expect(chip.className).toBe("chip chip-tone-pass");
    expect(chip.querySelector("svg")).not.toBeNull();
  });
});

describe("Box and KeyBox", () => {
  it("renders the titles as headings", () => {
    render(
      <>
        <Box title="Business" strong>
          body
        </Box>
        <KeyBox label="Recommended" title="Approve">
          key body
        </KeyBox>
      </>,
    );
    expect(screen.getByRole("heading", { name: "Business" }).parentElement!.className).toBe("box box-strong");
    expect(screen.getByText("Recommended").className).toBe("keybox-label");
    expect(screen.getByRole("heading", { name: "Approve" })).toBeTruthy();
  });
});

describe("Tabs", () => {
  function Harness() {
    const [active, setActive] = useState("summary");
    return (
      <Tabs
        tabs={[
          { id: "summary", label: "Summary" },
          { id: "rules", label: "Rules" },
          { id: "objections", label: "Objections", count: 2 },
        ]}
        active={active}
        onChange={setActive}
      />
    );
  }

  it("is a real tablist and the arrow keys move the selection", () => {
    render(<Harness />);
    expect(screen.getByRole("tablist")).toBeTruthy();
    const summary = screen.getByRole("tab", { name: "Summary" });
    expect(summary.getAttribute("aria-selected")).toBe("true");
    expect(summary.getAttribute("aria-controls")).toBe("panel-summary");
    fireEvent.keyDown(summary, { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "Rules" }).getAttribute("aria-selected")).toBe("true");
    expect(document.activeElement).toBe(screen.getByRole("tab", { name: "Rules" }));
    fireEvent.keyDown(document.activeElement!, { key: "ArrowLeft" });
    fireEvent.keyDown(document.activeElement!, { key: "ArrowLeft" });
    expect(screen.getByRole("tab", { name: "Objections 2" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("tab", { name: "Summary" }).tabIndex).toBe(-1);
  });
});

describe("SourceChip", () => {
  it("counts sources and opens all of them", () => {
    const onOpen = vi.fn();
    const { rerender } = render(<SourceChip evIds={["EV-1", "EV-2", "EV-3", "EV-4", "EV-5", "EV-6"]} onOpen={onOpen} />);
    fireEvent.click(screen.getByRole("button", { name: "6 sources" }));
    expect(onOpen).toHaveBeenCalledWith(["EV-1", "EV-2", "EV-3", "EV-4", "EV-5", "EV-6"]);
    rerender(<SourceChip evIds={["EV-9"]} onOpen={onOpen} />);
    expect(screen.getByRole("button", { name: "1 source" })).toBeTruthy();
    rerender(<SourceChip evIds={["EV-9", "EV-8"]} noun="document" onOpen={onOpen} />);
    expect(screen.getByRole("button", { name: "2 documents" })).toBeTruthy();
  });
});

describe("Message", () => {
  it("announces errors as alerts and the other tones politely", () => {
    render(
      <>
        <Message tone="error">Could not save</Message>
        <Message tone="ok">Saved</Message>
      </>,
    );
    expect(screen.getByRole("alert").textContent).toBe("Could not save");
    expect(screen.getByRole("alert").className).toBe("message message-error");
    expect(screen.getByRole("status").textContent).toBe("Saved");
  });
});

describe("ThemeSwitch", () => {
  afterEach(() => {
    window.localStorage.clear();
    document.documentElement.removeAttribute("data-theme");
  });

  it("starts light, sets data-theme on <html> and remembers the choice", () => {
    render(<ThemeSwitch />);
    fireEvent.click(screen.getByRole("button", { name: "Switch to dark" }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(window.localStorage.getItem(THEME_KEY)).toBe("dark");
    expect(readTheme()).toBe("dark");
    fireEvent.click(screen.getByRole("button", { name: "Switch to light" }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
    expect(readTheme()).toBe("light");
  });

  it("still works when storage throws", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(readTheme()).toBe("light");
    render(<ThemeSwitch />);
    fireEvent.click(screen.getByRole("button", { name: "Switch to dark" }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });
});
