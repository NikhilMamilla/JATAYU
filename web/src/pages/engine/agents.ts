// What each agent is given, what it checks, what it hands on, and what happens when something is missing. Plain words
// for the agents' own design (src/saakshya/agents/*, ingestion/*). `today` says how far it is from real files.

export type Readiness = "ready" | "partly" | "next";

export interface Check {
  /** The finding or objection code this check writes, when it writes one: the steps screen uses it to show the result. */
  code?: string;
  name: string;
  how: string;
}

export interface AgentInfo {
  id: string;
  name: string;
  question: string;
  gets: string[];
  checks: Check[];
  /** What to count when it is not the checks. */
  size?: string;
  gives: string[];
  missing: string;
  today: Readiness;
  todayText: string;
}

export const READINESS: Record<Readiness, string> = {
  ready: "Same logic for real files",
  partly: "Partly ready for real files",
  next: "Next to build",
};

export function sizeText(info: AgentInfo): string {
  return info.size ?? `${info.checks.length} checks`;
}

export const FRAUD_CHECKS: Check[] = [
  { code: "CIRCULAR_TRADING", name: "Money in a circle", how: "Follows payments from party to party and looks for money that comes back. One proven circle caps the grade at E." },
  { code: "ROUND_TRIPPING", name: "Money out and back", how: "Pairs money sent to a party with a similar amount coming back from the same party within 30 days." },
  { code: "GST_BANK_MISMATCH", name: "Bank against GST", how: "Compares sales in the bank with sales in the GST return, for each period. A gap above 10% is reported." },
  { code: "MISSING_FILING", name: "GST return not filed", how: "Looks for periods with no filed return." },
  { code: "WINDOW_DRESSING", name: "Month-end show", how: "Finds months where 40% or more of the money comes in the last 3 days, and at least half of that goes back to the same parties within 5 days." },
  { code: "RELATED_PARTY", name: "Business with relatives", how: "Checks how much of the money moves between the business and people named in its KYC." },
  { code: "REVERSAL_PATTERN", name: "Payments that are undone", how: "Looks for three or more credits that are reversed later, mostly at month end." },
  { code: "POSSIBLE_SAME_PARTY", name: "Names that look alike", how: "Points out names that may be one party. It never joins them by itself." },
  { code: "UNIT_ANOMALY", name: "Wrong unit", how: "Notices when one side looks like it is in thousands or lakhs and the other in rupees." },
];

