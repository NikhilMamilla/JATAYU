// Light / Dark switch for the header (guide page 13).
import { useState } from "react";

import { Icon } from "./Icon";
import { readTheme, saveTheme, type Theme } from "./theme";

export function ThemeSwitch() {
  const [theme, setTheme] = useState<Theme>(readTheme);
  function choose(next: Theme) {
    saveTheme(next);
    setTheme(next);
  }
  return (
    <div className="theme-switch" role="group" aria-label="Colour theme">
      <button type="button" aria-pressed={theme === "light"} onClick={() => choose("light")}>
        <Icon name="sun" size={14} />
        Light
      </button>
      <button type="button" aria-pressed={theme === "dark"} onClick={() => choose("dark")}>
        <Icon name="moon" size={14} />
        Dark
      </button>
    </div>
  );
}
