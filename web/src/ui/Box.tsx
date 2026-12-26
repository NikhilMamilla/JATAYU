// Box and KeyBox (guide page 8): square corners, a 1px rule, no shadow. KeyBox has the 2px accent line.
import type { ReactNode } from "react";

/** `action`: one small button on the right of the title. */
export function Box({ title, strong = false, action, children }: { title?: string; strong?: boolean; action?: ReactNode; children: ReactNode }) {
  return (
    <div className={strong ? "box box-strong" : "box"}>
      {title && (action ? <div className="card-head"><h2 className="box-title">{title}</h2>{action}</div> : <h2 className="box-title">{title}</h2>)}
      {children}
    </div>
  );
}

export function KeyBox({ label, title, children }: { label: string; title: string; children: ReactNode }) {
  return (
    <div className="keybox">
      <p className="keybox-label">{label}</p>
      <h2 className="keybox-title">{title}</h2>
      {children}
    </div>
  );
}
