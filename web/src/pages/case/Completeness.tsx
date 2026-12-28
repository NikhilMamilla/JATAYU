// K5: how complete the file is, apart from how good it is. "11 of 15 rules could be checked", then each rule that could
// not be, with the paper that would let it be checked. It counts rules that were checked, passed or failed alike. It is
// not a score, it is not the risk grade, and it never says that a case is good or bad: that is for the grade and the
// rules. Built only from the outcome of each rule in the packet (UNKNOWN = could not be checked) and from the list of
// papers received; the papers each rule needs are in RULE_PAPERS below.
import type { PolicyResultView } from "../../api/types";
import { type CaseDocType, documentName } from "../../lib/documents";
import { ruleWords } from "../../lib/words";
import { Box, Chip } from "../../ui";

interface Needs {
  /** The kinds of paper the rule's fact is read from. */
  papers: readonly CaseDocType[];
  /** What would let the rule be checked, in one sentence. */
  detail: string;
}

/**
 * Which paper each rule's fact comes from. Taken from how the facts are made (agents/policy/case_facts.py): a rule is
 * UNKNOWN when its fact cannot be made. tests/policy/test_completeness_papers.py fails when a rule of the policy has
 * no line here, so a new rule cannot be left out.
 */
export const RULE_PAPERS: Readonly<Record<string, Needs>> = {
  "POL-AMT-001": { papers: ["LOAN_APPLICATION"], detail: "The loan application, so that there is an amount to check." },
  "POL-TEN-001": { papers: ["LOAN_APPLICATION"], detail: "The loan application, so that there is a time to check." },
  "POL-DSCR-001": { papers: ["FINANCIAL_STATEMENTS", "LOAN_APPLICATION"], detail: "The financial statements and the loan application, so that the cash left to repay can be worked out." },
  "POL-BNC-001": { papers: ["BANK_STATEMENT"], detail: "The bank statements of the last 6 months, with no month missing." },
  "POL-KYC-001": { papers: ["KYC"], detail: "The KYC record." },
  "POL-UDY-001": { papers: ["UDYAM"], detail: "The Udyam certificate." },
  "POL-SEC-001": { papers: ["UDYAM"], detail: "The Udyam certificate, with the code of the business type." },
  "POL-RSK-001": { papers: ["BANK_STATEMENT", "FINANCIAL_STATEMENTS", "KYC", "UDYAM", "LOAN_APPLICATION", "GST_RETURN_3B"], detail: "Every required paper, so that a risk grade can be worked out." },
  "POL-FRD-001": { papers: ["BANK_STATEMENT", "GST_RETURN_3B"], detail: "The bank statements and the GST returns: the fraud check compares them." },
  "POL-VIN-001": { papers: ["LOAN_APPLICATION"], detail: "The loan application, with the date the business started." },
  "POL-BUR-001": { papers: ["BUREAU_REPORT"], detail: "The credit bureau report." },
  "POL-BUR-002": { papers: ["BUREAU_REPORT"], detail: "The credit bureau report, with its date." },
  "POL-REC-001": { papers: ["GST_RETURN_3B", "BANK_STATEMENT"], detail: "The GST returns and the bank statements: they are compared with each other." },
  "POL-CSH-001": { papers: ["BANK_STATEMENT"], detail: "The bank statements." },
  "POL-CON-001": { papers: ["BANK_STATEMENT"], detail: "The bank statements." },
};

const UNLISTED = "This rule is not in the list of papers. Open the Rules tab to see what is missing.";

/** What the rules say about completeness: how many could be checked and which could not. Passed or failed both count as checked. */
export function completeness(results: readonly PolicyResultView[]) {
  const notChecked = results.filter((r) => r.outcome === "UNKNOWN");
  // Hard rules first, then soft ones; the policy's own order inside each.
  const ordered = [...notChecked.filter((r) => r.rule_kind === "HARD"), ...notChecked.filter((r) => r.rule_kind !== "HARD")];
  return { total: results.length, checked: results.length - notChecked.length, notChecked: ordered };
}

export const NO_RULES = "No rules have been run on this case yet.";
export const ALL_CHECKED_NOTE = "Every rule could be checked. This does not say that they passed: see the rules.";
export const NOT_A_SCORE = "This counts the rules that could be checked. It is not a score and not the risk grade.";

/** The papers a rule needs that were not received; null when the list of papers has not loaded. */
function notReceived(needs: Needs, documents: readonly string[] | null): CaseDocType[] | null {
  if (documents === null) return null;
  const here = new Set(documents);
  return needs.papers.filter((p) => !here.has(p));
}

export function Completeness({ results, documents }: { results: readonly PolicyResultView[]; documents: readonly string[] | null }) {
  const c = completeness(results);
  return (
    <div className="rs-complete">
      <Box title="How much could be checked">
        {c.total === 0 ? (
          <p className="rs-none">{NO_RULES}</p>
        ) : (
          <>
            <p className="rs-headline">
              {c.checked} of {c.total} {c.total === 1 ? "rule" : "rules"} could be checked.
            </p>
            <p className="muted rs-note">{NOT_A_SCORE}</p>
            {c.notChecked.length === 0 ? (
              <p className="rs-none">{ALL_CHECKED_NOTE}</p>
            ) : (
              <>
                <h3 className="rs-subtitle">{c.notChecked.length === 1 ? "The rule that could not be checked" : "The rules that could not be checked"}</h3>
                <ul className="rs-list rs-missing-papers">
                  {c.notChecked.map((r) => {
                    const needs = RULE_PAPERS[r.rule_id];
                    const absent = needs ? notReceived(needs, documents) : null;
                    return (
                      <li key={r.rule_id}>
                        <Chip tone="warn" icon="circle-help">
                          {r.rule_kind === "HARD" ? "Hard rule" : "Soft rule"}
                        </Chip>
                        <span className="rs-text">
                          <strong>{ruleWords(r.rule_id)}.</strong> {needs ? needs.detail : UNLISTED}
                          {absent !== null && absent.length > 0 && ` Not received: ${absent.map(documentName).join(", ")}.`}
                          {absent !== null && absent.length === 0 && " These papers are here, so the check could not read enough from them, or it has not run."}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
            {documents === null && c.notChecked.length > 0 && <p className="muted rs-note">The list of papers has not loaded, so it is not said which of them are missing.</p>}
          </>
        )}
      </Box>
    </div>
  );
}
