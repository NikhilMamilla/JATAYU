// The ONE function that turns integer paise into an Indian-rupee display string.
// The UI never computes financial figures; it only formats what the API sends.
// Accepts integer paise as a string ("-1234"), a safe integer number, or a bigint.
// Throws RangeError for anything that is not an integer (no rounding ever happens).

const INTEGER = /^-?\d+$/;

function toPaise(value: string | number | bigint): bigint {
  if (typeof value === "bigint") return value;
  if (typeof value === "number") {
    if (!Number.isSafeInteger(value)) {
      throw new RangeError("formatInr expects integer paise (got a non-integer or unsafe number)");
    }
    return BigInt(value);
  }
  if (!INTEGER.test(value)) {
    throw new RangeError("formatInr expects integer paise as digits");
  }
  return BigInt(value);
}

/** 123456789 -> "₹12,34,567.89" (Indian grouping: last three digits, then groups of two). */
export function formatInr(paise: string | number | bigint): string {
  let amount = toPaise(paise);
  const negative = amount < 0n;
  if (negative) amount = -amount;
  const rupees = (amount / 100n).toString();
  const fraction = (amount % 100n).toString().padStart(2, "0");
  const lastThree = rupees.slice(-3);
  const rest = rupees.slice(0, -3);
  const grouped = rest ? `${rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",")},${lastThree}` : lastThree;
  return `${negative ? "-" : ""}₹${grouped}.${fraction}`;
}

/** Like formatInr, but an amount the API does not know yet (null) is shown as an em dash. */
export function formatInrOrDash(paise: string | number | bigint | null | undefined): string {
  return paise === null || paise === undefined ? "—" : formatInr(paise);
}
