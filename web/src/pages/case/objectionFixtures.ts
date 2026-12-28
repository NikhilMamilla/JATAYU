// Objections made up for the tests of the count and the red flags. Not a test file.
import type { ObjectionView } from "../../api/types";

let n = 0;
export function objection(over: Partial<ObjectionView> = {}): ObjectionView {
  n += 1;
  return {
    objection_id: `OBJ-${n}`,
    code: "CHK_POLICY_HARD",
    severity: "CRITICAL",
    blocker_class: "HARD",
    status: "OPEN",
    owner_agent: "challenger",
    text: `Something number ${n} is wrong.`,
    ev_ids: [`ev:AAAAAA:T:p001:r${String(n).padStart(3, "0")}`],
    ...over,
  } as ObjectionView;
}

export const many = (count: number, over: Partial<ObjectionView> = {}) => Array.from({ length: count }, () => objection(over));

