// Speaking to the helper and hearing the answer. Two rules:
// - Reading aloud uses only a voice that is installed on this computer, so no answer leaves it.
// - For listening, the browser may turn speech into text here or may send the sound to its maker's service. The screen
//   says which of the two it is before the microphone opens; `listensHere` finds out.
interface Heard { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }
export interface Recogniser {
  lang: string;
  interimResults: boolean;
  processLocally?: boolean;
  onresult: ((e: Heard) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
}
interface RecogniserClass {
  new (): Recogniser;
  available?(options: { langs: string[]; processLocally: boolean }): Promise<string>;
}
const LANGS = ["en-IN", "en-US"];

function recogniserClass(): RecogniserClass | null {
  const w = window as unknown as { SpeechRecognition?: RecogniserClass; webkitSpeechRecognition?: RecogniserClass };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export function canListen(): boolean {
  return recogniserClass() !== null;
}

/** The language this computer can understand without any service, or null. */
export async function listensHere(): Promise<string | null> {
  const known = recogniserClass();
  if (!known?.available) return null;
  for (const lang of LANGS) {
    try {
      if ((await known.available({ langs: [lang], processLocally: true })) === "available") return lang;
    } catch {
      return null;
    }
  }
  return null;
}

const PROBLEMS: Record<string, string> = {
  "not-allowed": "The microphone is not allowed. Allow it beside the address bar, then try again.",
  "audio-capture": "No microphone was found.",
  "no-speech": "I heard nothing. Press the button and speak.",
  network: "The browser's speech service can't be reached. Type the question instead.",
};

/** Listen to one sentence. `onText` gets the words so far and whether they are final. Returns a stop function. */
export function listen(hereIn: string | null, onText: (text: string, final: boolean) => void, onEnd: (problem: string | null) => void): () => void {
  const known = recogniserClass();
  if (!known) {
    onEnd("This browser can't listen. Use Chrome, or type the question.");
    return () => {};
  }
  const r = new known();
  r.lang = hereIn ?? "en-IN";
  r.interimResults = true;
  if (hereIn) r.processLocally = true;
  let problem: string | null = null;
  r.onresult = (e) => {
    const last = e.results[e.results.length - 1];
    if (last?.[0]) onText(last[0].transcript.trim(), last.isFinal);
  };
  r.onerror = (e) => {
    if (e.error !== "aborted") problem = PROBLEMS[e.error] ?? "The voice was not understood. Try again or type.";
  };
  r.onend = () => onEnd(problem);
  try {
    r.start();
  } catch {
    onEnd("The microphone is busy. Try again.");
  }
  return () => r.stop();
}

/** An English voice that is installed on this computer. */
export function localVoice(): SpeechSynthesisVoice | null {
  if (!("speechSynthesis" in window)) return null;
  const here = window.speechSynthesis.getVoices().filter((v) => v.localService && v.lang.toLowerCase().startsWith("en"));
  return here.find((v) => v.lang.replace("_", "-") === "en-IN") ?? here[0] ?? null;
}

/** Money and codes as a person would say them. */
export function spoken(text: string): string {
  return text
    .replace(/₹\s?([0-9,]+(?:\.[0-9]+)?)/g, (_, n: string) => `${amountWords(Number(n.replace(/,/g, "")))} rupees`)
    .replace(/\s*\((?:POL-[^)]*|clause[^)]*)\)/g, "")
    .replace(/\bEMI\b/g, "E M I");
}

function amountWords(n: number): string {
  const short = (x: number) => String(Math.round(x * 100) / 100);
  if (n >= 1_00_00_000) return `${short(n / 1_00_00_000)} crore`;
  if (n >= 1_00_000) return `${short(n / 1_00_000)} lakh`;
  return String(Math.round(n));
}

export function hush(): void {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}

/** Read it out. Returns false when no voice is installed here. */
export function say(text: string, onEnd: () => void = () => {}): boolean {
  const voice = localVoice();
  if (!voice) return false;
  hush();
  const u = new SpeechSynthesisUtterance(spoken(text));
  u.voice = voice;
  u.lang = voice.lang;
  u.onend = onEnd;
  u.onerror = onEnd;
  window.speechSynthesis.speak(u);
  return true;
}
