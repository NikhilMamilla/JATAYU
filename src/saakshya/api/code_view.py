"""The code behind each step, for the "Idea and code" panel. A read only; it holds no case data.

The text is taken from the modules that are LOADED in this server (`inspect`), not from a copy in a document, so the
screen can't show other code than the code that runs. Only the functions named here can be asked for.
"""

from __future__ import annotations

import hashlib
import importlib
import inspect
import textwrap
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from saakshya.api.schemas import ApiModel


class CodeIdeaView(ApiModel):
    idea_id: str
    title: str
    plain: str
    path: str
    function: str
    first_line: int
    lines: list[str]
    mark_from: int
    mark_to: int
    sha256: str


class CodeAgentView(ApiModel):
    agent: str
    ideas: list[CodeIdeaView]


class CodeView(ApiModel):
    agents: list[CodeAgentView]


@dataclass(frozen=True, slots=True)
class Idea:
    agent: str
    idea_id: str
    title: str
    plain: str
    function: str  # "module:name"
    start: str  # the marked part begins at the first line that holds this text ...
    end: str  # ... and ends at the first line from there on that holds this one


def _i(
    agent: str, idea_id: str, title: str, plain: str, function: str, start: str, end: str
) -> Idea:
    return Idea(agent, idea_id, title, plain, "saakshya." + function, start, end)


IDEAS: tuple[Idea, ...] = (
    _i(
        "intake",
        "slot",
        "Is this the paper it claims to be?",
        "The words in the file must say the same type as the one the officer chose. If they don't, the file is not read as anything.",
        "ingestion.classify.rules:decide",
        "if slot is not None",
        "SLOT_MISMATCH",
    ),
    _i(
        "intake",
        "hidden",
        "Is something hidden in the file?",
        "Text a person can't see is reported: off the page, too small, or the same colour as the paper.",
        "ingestion.scan.hidden:hidden_hits",
        "_, bg = background",
        'hits.append(_hit("contrast"))',
    ),
    _i(
        "intake",
        "party",
        "Who was paid?",
        "Every bank prints the name in another place. Known words, codes and numbers are removed; what is left is the name. If nothing is clearly a name, nobody guesses.",
        "ingestion.normalize.counterparty:_name_in",
        "while kept and (kept[0]",
        "return None",
    ),
    _i(
        "cash_flow",
        "business",
        "Which money counts as sales?",
        "Loans, refunds, interest and the owner's own transfers are not sales. They are taken out before anything is added up.",
        "kernel.finance.cashflow:_classify_one",
        "if txn.party_key is not None and txn.party_key in applicant_keys",
        "return CreditClass.EX_INTEREST",
    ),
    _i(
        "cash_flow",
        "average",
        "What comes in each month?",
        "Sales of the full months, divided by the number of full months.",
        "kernel.finance.cashflow:avg_monthly_turnover",
        "used = [",
        "value=div_round_half_up",
    ),
    _i(
        "fraud",
        "circle",
        "Did the money come back?",
        "Start at one payment and follow the money from company to company. Each next payment must be later, close in amount, and all of it within 90 days.",
        "kernel.recon.cycles:_validate",
        "if (item.txn_date - first.txn_date)",
        "chosen, exact = item",
    ),
    _i(
        "fraud",
        "close",
        "Is it the same money?",
        "The smallest and the largest amount in the circle may differ only by a small share. Whole numbers only, so there is no rounding error.",
        "kernel.recon.cycles:_within_tolerance",
        "largest = max",
        "return",
    ),
    _i(
        "fraud",
        "shrinks",
        "What if each company keeps a part?",
        "Each next payment may be up to 20% smaller, but never bigger, and must follow within 15 days. The grade is then capped at D, not E, and a person looks.",
        "kernel.recon.cycles:_shrinking",
        "if (_first_day(item) - last.txn_date)",
        "following.append",
    ),
    _i(
        "fraud",
        "gst",
        "Does the bank match the GST return?",
        "The gap is compared with the larger of the two. More than 10% apart is a finding.",
        "kernel.recon.gst_bank:compare",
        "larger = max",
        "ReconStatus.WITHIN",
    ),
    _i(
        "credit_risk",
        "points",
        "How many points?",
        "Each fact falls into a band and the band gives the points. The bands are in a file the lender can read.",
        "kernel.scoring.engine:score",
        "band = factor.band_for",
        "band.points",
    ),
    _i(
        "credit_risk",
        "cap",
        "Can a good score hide a fraud?",
        "No. An open critical fraud finding pulls the grade down to E, whatever the points say.",
        "kernel.scoring.engine:score",
        "for knockout in scorecard.knockouts:\n        fact",
        "grade = worse_grade(grade, knockout.cap)",
    ),
    _i(
        "policy",
        "rule",
        "Does each rule hold?",
        "The fact is compared with the limit. A missing fact is never treated as passed.",
        "kernel.policy.engine:evaluate_rule",
        "if raw is None",
        "ReasonCode.FAIL_THRESHOLD",
    ),
    _i(
        "policy",
        "block",
        "Which results stop the loan?",
        "A hard rule that did not pass stops it. 'Could not check' counts the same as failed.",
        "kernel.policy.engine:blocking",
        "return",
        "return",
    ),
    _i(
        "structuring",
        "emi",
        "What is the monthly instalment?",
        "The bank formula for a reducing loan, worked out with exact fractions and rounded once at the end.",
        "kernel.finance.amortisation:emi_amort",
        "r = Fraction",
        "result = _ceil",
    ),
    _i(
        "structuring",
        "capacity",
        "How much can they pay?",
        "Free cash of a year, divided by the lowest allowed cover, minus the loans they already pay.",
        "kernel.finance.registry:_emi_capacity",
        "annual = req",
        "return monthly",
    ),
    _i(
        "challenger",
        "list",
        "What could be wrong?",
        "Twelve checks look for a reason to say no. Each one can raise an objection.",
        "agents.challenger.checklist:run_checklist",
        "rows = (",
        "objections = [",
    ),
    _i(
        "challenger",
        "near",
        "Did it only just pass?",
        "A rule that passed within 10% of its limit still gets a question for the officer.",
        "agents.challenger.checklist:_is_near",
        "margin = threshold",
        "return threshold <= observed <= threshold + margin",
    ),
    _i(
        "cam_writer",
        "numbers",
        "Can the memo make up a number?",
        "No. A sentence is written with a gap where the number goes. A sentence that already holds a digit, a number word or a currency is thrown away.",
        "agents.cam_writer.verifier:_check_numbers",
        "if _has_numeral",
        "ReasonCode.V5_CURRENCY",
    ),
    _i(
        "cam_writer",
        "evidence",
        "Does each sentence have a source?",
        "A sentence may only cite the evidence of its own claim. No evidence, no sentence.",
        "agents.cam_writer.verifier:check_sentence",
        "allowed_ev: set[str]",
        "ReasonCode.V2_EV_EMPTY",
    ),
    _i(
        "officer",
        "gate",
        "Can anyone approve a blocked loan?",
        "No. The server checks again when the decision arrives, so sending the approval by hand does not help.",
        "store.decisions:finalize_decision",
        "hard_failed = no_policy_results",
        'refusal_code = "E-DEC-006"',
    ),
)


