// The money circle (UI guide v2, page 15): the parties of a circular-trading cycle as boxes in one row, the money
// moving right from the applicant and coming back underneath. Props match the API field FindingView.money_circle
// (MoneyCircleView). amount_paise is the money that went round in all trips together, not the amount of one leg, so it
// is said once, on the way back, and never written on a single step; elapsed_days is one trip, first hop to last.
// `sentence` is the finding's own text, shown instead of the drawing when it cannot be drawn (fewer than 2 or more
// than 5 parties, or more than one party marked as the applicant). With no party marked as the applicant the circle
// is still drawn, as Party A, B, C in the order sent. Colours and fonts come from token names in styles/summary.css,
// never from a colour here. Party labels come from documents and stay plain text (React text nodes).
// `other_sets_fit` (S3): true means other payments fit the same circle too, so the circle says so and asks for the
// bills. False (only one set fits) and null or not sent (it could not be checked) say nothing: never "only one".
import { useId } from "react";

import { formatInr } from "../../lib/formatInr";
import { titleName } from "../../lib/names";

export interface MoneyCircleParty {
  label: string;
  is_applicant: boolean;
}

export interface MoneyCircleData {
  parties: MoneyCircleParty[];
  amount_paise: number | string;
  elapsed_days: number;
  trips?: number | null;
  other_sets_fit?: boolean | null;
}

export interface MoneyCircleProps extends MoneyCircleData {
  sentence: string;
}

/** Money as pages 15 and 16 show it: Indian grouping, and ".00" left off when there are no paise. */
export function rupeesText(paise: number | string): string {
  return formatInr(paise).replace(/\.00$/, "");
}

export const MIN_PARTIES = 2;
export const MAX_PARTIES = 5;

export interface CircleBox {
  name: string;
  label: string;
}

const APPLICANT = "The applicant";
const letter = (i: number) => `Party ${String.fromCharCode(65 + i)}`;

/** The boxes in drawing order, starting at the applicant when one is marked; null when the circle cannot be drawn. */
export function circleBoxes(parties: MoneyCircleParty[]): CircleBox[] | null {
  if (parties.length < MIN_PARTIES || parties.length > MAX_PARTIES) return null;
  const applicants = parties.filter((p) => p.is_applicant).length;
  if (applicants > 1) return null;
  if (applicants === 0) return parties.map((p, i) => ({ name: letter(i), label: p.label }));
  const start = parties.findIndex((p) => p.is_applicant);
  const ordered = [...parties.slice(start), ...parties.slice(0, start)];
  return ordered.map((p, i) => ({ name: i === 0 ? APPLICANT : letter(i), label: p.label }));
}


/** Where the money comes back to: "the applicant", or "Party A" when no party is marked as the applicant. */
function homeOf(boxes: CircleBox[]): string {
  const first = boxes[0];
  return first === undefined || first.name === APPLICANT ? "the applicant" : first.name;
}

export function daysText(days: number): string {
  return days === 1 ? "1 day" : `${days} days`;
}

function named(box: CircleBox): string {
  const name = box.name === APPLICANT ? "the applicant" : box.name;
  return box.label ? `${name} (${titleName(box.label)})` : name;
}

/** The way back in words: the total for all trips (never one step's amount), and the days of one trip. */
export function backText(amount: string, days: number, trips: number | null | undefined, home = "the applicant"): string {
  if (trips === 1) return `${amount} went round once and came back to ${home} in ${daysText(days)}`;
  if (trips !== null && trips !== undefined && trips > 1) {
    return `${amount} in all trips (${trips} trips); one trip took ${daysText(days)}`;
  }
  return `${amount} in all trips; one trip took ${daysText(days)}`;
}

/** The text alternative: the whole circle in order, then the way back. */
export function circleDescription(boxes: CircleBox[], back: string): string {
  const [first, ...rest] = boxes;
  if (first === undefined) return "";
  const steps = rest.map((b) => named(b)).join(", then to ");
  return `Money went from ${named(first)} to ${steps}, and came back to ${homeOf(boxes)}. ${back}.`;
}

// Geometry in viewBox units. The drawing scales to the width of its box.
const VIEW_W = 840;
const BOX_H = 52;
const TOP = 8;
const BACK_DROP = 44;
const MONO_CHAR = 7.3; // width of one 12 px Plex Mono character, for shortening a long label

