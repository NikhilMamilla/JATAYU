"""S2: structured-output reliability. 30 trials per schema per model (SPIKE_TRIALS to change)."""

import json
import statistics

from common import LARGE, SMALL, TRIALS, chat, client
from pydantic import BaseModel, ValidationError

EV_IDS = ["ev:AAAAAA:T:p001:r001", "ev:AAAAAA:T:p001:r002", "ev:BBBBBB:F:p002:r001"]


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


CASES = {
    "ChallengerCritique": (
        ChallengerCritique,
        "You review a loan file. Evidence ids you may cite: " + ", ".join(EV_IDS) + ". "
        "Claims: DSCR is low; two cheques bounced. Return objections as JSON; cite only listed ids.",
        EV_IDS,
    ),
    "CamSentenceDrafts": (
        CamSentenceDrafts,
        "Reword these claims as short sentences. Keep placeholders exactly once. "
        "claim c1: 'The average bank balance is {{ABB}}.' claim c2: 'Bounces: {{BOUNCES}}.' "
        "Do not write any digits or numbers.",
        [],
    ),
    "DocTypeGuess": (
        DocTypeGuess,
        "Header text: 'GSTR-3B Monthly Return'. Guess the document type and confidence 0-100.",
        [],
    ),
}


def run(model: str) -> None:
    c = client()
    for name, (model_cls, prompt, allowed) in CASES.items():
        ok = halluc = 0
        lat, toks = [], []
        for _ in range(TRIALS):
            try:
                resp, ms = chat(c, model, prompt, model_cls.model_json_schema())
                parsed = model_cls.model_validate_json(resp.message.content or "")
                ok += 1
                lat.append(ms)
                toks.append(resp.eval_count or 0)
                if allowed and any(e not in allowed for it in parsed.items for e in it.ev_ids):
                    halluc += 1
            except (ValidationError, json.JSONDecodeError):
                pass
        print(
            f"{model} {name}: valid={ok}/{TRIALS} halluc_trials={halluc} "
            f"avg_ms={statistics.mean(lat) if lat else 0:.0f} avg_tokens={statistics.mean(toks) if toks else 0:.0f}"
        )


if __name__ == "__main__":
    for m in (SMALL, LARGE):
        if m:
            run(m)
