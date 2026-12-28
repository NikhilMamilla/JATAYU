// A hard rule that FAILED and a hard rule that could NOT BE CHECKED both block the loan, but they are not the same
// thing to say. "Did not pass" is true only of a rule that was checked and failed. A rule whose outcome is UNKNOWN
// (a fact was missing) could not be checked, and the screen says that. These words come from the outcome in the
// policy results; the stored objection text is not changed.
import type { PolicyResultView } from "../api/types";
import { ruleWords } from "./words";

type Outcome = Pick<PolicyResultView, "rule_id" | "outcome">;

const hardRules = (n: number) => (n === 1 ? "a hard rule" : `${n} hard rules`);
const names = (rules: readonly Outcome[]) => rules.map((r) => ruleWords(r.rule_id)).join(", ");

/** Only a rule that was checked and failed. Anything else that blocks (UNKNOWN) was not checked. */
export const didNotPass = (r: Outcome) => r.outcome === "FAIL";

/**
 * The hard rules that block, in one sentence that starts with a capital letter and ends with a full stop.
 * Only failed: "A hard rule did not pass: A." Only not checked: "A hard rule could not be checked: B."
 * Both: "1 hard rule did not pass: A. 1 could not be checked: B." Pass only the rules that block (not PASS).
 * `withNames` false leaves the rule names out, for a short line.
 */
export function hardStopSentence(blocks: readonly Outcome[], withNames = true): string {
  const failed = blocks.filter(didNotPass);
  const unchecked = blocks.filter((r) => !didNotPass(r));
  const tail = (list: readonly Outcome[]) => (withNames ? `: ${names(list)}` : "");
  if (unchecked.length === 0) return `${cap(hardRules(failed.length))} did not pass${tail(failed)}.`;
  if (failed.length === 0) return `${cap(hardRules(unchecked.length))} could not be checked${tail(unchecked)}.`;
  const count = (n: number) => (n === 1 ? "1 hard rule" : `${n} hard rules`);
  return `${count(failed.length)} did not pass${tail(failed)}. ${unchecked.length} could not be checked${tail(unchecked)}.`;
}

const cap = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** The same sentence with a small first letter, to follow "because". */
export const hardStopClause = (blocks: readonly Outcome[], withNames = true) => {
  const text = hardStopSentence(blocks, withNames);
  return text.charAt(0).toLowerCase() + text.slice(1);
};
