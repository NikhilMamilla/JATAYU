"""S2: structured-output reliability with a DIFFERENT synthetic prompt per trial.

At temperature 0 the output is a deterministic function of the prompt (the seed has no effect:
measured in this spike), so repeating one prompt N times is one sample. Each trial therefore
builds its own claims, evidence ids and wording from the trial index. Prompts are synthetic.
Env: SPIKE_SMALL_MODEL, SPIKE_LARGE_MODEL, SPIKE_TRIALS (default 30; 10 on CPU).
"""

import statistics

from common import LARGE, SMALL, TRIALS, chat, client
from pydantic import BaseModel, ValidationError

from saakshya.agents.cam_writer.verifier import check_sentence

TOPICS = [
    ("DSCR is low", "two cheques bounced"),
    ("cash deposits are high", "inflows depend on one buyer"),
    ("GST turnover differs from bank inflow", "the bureau report is old"),
    ("month-end balances spike", "one statement month is missing"),
    ("EMI outflow is rising", "round amounts repeat between parties"),
    ("average balance is thin", "a loan was repaid just before the statement"),
    ("sales fell in the last quarter", "a related party sends large credits"),
    ("bounces cluster at month end", "GST filings are late"),
    ("working capital is stretched", "inflows arrive in a few large lumps"),
    ("vendor payments exceed receipts", "the sector is seasonal"),
]
CAM_PAIRS = [
    ("The average bank balance is {{ABB}}.", "Bounces: {{BOUNCES}}."),
    ("Monthly turnover averages {{TURNOVER}}.", "The cash share is {{CASH_SHARE}}."),
    ("Debt service coverage is {{DSCR}}.", "The requested amount is {{AMOUNT}}."),
    ("Inflow concentration is {{CONC}}.", "The risk grade is {{GRADE}}."),
    ("The proposed installment is {{EMI}}.", "The tenure is {{TENURE}}."),
    ("The bank to GST ratio is {{RATIO}}.", "Open objections: {{OPEN}}."),
    ("Policy rules passed: {{PASSED}}.", "Rules failed: {{FAILED}}."),
    ("Documents reviewed: {{DOCS}}.", "Months covered: {{MONTHS}}."),
    ("The loan limit is {{LIMIT}}.", "The binding constraint is {{BIND}}."),
    ("Average outflow is {{OUT}}.", "Net inflow is {{NET}}."),
]
HEADERS = [
    "GSTR-3B Monthly Return",
    "Statement of Account for Current Account",
    "Income Tax Return Acknowledgement",
    "Udyam Registration Certificate",
    "Credit Information Report",
    "Balance Sheet and Profit and Loss Account",
    "PAN card of the proprietor",
    "Loan Application Form for working capital",
    "GSTR-1 Outward Supplies",
    "Savings account passbook entries",
]


class Objection(BaseModel):
    code: str
    severity: str
    ev_ids: list[str]
    text: str


class ChallengerCritique(BaseModel):
    items: list[Objection]


class Draft(BaseModel):
    claim_ids: list[str]
    text_with_placeholders: str


class CamSentenceDrafts(BaseModel):
    items: list[Draft]


class DocTypeGuess(BaseModel):
    doc_type: str
    confidence_pct: int


def ev_ids_for(trial: int) -> list[str]:
    short = f"{(trial * 7919) % 0xFFFFFF:06X}"
    return [f"ev:{short}:T:p001:r00{i + 1}" for i in range(3)]


def critique_case(trial: int) -> tuple[str, list[str]]:
    ids = ev_ids_for(trial)
    a, b = TOPICS[trial % len(TOPICS)]
    prompt = (
        "You review a loan file. Evidence ids you may cite: " + ", ".join(ids) + ". "
        f"Claims: {a}; {b}. Return objections as JSON; cite only listed ids."
    )
    return prompt, ids


def cam_case(trial: int) -> str:
    one, two = CAM_PAIRS[trial % len(CAM_PAIRS)]
    return (
        "Reword these claims as short sentences. Keep each placeholder exactly once. "
        f"claim c1: '{one}' claim c2: '{two}' Do not write any digits or numbers. "
        "Return claim_ids and text_with_placeholders."
    )


def doc_case(trial: int) -> str:
    return (
        f"Header text: '{HEADERS[trial % len(HEADERS)]}'. "
        "Guess the document type and a confidence from 0 to 100."
    )


def cam_verify(trial: int, parsed: CamSentenceDrafts) -> tuple[int, int]:
    pair = CAM_PAIRS[trial % len(CAM_PAIRS)]
    ph = {f"c{i + 1}": _placeholder(text) for i, text in enumerate(pair)}
    claim_ev = {
        "c1": frozenset({"ev:AAAAAA:T:p001:r001"}),
        "c2": frozenset({"ev:AAAAAA:T:p001:r002"}),
    }
    ok = total = 0
    for item in parsed.items:
        ids = [i for i in item.claim_ids if i in ph]
        placeholders = {k: "x" for i in ids for k in ph[i]}
        ev = tuple(sorted(set().union(*[claim_ev[i] for i in ids]))) if ids else ()
        res = check_sentence(
            item.text_with_placeholders, placeholders, item.claim_ids, ev, claim_ev, lambda e: True
        )
        total += 1
        ok += res.ok
    return ok, total


def _placeholder(text: str) -> list[str]:
    start = text.index("{{") + 2
    return [text[start : text.index("}}")]]


def run(model: str) -> None:
    c = client()
    for name, schema_cls in (
        ("ChallengerCritique", ChallengerCritique),
        ("CamSentenceDrafts", CamSentenceDrafts),
        ("DocTypeGuess", DocTypeGuess),
    ):
        ok = halluc = bad_json = bad_schema = errors = ver_ok = ver_total = 0
        distinct: set[str] = set()
        lat, toks = [], []
        for trial in range(TRIALS):
            allowed: list[str] = []
            if name == "ChallengerCritique":
                prompt, allowed = critique_case(trial)
            elif name == "CamSentenceDrafts":
                prompt = cam_case(trial)
            else:
                prompt = doc_case(trial)
            try:
                resp, ms = chat(c, model, prompt, schema_cls.model_json_schema())
            except Exception as exc:  # noqa: BLE001 - spike: count and show the class
                errors += 1
                print(f"  request error: {type(exc).__name__}: {str(exc)[:100]}")
                continue
            content = resp.message.content or ""
            try:
                parsed = schema_cls.model_validate_json(content)
            except ValidationError as exc:
                if any(e["type"] == "json_invalid" for e in exc.errors()):
                    bad_json += 1
                else:
                    bad_schema += 1
                continue
            ok += 1
            distinct.add(content)
            lat.append(ms)
            toks.append(resp.eval_count or 0)
            if isinstance(parsed, ChallengerCritique):
                if any(e not in allowed for it in parsed.items for e in it.ev_ids):
                    halluc += 1
            elif isinstance(parsed, CamSentenceDrafts):
                good, total = cam_verify(trial, parsed)
                ver_ok += good
                ver_total += total
        mean_ms = statistics.mean(lat) if lat else 0
        mean_tok = statistics.mean(toks) if toks else 0
        print(
            f"{model} {name}: valid={ok}/{TRIALS} bad_json={bad_json} bad_schema={bad_schema} "
            f"errors={errors} halluc_trials={halluc} distinct_outputs={len(distinct)} "
            f"verifier_ok={ver_ok}/{ver_total} avg_ms={mean_ms:.0f} avg_tokens={mean_tok:.0f}"
        )


if __name__ == "__main__":
    for m in (SMALL, LARGE):
        if m:
            run(m)