@lru_cache(maxsize=1)
def code_view() -> CodeView:
    agents: dict[str, list[CodeIdeaView]] = {}
    root = Path(inspect.getfile(importlib.import_module("saakshya"))).parent.parent
    for idea in IDEAS:
        module_name, _, name = idea.function.partition(":")
        module = importlib.import_module(module_name)
        source, first = inspect.getsourcelines(getattr(module, name))
        text = "".join(source)
        lines = textwrap.dedent(text).rstrip("\n").split("\n")
        at = text.index(
            idea.start
        )  # a missing anchor is a bug in this file: a test loads every idea
        begin = text.count("\n", 0, at)
        stop = (
            begin
            if idea.end == idea.start
            else text.count("\n", 0, text.index(idea.end, at + len(idea.start) - 1))
        )
        agents.setdefault(idea.agent, []).append(
            CodeIdeaView(
                idea_id=idea.idea_id,
                title=idea.title,
                plain=idea.plain,
                path=str(Path(inspect.getfile(module)).relative_to(root.parent)),
                function=name,
                first_line=first,
                lines=lines,
                mark_from=first + begin,
                mark_to=first + stop,
                sha256=hashlib.sha256(text.encode()).hexdigest(),
            )
        )
    return CodeView(agents=[CodeAgentView(agent=a, ideas=i) for a, i in agents.items()])
