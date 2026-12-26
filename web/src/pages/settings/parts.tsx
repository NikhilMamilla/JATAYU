// The few shapes every part of Settings is made of.
import type { ReactNode } from "react";

export function Head({ title, side, children }: { title: string; side?: ReactNode; children: ReactNode }) {
  return <header className="set-head"><div><h2>{title}</h2><p>{children}</p></div>{side}</header>;
}

export function Card({ title, children }: { title: string; children: ReactNode }) {
  return <section className="set-card" aria-label={title}><h3>{title}</h3>{children}</section>;
}

export function Row({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return <div className="set-row"><div><b>{title}</b><p>{text}</p></div>{children}</div>;
}

export function Badge({ tone, children }: { tone?: "pass" | "stop" | "lock"; children: ReactNode }) {
  return <span className={`set-badge${tone ? ` set-${tone}` : ""}`}>{children}</span>;
}