/** Box width for 2 to 5 parties: narrower boxes when there are more of them. */
function boxWidth(n: number): number {
  return n <= 2 ? 160 : n === 3 ? 160 : n === 4 ? 120 : 100;
}

/** Shortened in the middle: labels often share a start ("SYN-PARTY-…") and differ at the end, so the end stays. */
function shorten(label: string, boxWidth: number): string {
  const fits = Math.floor((boxWidth - 12) / MONO_CHAR);
  if (label.length <= fits) return label;
  const head = Math.max(1, Math.floor((fits - 1) * 0.3));
  const tail = Math.max(1, fits - 1 - head);
  return `${label.slice(0, head)}…${label.slice(label.length - tail)}`;
}

/** The two lines of a box: the name first when the label is a name, otherwise "Party B" first and the id under it. */
function boxWords(box: CircleBox, boxW: number): [string, string] {
  const name = titleName(box.label);
  return name !== box.label
    ? [shorten(name, boxW), box.name === APPLICANT ? "the applicant" : box.name]
    : [box.name, shorten(box.label, boxW)];
}

export const OTHER_SETS_FIT = "Other payments also fit this pattern. Ask for the bills.";

export function MoneyCircle({ other_sets_fit, ...circle }: MoneyCircleProps) {
  const note = other_sets_fit === true ? <p className="money-circle-sentence">{OTHER_SETS_FIT}</p> : null;
  return (
    <>
      <CircleDrawing {...circle} />
      {note}
    </>
  );
}

function CircleDrawing({ parties, amount_paise, elapsed_days, trips, sentence }: MoneyCircleProps) {
  const rawId = useId();
  const boxes = circleBoxes(parties);
  if (boxes === null) return <p className="money-circle-sentence">{sentence}</p>;

  const head = `money-circle-head-${rawId.replace(/[^A-Za-z0-9_-]/g, "")}`;
  const back = backText(rupeesText(amount_paise), elapsed_days, trips, homeOf(boxes));
  const n = boxes.length;
  const boxW = boxWidth(n);
  const gap = (VIEW_W - n * boxW) / (n - 1);
  const left = (i: number) => i * (boxW + gap);
  const top = TOP;
  const midY = top + BOX_H / 2;
  const bottom = top + BOX_H;
  const backY = bottom + BACK_DROP;
  const firstCx = boxW / 2;
  const lastCx = left(n - 1) + boxW / 2;

  return (
    <svg
      className="money-circle"
      viewBox={`0 0 ${VIEW_W} ${backY + 4}`}
      role="img"
      aria-label={circleDescription(boxes, back)}
    >
      <defs>
        <marker id={head} viewBox="0 0 8 8" refX="8" refY="4" markerWidth="8" markerHeight="8" orient="auto">
          <path className="money-circle__head" d="M0,0 L8,4 L0,8 z" />
        </marker>
      </defs>
      {boxes.map((box, i) => {
        const [title, under] = boxWords(box, boxW);
        return (
          <g key={i}>
            <title className="money-circle__title">{box.label ? `${box.name}: ${box.label}` : box.name}</title>
            <rect className="money-circle__box" x={left(i) + 0.5} y={top + 0.5} width={boxW - 1} height={BOX_H - 1} />
            <text className="money-circle__name" x={left(i) + boxW / 2} y={top + 22} textAnchor="middle">
              {title}
            </text>
            <text className="money-circle__label" x={left(i) + boxW / 2} y={top + 40} textAnchor="middle">
              {under}
            </text>
          </g>
        );
      })}
      {boxes.slice(1).map((_, i) => (
        <line
          key={`step-${i}`}
          className="money-circle__flow"
          x1={left(i) + boxW}
          y1={midY}
          x2={left(i + 1) - 1}
          y2={midY}
          markerEnd={`url(#${head})`}
        />
      ))}
      <path
        className="money-circle__flow"
        d={`M${lastCx},${bottom} V${backY} H${firstCx} V${bottom + 1}`}
        markerEnd={`url(#${head})`}
      />
      <text className="money-circle__back" x={(firstCx + lastCx) / 2} y={backY - 8} textAnchor="middle">
        {back}
      </text>
    </svg>
  );
}
