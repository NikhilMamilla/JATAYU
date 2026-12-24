// Read the short summary of a case aloud, with a voice that is installed on this computer. Hidden when there is none.
import { useEffect, useState } from "react";

import type { ApiClient } from "../../api/client";
import { hush, localVoice, say } from "../../lib/voice";

export function ReadAloud({ caseId, client }: { caseId: string; client: Pick<ApiClient, "askCase"> }) {
  const [speaking, setSpeaking] = useState(false);
  const [ready, setReady] = useState(() => localVoice() !== null);
  useEffect(() => {
    if (!("speechSynthesis" in window)) return;
    const look = () => setReady(localVoice() !== null); // Chrome fills its list of voices a moment after the page opens
    window.speechSynthesis.addEventListener?.("voiceschanged", look);
    return () => { window.speechSynthesis.removeEventListener?.("voiceschanged", look); hush(); };
  }, []);
  if (!ready) return null;
  const press = async () => {
    if (speaking) { hush(); setSpeaking(false); return; }
    setSpeaking(true);
    const answer = await client.askCase(caseId, "Summarise this case").catch(() => null);
    if (!answer || !say(answer.lines.map((l) => l.text).join(" "), () => setSpeaking(false))) setSpeaking(false);
  };
  return <button type="button" aria-pressed={speaking} onClick={() => void press()}>{speaking ? "Stop reading" : "Read aloud"}</button>;
}
