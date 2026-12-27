// A page of a document inside the proof card: cut to the marked row, or whole. The server draws the page and marks the
// row (components/PageViewer.tsx reads the same picture); this file only finds that mark in the picture and shows the
// part around it. When the mark cannot be found, the whole page is shown: a wrong cut would be worse than none.
import { type CSSProperties, useEffect, useState } from "react";

import { type ApiError, toApiError } from "../errors";
import { Loader } from "../ui";
import { ErrorNotice } from "./common";
import type { PageClient } from "./PageViewer";

/** A part of the picture, in its own pixels. */
export interface Band {
  top: number;
  height: number;
}
interface Cut {
  width: number;
  height: number;
  bands: Band[];
}
type State = { kind: "loading" } | { kind: "none" } | { kind: "error"; error: ApiError } | { kind: "ready"; url: string; cut: Cut | null };

const MARK = [232, 87, 42]; // the outline the server draws (ingestion/page_image.py)
const ROWS_AFTER = 3;

/** The column headings and the rows around the mark; null when the picture has no mark. `data` is RGBA. */
export function cutBands(data: Uint8ClampedArray, width: number, height: number): Band[] | null {
  const at = (x: number, y: number) => (y * width + x) * 4;
  const marked = (y: number) => MARK.every((c, i) => data[at(3, y) + i] === c);
  const ink = (y: number) => {
    let dark = 0;
    for (let x = 0; x < width; x += 2) if ((data[at(x, y)] ?? 255) < 140 && (data[at(x, y) + 2] ?? 255) < 160) dark += 2;
    return dark / width;
  };
  let first = 0;
  while (first < height && !marked(first)) first += 1;
  if (first === height) return null;
  let last = first;
  while (last + 1 < height && marked(last + 1)) last += 1;
  const row = Math.max(last - first, 36);
  const blank = (y: number) => ink(y) === 0;
  const snap = (y: number, step: number, end: number) => {
    let to = y;
    while (to !== end && !blank(to)) to += step;
    return to;
  };
  let top = snap(Math.max(0, first - row - 4), -1, 0);
  const bottom = snap(Math.min(height - 1, last + ROWS_AFTER * row), 1, height - 1);
  // The heading: the words on top of the first long line of the table that has words close above it.
  for (let y = 0; y < top; y += 1) {
    if (ink(y) < 0.6) continue;
    let words = y - 1;
    while (words > 0 && blank(words)) words -= 1;
    if (words === 0 || y - words > 24 || ink(words) >= 0.6) continue;
    const from = Math.max(0, snap(words, -1, 0) - 6);
    if (y + 8 >= top) top = from;
    else return [{ top: from, height: y + 4 - from }, { top, height: bottom - top }];
    break;
  }
  return [{ top, height: bottom - top }];
}

async function readCut(blob: Blob): Promise<Cut | null> {
  if (typeof createImageBitmap !== "function") return null;
  try {
    const picture = await createImageBitmap(blob);
    const canvas = document.createElement("canvas");
    canvas.width = picture.width;
    canvas.height = picture.height;
    const context = canvas.getContext("2d");
    if (!context) return null;
    context.drawImage(picture, 0, 0);
    const { data, width, height } = context.getImageData(0, 0, canvas.width, canvas.height);
    const bands = cutBands(data, width, height);
    return bands && { width, height, bands };
  } catch {
    return null; // the whole page is shown
  }
}

export function PageCut({
  client,
  caseId,
  docId,
  page,
  evId,
  title,
  whole,
  onCut,
}: {
  client: PageClient;
  caseId: string;
  docId: string;
  page: number;
  evId: string;
  title: string;
  whole: boolean;
  /** Whether the row was found, so that the card can offer the whole page. */
  onCut: (found: boolean) => void;
}) {
  const [state, setState] = useState<State>({ kind: "loading" });
  useEffect(() => {
    let active = true;
    const left = new AbortController();
    let url: string | null = null;
    setState({ kind: "loading" });
    onCut(false);
    client
      .getDocumentPage(caseId, docId, page, evId, left.signal)
      .then(async (picture) => {
        const cut = picture.marked ? await readCut(picture.blob) : null;
        if (!active) return;
        url = URL.createObjectURL(picture.blob);
        setState({ kind: "ready", url, cut });
        onCut(cut !== null);
      })
      .catch((err: unknown) => {
        if (!active) return;
        const error = toApiError(err);
        setState(error.code === "E-API-005" ? { kind: "none" } : { kind: "error", error });
      });
    return () => {
      active = false;
      left.abort();
      if (url !== null) URL.revokeObjectURL(url);
    };
  }, [client, caseId, docId, page, evId, onCut]);

  if (state.kind === "loading") return <div className="proof-paper proof-paper-wait"><Loader size={96}>Opening the page…</Loader></div>;
  if (state.kind === "none") return <p className="proof-text" role="alert">There is no page to show for this document.</p>;
  if (state.kind === "error") return <div className="proof-text"><ErrorNotice error={state.error} /></div>;
  const { cut, url } = state;
  if (cut === null || whole) {
    return <div className={cut ? "proof-paper" : "proof-paper proof-paper-whole"}><img src={url} alt={`${title}, page ${page}`} /></div>;
  }
  return (
    <div className="proof-paper" role="img" aria-label={`The marked row in ${title}, page ${page}`}>
      {cut.bands.map((band) => (
        <div key={band.top} className="proof-cut" style={{ aspectRatio: `${cut.width} / ${band.height}` } as CSSProperties}>
          <img src={url} alt="" style={{ top: `${(-band.top / band.height) * 100}%` }} />
        </div>
      ))}
    </div>
  );
}
