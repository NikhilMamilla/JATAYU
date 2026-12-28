// Download a checkpoint of the audit trail: its last line and seal, as a file to keep outside this computer. The seals
// alone do not show lines that were cut off the end; a checkpoint kept elsewhere does (scripts/audit_checkpoint.py).
import { useState } from "react";

import type { AuditCheckpointView } from "../api/types";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";

function save(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

export function AuditCheckpoint({ load }: { load: () => Promise<AuditCheckpointView> }) {
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<AuditCheckpointView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const run = async () => {
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const taken = await load();
      save(`audit-checkpoint-line-${taken.seq}.json`, `${JSON.stringify(taken, null, 2)}\n`);
      setSaved(taken);
    } catch (err: unknown) {
      setError(toApiError(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="gov-checkpoint">
      <button type="button" onClick={() => void run()} disabled={busy}>Download checkpoint</button>
      <p>Keep this file somewhere else. It lets you see later if anything was removed or changed.</p>
      <p role="status">{saved && (saved.seq === 0 ? "Downloaded. The diary is still empty." : `Downloaded. It covers the diary up to line ${saved.seq}.`)}</p>
      {error && <ErrorNotice error={error} />}
    </div>
  );
}
