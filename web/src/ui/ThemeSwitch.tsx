// One round button for light and dark. The picture is what a press gives: a moon on the light screen, a sun on the dark one.
import { Icon } from "./Icon";
import { saveTheme, type Theme, useTheme } from "./theme";

export function ThemeSwitch({ className = "round" }: { className?: string }) {
  const theme = useTheme();
  const next: Theme = theme === "dark" ? "light" : "dark";
  const label = `Switch to ${next}`;
  return (
    <button type="button" className={className} aria-label={label} title={label} onClick={() => saveTheme(next)}>
      <Icon key={theme} name={theme === "dark" ? "sun" : "moon"} size={20} />
    </button>
  );
}
