// Chip (guide page 11): the word is always there; tone and icon repeat it, never replace it.
import type { ReactNode } from "react";

import { Icon, type IconName } from "./Icon";

export type ChipTone = "neutral" | "pass" | "warn" | "stop" | "solid" | "muted" | "evidence";

export function Chip({ tone = "neutral", icon, children }: { tone?: ChipTone; icon?: IconName; children: ReactNode }) {
  return (
    <span className={`chip chip-tone-${tone}`}>
      {icon && <Icon name={icon} size={14} />}
      {children}
    </span>
  );
}
