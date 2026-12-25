import { expect, it } from "vitest";

import type { IdentifiedView } from "../../api/types";
import { likelyBusiness, type Paper, slotOf, usable, withRoles } from "./intake";
import { warningWords } from "./IntakeShelf";

const paper = (id: number, doc_type: string, name?: string, more: Partial<IdentifiedView> = {}): Paper => ({ id, fileName: `${id}.pdf`, blob: new Blob(), state: "read", found: { doc_type, sure: true, points: 90, next_points: 0, warnings: [], name, ...more } as IdentifiedView });

it("takes the business from the papers, not from a bank statement of somebody else", () => {
  expect(likelyBusiness([paper(1, "BANK_STATEMENT", "KAVYA AGENCIES"), paper(2, "KYC", "SAMPURNA FOODS")])).toBe("Sampurna Foods");
  expect(likelyBusiness([paper(1, "BANK_STATEMENT", "KAVYA AGENCIES")])).toBeNull();
});

it("knows the applicant's own statement by the name printed on it", () => {
  const roles = withRoles([paper(1, "BANK_STATEMENT", "KAVYA AGENCIES"), paper(2, "BANK_STATEMENT", "Sampurna  Foods.")], "Sampurna Foods").map((p) => p.role);
  expect(roles).toEqual(["RELATED_ENTITY", "APPLICANT"]);
});

it("hands a statement in another name in as the business claims it, so the agents can object", () => {
  const [p] = withRoles([paper(1, "BANK_STATEMENT", "SUNDAR EXPORTS")], "Sampurna Foods");
  expect(slotOf(p as Paper, "Sampurna Foods").bankSlot).toMatchObject({ role: "APPLICANT", holder: "Sampurna Foods" });
});

it("never sends in a file it is not sure of", () => {
  expect(usable(paper(1, "KYC", "A", { sure: false }))).toBe(false);
  expect(usable(paper(1, "UNKNOWN"))).toBe(false);
});

it("says each warning once, in words", () => {
  expect(warningWords(["HIDDEN_TEXT_WHITE", "HIDDEN_TEXT_TINY", "SOMETHING_NEW"])).toEqual(["Holds text people can't see", "Looks changed after it was made"]);
});