export const AGENT_INFO: AgentInfo[] = [
  {
    id: "intake",
    name: "Intake",
    question: "Can we trust this file, and what does it say?",
    gets: ["The files the officer uploaded", "What the officer says each file is"],
    checks: [
      { name: "A safe opening", how: "Each file is opened in its own process with limits on time and memory, so a harmful file cannot hurt the system." },
      { name: "Hidden text", how: "Seven rules look for text a person cannot see: white, tiny, outside the page, cut off or behind a shape." },
      { name: "Hidden orders", how: "Looks for phrases that try to give an AI instructions. A document is data here, never an order." },
      { name: "Active content", how: "Looks for scripts and files hidden inside the PDF." },
      { name: "Signs of editing", how: "Notes later revisions and the editing program. A weak sign, never a verdict." },
      { name: "The right kind of file", how: "Compares what the file looks like with what the officer said it is." },
      { name: "Every balance adds up", how: "Old balance, plus or minus the amount, must give the new balance on every row." },
    ],
    gives: ["Every figure with an address: document, page and row", "Warnings about the file"],
    missing: "With no bank statement of the business, the case stops here and says so. A file it cannot read is named, never skipped quietly.",
    today: "partly",
    todayText: "Bank statements are read in our own layout and in six column styles that Indian banks commonly print. We drew those files ourselves; no real bank's file has been tried yet. Other documents are read in our own layout only. Scans and photos are not read yet.",
  },
  {
    id: "cash_flow",
    name: "Cash flow",
    question: "How much money does this business really make?",
    gets: ["Every bank row", "The financial statements"],
    checks: [
      { name: "Only real sales", how: "Leaves out loans received, the owner's own money, own transfers, interest, reversals and returned payments." },
      { name: "No double counting", how: "If two statements of one account overlap, each payment counts once." },
      { name: "Month by month", how: "Money in, money out and what is left, for each month." },
      { name: "The cushion", how: "The average bank balance." },
      { name: "Discipline", how: "Cheque and mandate bounces, and how much arrives as cash." },
      { name: "Dependence", how: "How much of the money comes from the largest payer." },
      { name: "Cover", how: "Cash available for debt, divided by the debt to be paid." },
    ],
    gives: ["Its figures, each with the rows it was counted from", "A new total when Fraud asks for one"],
    missing: "A figure that covers only part of the period is marked as partial. One it cannot conclude stays empty.",
    today: "ready",
    todayText: "It works on rows, not on layouts, so it treats a real statement the same way once Intake has read it.",
  },
  {
    id: "fraud",
    name: "Fraud",
    question: "Is this money what it seems to be?",
    gets: ["Bank rows", "GST returns", "Names from the KYC", "Intake's warnings", "Cash flow's totals"],
    checks: FRAUD_CHECKS,
    gives: ["Findings, each with its transaction ids", "A question to Cash flow: count again without this money"],
    missing: "If it cannot check something, it says so. It never turns \"not checked\" into \"clean\".",
    today: "ready",
    todayText: "It works on rows. To follow a circle fully it needs statements of more than one account. The limits must be tuned on real cases.",
  },
  {
    id: "credit_risk",
    name: "Credit risk",
    question: "How risky is this business?",
    gets: ["Cash flow's figures", "The credit bureau report", "KYC, Udyam and the application", "The number of serious fraud findings"],
    checks: [
      { name: "Identity", how: "The PAN, GSTIN and Udyam numbers must have the right form and belong together, and the names must match." },
      { name: "The score", how: "Eleven factors, 100 points in all. Each factor has fixed bands, listed below." },
      { name: "New businesses", how: "With little credit history it uses a second card, which can never give the top grade." },
      { name: "Caps", how: "A critical fraud finding or an identity mismatch limits the grade, whatever the points." },
    ],
    gives: ["A grade from A to E, with the points behind it"],
    missing: "If too many points have no data, or a cap cannot be checked, it gives no grade.",
    today: "partly",
    todayText: "The logic is ready. The points and bands are our own and must come from a lender. For an uploaded KYC, the person is not matched yet, so an uploaded case gets no grade.",
  },
  {
    id: "policy",
    name: "Policy",
    question: "Do the bank's rules allow this loan?",
    gets: ["Facts from every agent before it", "The proposed loan, on its second pass"],
    checks: [
      { name: "Hard rules", how: "Ten rules. If one fails, or cannot be checked, the loan cannot be approved." },
      { name: "Soft rules", how: "Five rules. If one fails, the officer must look at it and answer." },
      { name: "Two passes", how: "Once before the loan is sized, and again on the loan itself." },
    ],
    size: "15 rules",
    gives: ["Passed, failed or not checked, for all 15 rules"],
    missing: "A hard rule with an unknown fact counts as failed.",
    today: "ready",
    todayText: "A lender puts its own rules in one file. A wrong file stops the system from starting.",
  },
  {
    id: "structuring",
    name: "Structuring",
    question: "Which loan can this business repay?",
    gets: ["The grade", "Cash available for debt, and the debt it already has", "The amount and time asked for"],
    checks: [
      { name: "What it can pay", how: "Divides the cash by 1.25 and takes away the loans it already pays." },
      { name: "The rate", how: "Comes from the grade." },
      { name: "The best fit", how: "Tries the allowed times and takes the largest amount that fits. It never offers more than was asked." },
      { name: "Alternatives", how: "Works out the request as asked, its own proposal, and a more careful one." },
    ],
    gives: ["One proposal, and what limited it"],
    missing: "With no grade, or when nothing fits, it proposes no loan.",
    today: "ready",
    todayText: "It is exact arithmetic, with no AI in it. The rates are our own and must come from a lender.",
  },
  {
    id: "challenger",
    name: "Challenger",
    question: "Why should we say no?",
    gets: ["Everything the other agents wrote"],
    checks: [
      { code: "CHK_POLICY_HARD", name: "A hard rule failed", how: "Nobody can answer this away." },
      { code: "CHK_CRITICAL_FINDING", name: "A critical finding is open", how: "The officer must deal with it." },
      { code: "CHK_AGENT_FAILED", name: "An agent failed", how: "Part of the analysis is missing." },
      { code: "CHK_AGENT_INCONCLUSIVE", name: "An agent could not conclude", how: "A needed figure is open." },
      { code: "CHK_GST_MISSING", name: "GST is missing", how: "Sales could not be compared." },
      { code: "CHK_MISSING_MONTHS", name: "Months are missing", how: "A figure covers only part of the period." },
      { code: "CHK_STALE_BUREAU", name: "Old credit report", how: "It may miss new loans." },
      { code: "CHK_NEAR_LIMIT", name: "Passed, but only just", how: "A hard rule is very close to its limit." },
      { code: "CHK_CONTRADICTION", name: "Two records disagree", how: "Both cannot be right." },
      { code: "CHK_SCAN_SIGNAL", name: "The file scan found something", how: "Or the scan could not finish." },
      { code: "CHK_BINDING_NOT_REQUESTED", name: "The loan was made smaller", how: "It is not what was asked for." },
      { code: "CHK_FALLBACK_USED", name: "A backup method was used", how: "The officer should know." },
    ],
    gives: ["Objections: hard ones block, the others need a written answer"],
    missing: "Missing information is itself a reason to object.",
    today: "ready",
    todayText: "It reads the other agents' results, not the files.",
  },
  {
    id: "cam_writer",
    name: "Memo",
    question: "Can the officer read it all on one page?",
    gets: ["The figures, findings, rules and proposal"],
    checks: [
      { name: "A source for every figure", how: "Each source must exist in this case." },
      { name: "No loose numbers", how: "A sentence may only show figures that an agent stored." },
      { name: "No decision words", how: "The memo may not say that the loan is approved." },
      { name: "Fail means out", how: "A sentence that fails any check is deleted, and the memo says how many were." },
    ],
    gives: ["The credit appraisal memo"],
    missing: "What could not be found is listed as a limitation.",
    today: "ready",
    todayText: "It is written by code from fixed sentences. No language model is used.",
  },
];

