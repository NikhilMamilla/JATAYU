// K3: the most serious things first, at the top of the Summary tab. In this order: a hard rule that failed or could not
// be checked, an open objection that blocks the loan, a serious fraud finding, a paper that is missing. It is built only
// from the structured data of the packet: the sentences are the ones the rest of the app already shows (rule names,
// objection sentences, finding sentences, document names), and no new sentence is made up. Each line opens the tab or
// the evidence it comes from. With nothing to show it says so, and never says "safe" or "clean".
import type { FindingView, ObjectionView, PolicyResultView, WorkflowView } from "../../api/types";
import { missingKinds } from "../../lib/documents";
import { findingSentence, objectionSentence, ruleWords } from "../../lib/words";
import { Box, Chip, type ChipTone, type IconName, SourceChip } from "../../ui";
import { evidenceWord } from "../EvidencePanel";
import type { CaseTab } from "./types";

export type FlagTier = 1 | 2 | 3 | 4;

export interface Flag {
  key: string;
  tier: FlagTier;
  /** The word on the chip. The colour and the icon only repeat it. */
  word: string;
  tone: ChipTone;
  icon: IconName;
  text: string;
  /** More than one objection with the same sentence: how many. */
  count?: number;
  /** Where the line leads: a tab of the case, or the evidence it comes from. */
  tab?: CaseTab;
  evIds?: string[];
}

export interface FlagInput {
  policy_results: readonly PolicyResultView[];
  objections: readonly ObjectionView[];
  findings: readonly FindingView[];
  /** The document types received; null when the list of papers has not come, so no paper is called missing. */
  documents: readonly string[] | null;
}

export const NOTHING_BLOCKS = "No blocking problem found. Read the findings before you decide.";
export const PAPERS_UNKNOWN = "The list of papers has not loaded, so missing papers were not checked.";

const SEVERITY_WORDS: Record<string, string> = { CRITICAL: "Critical", HIGH: "High" };
const TAB_WORDS: Partial<Record<CaseTab, string>> = { rules: "Open the rules", objections: "Open the objections", documents: "Open the documents" };

/** Failed before not checked, then by rule id. */
const OUTCOME_RANK: Record<PolicyResultView["outcome"], number> = { FAIL: 0, UNKNOWN: 1, PASS: 2 };

export function redFlags(input: FlagInput): Flag[] {
  const flags: Flag[] = [];

  const rules = input.policy_results
    .filter((r) => r.rule_kind === "HARD" && r.outcome !== "PASS")
    .sort((a, b) => OUTCOME_RANK[a.outcome] - OUTCOME_RANK[b.outcome] || a.rule_id.localeCompare(b.rule_id));
  for (const r of rules) {
    const failed = r.outcome === "FAIL";
    flags.push({
      key: `rule-${r.rule_id}`,
      tier: 1,
      word: failed ? "Failed" : "Not checked",
      tone: failed ? "stop" : "warn",
      icon: failed ? "x" : "circle-help",
      text: ruleWords(r.rule_id),
      tab: "rules",
    });
  }

  // An objection that only says "the hard rule did not pass" is the rule above: it is not shown twice.
  const grouped = new Map<string, Flag>();
  for (const o of input.objections) {
    if (o.status !== "OPEN" || o.blocker_class !== "HARD" || o.code === "CHK_POLICY_HARD") continue;
    const text = objectionSentence(o.text, input.policy_results);
    const key = `objection-${o.code}-${text}`;
    const seen = grouped.get(key);
    if (seen) seen.count = (seen.count ?? 1) + 1;
    else grouped.set(key, { key, tier: 2, word: "Blocks the loan", tone: "stop", icon: "octagon-alert", text, count: 1, tab: "objections" });
  }
  flags.push(...grouped.values());

  const serious = input.findings
    .filter((f) => f.agent === "fraud" && (f.severity === "CRITICAL" || f.severity === "HIGH"))
    .sort((a, b) => Number(a.severity === "HIGH") - Number(b.severity === "HIGH"));
  for (const f of serious) {
    flags.push({
      key: `finding-${f.finding_id}`,
      tier: 3,
      word: SEVERITY_WORDS[f.severity] ?? f.severity,
      tone: f.severity === "CRITICAL" ? "stop" : "warn",
      icon: "triangle-alert",
      text: findingSentence(f.text),
      evIds: f.ev_ids,
    });
  }

  if (input.documents !== null) {
    for (const kind of missingKinds(input.documents)) {
      flags.push({ key: `paper-${kind.type}`, tier: 4, word: "Missing", tone: "warn", icon: "file-text", text: kind.name, tab: "documents" });
    }
  }
  return flags;
}

export function RedFlags({
  policy_results,
  objections,
  findings,
  workflow,
  onTab,
  onEvidence,
}: {
  policy_results: readonly PolicyResultView[];
  objections: readonly ObjectionView[];
  findings: readonly FindingView[];
  workflow: WorkflowView | null;
  onTab?: (tab: CaseTab) => void;
  onEvidence: (evIds: string[]) => void;
}) {
  const flags = redFlags({ policy_results, objections, findings, documents: workflow === null ? null : workflow.documents.map((d) => d.doc_type) });
  return (
    <div className="rs-flags">
      <Box title="Red flags">
        {flags.length === 0 ? (
          <p className="rs-none">{NOTHING_BLOCKS}</p>
        ) : (
          <ul className="rs-list">
            {flags.map((f) => (
              <li key={f.key}>
                <Chip tone={f.tone} icon={f.icon}>
                  {f.word}
                </Chip>
                <span className="rs-text">
                  {f.text}
                  {f.count !== undefined && f.count > 1 ? ` (${f.count} of these)` : ""}
                </span>
                {f.evIds ? (
                  <SourceChip evIds={f.evIds} noun={evidenceWord(f.evIds)} onOpen={onEvidence} />
                ) : (
                  f.tab &&
                  onTab && (
                    <button type="button" className="go" onClick={() => onTab(f.tab as CaseTab)}>
                      {TAB_WORDS[f.tab]} →
                    </button>
                  )
                )}
              </li>
            ))}
          </ul>
        )}
        {workflow === null && <p className="muted rs-note">{PAPERS_UNKNOWN}</p>}
      </Box>
    </div>
  );
}
