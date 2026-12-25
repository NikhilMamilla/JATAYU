// Message (guide page 12). An error is announced at once (role alert); the other tones are polite.
import type { ReactNode } from "react";

import { Icon, type IconName } from "./Icon";

export type MessageTone = "error" | "warn" | "ok" | "note";

const ICONS: Record<MessageTone, IconName> = {
  error: "octagon-alert",
  warn: "triangle-alert",
  ok: "check",
  note: "info",
};

export function Message({ tone, children }: { tone: MessageTone; children: ReactNode }) {
  return (
    <div className={`message message-${tone}`} role={tone === "error" ? "alert" : "status"}>
      <Icon name={ICONS[tone]} />
      <div>{children}</div>
    </div>
  );
}