export interface Outcome {
  when: string;
  then: string;
  tone: "good" | "bad" | "warn";
  example?: string;
}

/** Every way a case can go, and what the system does. Examples are the prepared demo cases. */
export const OUTCOMES: Outcome[] = [
  { when: "Everything adds up", then: "The officer may approve. The system never approves by itself.", tone: "good", example: "Meruva Textiles" },
  { when: "Critical fraud is found", then: "Grade E and a failed hard rule. There is no Approve button.", tone: "bad", example: "Talari Traders" },
  { when: "The bank statement is missing", then: "Intake stops the case and asks for it.", tone: "warn", example: "Palmora Agro" },
  { when: "A fact for a hard rule is missing", then: "The rule counts as failed, so the case is blocked.", tone: "bad", example: "A case you upload today" },
  { when: "A file cannot be read", then: "It is named, and nothing is guessed from it.", tone: "warn" },
  { when: "Hidden text is in a file", then: "The Challenger objects, and the officer sees where it is.", tone: "warn" },
  { when: "The loan is too big", then: "A smaller one is proposed, with the reason.", tone: "warn" },
  { when: "No loan fits", then: "Nothing is proposed, and nothing can be approved.", tone: "bad" },
  { when: "The computer stops in the middle", then: "The work is picked up again. After the last try it is marked Interrupted, never approved.", tone: "warn", example: "Arkotti Tools" },
  { when: "The case changed while the officer was reading", then: "The approval is refused, and the officer sees the new version.", tone: "bad" },
  { when: "Someone sends an approval by hand", then: "The server applies the same rules and refuses it.", tone: "bad" },
  { when: "Someone edits the audit trail", then: "The chain check shows that an entry was changed.", tone: "bad" },
];

export interface Readable {
  file: string;
  state: Readiness;
  now: string;
  next: string;
}

/** How far each document is from real files. Kept honest on purpose: this is what we tell the mentor. */
export const DOCUMENTS: Readable[] = [
  { file: "Bank statement (PDF with text)", state: "partly", now: "Our layout and six styles Indian banks commonly print. Accepted only if every row adds up.", next: "Try real statements, with the names covered" },
  { file: "Loan application, KYC, Udyam, bureau, financial statements", state: "partly", now: "Read on upload, in our own layout", next: "Match the KYC person; real layouts" },
  { file: "GST return (GSTR-3B)", state: "next", now: "The reader is written, but not joined to the upload", next: "Decide how to protect the GSTIN, then join it" },
  { file: "Income tax return, GSTR-1", state: "next", now: "Stored, not read", next: "After GSTR-3B" },
  { file: "Scans and photos", state: "next", now: "Not read", next: "Text recognition, with a person checking weak spots" },
];
