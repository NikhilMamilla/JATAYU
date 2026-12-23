// The money circle (UI guide v2, page 15): the parties of a circular-trading cycle as boxes in one row, the money
// moving right from the applicant and coming back underneath. Props match the API field FindingView.money_circle;
// `sentence` is the finding's own text, shown instead of the drawing when it cannot be drawn (fewer than 2 or more
// than 5 parties, or not exactly one applicant). Colours and fonts come from token names in styles/summary.css,
// never from a colour here. Party labels come from documents and stay plain text (React text nodes).
import { useId } from "react";

import { formatInr } from "../../lib/formatInr";

export interface MoneyCircleParty {
  label: string;
  is_applicant: boolean;
}

export interface MoneyCircleData {
  parties: MoneyCircleParty[];
  amount_paise: number | string;
  elapsed_days: number;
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

/** The boxes in drawing order, starting at the applicant; null when the circle cannot be drawn. */
export function circleBoxes(parties: MoneyCircleParty[]): CircleBox[] | null {
  if (parties.length < MIN_PARTIES || parties.length > MAX_PARTIES) return null;
  if (parties.filter((p) => p.is_applicant).length !== 1) return null;
  const start = parties.findIndex((p) => p.is_applicant);
  const ordered = [...parties.slice(start), ...parties.slice(0, start)];
  return ordered.map((p, i) => ({ name: i === 0 ? "The applicant" : `Party ${String.fromCharCode(65 + i)}`, label: p.label }));
}

export function daysText(days: number): string {
  return days === 1 ? "1 day" : `${days} days`;
}

function named(box: CircleBox, first: boolean): string {
  const name = first ? "the applicant" : box.name;
  return box.label ? `${name} (${box.label})` : name;
}

/** The text alternative: the whole circle in order, as one sentence. */
export function circleDescription(boxes: CircleBox[], amount: string, days: number): string {
  const [first, ...rest] = boxes;
  if (first === undefined) return "";
  const steps = rest.map((b) => named(b, false)).join(", then to ");
  return (
    `Money went from ${named(first, true)} to ${steps}, and came back to the applicant: ` +
    `${amount} at each step, ${daysText(days)} in all.`
  );
}

// Geometry in viewBox units. The drawing scales to the width of its box.
const VIEW_W = 840;
const BOX_H = 52;
const TOP = 8;
const TOP_RAISED = 26; // room above the boxes for amounts too wide for their gap
const BACK_DROP = 44;
const MONO_CHAR = 7.3; // width of one 12 px Plex Mono character, for shortening a long label

/** Box width for 2 to 5 parties: narrower boxes leave room for the amount between them. */
function boxWidth(n: number): number {
  return n <= 2 ? 160 : n === 3 ? 140 : n === 4 ? 120 : 100;
}

function shorten(label: string, boxWidth: number): string {
  const fits = Math.floor((boxWidth - 12) / MONO_CHAR);
  return label.length <= fits ? label : `${label.slice(0, Math.max(1, fits - 1))}…`;
}

export function MoneyCircle({ parties, amount_paise, elapsed_days, sentence }: MoneyCircleProps) {
  const rawId = useId();
  const boxes = circleBoxes(parties);
  if (boxes === null) return <p className="money-circle-sentence">{sentence}</p>;

  const head = `money-circle-head-${rawId.replace(/[^A-Za-z0-9_-]/g, "")}`;
  const amount = rupeesText(amount_paise);
  const n = boxes.length;
  const boxW = boxWidth(n);
  const gap = (VIEW_W - n * boxW) / (n - 1);
  const left = (i: number) => i * (boxW + gap);
  const amountFits = amount.length * MONO_CHAR <= gap - 8;
  const top = amountFits ? TOP : TOP_RAISED;
  const amountY = amountFits ? top + BOX_H / 2 - 8 : top - 8; // over the arrow, or above the boxes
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
      aria-label={circleDescription(boxes, amount, elapsed_days)}
    >
      <defs>
        <marker id={head} viewBox="0 0 8 8" refX="8" refY="4" markerWidth="8" markerHeight="8" orient="auto">
          <path className="money-circle__head" d="M0,0 L8,4 L0,8 z" />
        </marker>
      </defs>
      {boxes.map((box, i) => (
        <g key={i}>
          <title className="money-circle__title">{box.label ? `${box.name}: ${box.label}` : box.name}</title>
          <rect className="money-circle__box" x={left(i) + 0.5} y={top + 0.5} width={boxW - 1} height={BOX_H - 1} />
          <text className="money-circle__name" x={left(i) + boxW / 2} y={top + 22} textAnchor="middle">
            {box.name}
          </text>
          <text className="money-circle__label" x={left(i) + boxW / 2} y={top + 40} textAnchor="middle">
            {shorten(box.label, boxW)}
          </text>
        </g>
      ))}
      {boxes.slice(1).map((_, i) => (
        <g key={`step-${i}`}>
          <line
            className="money-circle__flow"
            x1={left(i) + boxW}
            y1={midY}
            x2={left(i + 1) - 1}
            y2={midY}
            markerEnd={`url(#${head})`}
          />
          <text className="money-circle__amount" x={left(i) + boxW + gap / 2} y={amountY} textAnchor="middle">
            {amount}
          </text>
        </g>
      ))}
      <path
        className="money-circle__flow"
        d={`M${lastCx},${bottom} V${backY} H${firstCx} V${bottom + 1}`}
        markerEnd={`url(#${head})`}
      />
      <text className="money-circle__back" x={(firstCx + lastCx) / 2} y={backY - 8} textAnchor="middle">
        {`${amount} back to the applicant, ${daysText(elapsed_days)} in all`}
      </text>
    </svg>
  );
}
