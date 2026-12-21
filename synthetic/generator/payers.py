"""Fictional buyers and the ways their names are printed on a statement (W3-NK-03).

The applicant's sales credits name a payer. `counterparty_raw` carries the printed text (one of
several variants of the buyer's name) and `party_key` is `party_key_v1` of that text, the one shared
normalisation function (never a copy). The variants are plain string edits chosen by a fixed
schedule: no random draw, so the jitter streams of the generator do not move, and nothing here is
tuned to a matcher threshold. The buyers are made-up names, not real companies.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from saakshya.ingestion.normalize.party_key import party_key_v1
from synthetic.labels import CreditBuyer

SALES_NARRATION_PREFIX = "NEFT CR SALES INV"
"""A sales credit is a credit whose narration starts with this (see `bank.monthly_clean_txns`)."""


@dataclass(frozen=True)
class Buyer:
    buyer_id: str
    core: str
    legal: str  # "" for a firm with no legal-form words

    @property
    def name(self) -> str:
        return f"{self.core} {self.legal}".strip()


ZORVEX = Buyer("BUYER-ZORVEX", "ZORVEX TEXTILES", "PRIVATE LIMITED")
QUILLON = Buyer("BUYER-QUILLON", "QUILLON AGRO TRADERS", "")
BRAMBLEWOOD = Buyer("BUYER-BRAMBLEWOOD", "BRAMBLEWOOD STEEL WORKS", "")
VELDORA_TEXTILES = Buyer("BUYER-VELDORA-TEXTILES", "VELDORA TEXTILES", "PRIVATE LIMITED")
VELDORA_TEXTURES = Buyer("BUYER-VELDORA-TEXTURES", "VELDORA TEXTURES", "PRIVATE LIMITED")
"""The last two are the planted look-alike pair: two different buyers, one letter apart."""

VARIANT_KINDS: tuple[str, ...] = (
    "AS_WRITTEN",
    "CASE",
    "SPACING",
    "PUNCTUATION",
    "SUFFIX_PVT_LTD",
    "SUFFIX_PRIVATE_LIMITED",
    "SUFFIX_P_LTD",
    "SUFFIX_LTD",
    "SUFFIX_NONE",
    "MS_PREFIX",
    "ABBREVIATION",
    "REORDER",
    "TRUNCATED",
    "CITY_TAIL",
    "REFERENCE_NO",
    "TYPO",
)

TRUNCATION_WIDTH = 18
CITY_TAIL = " - SURAT"
REFERENCE_TAIL = " 48291736"


def render(buyer: Buyer, kind: str) -> str:
    """The printed text of `buyer`'s name in one variant kind. Pure string edits."""
    words = buyer.core.split()
    full = buyer.name
    if kind == "AS_WRITTEN":
        return full
    if kind == "CASE":
        return full.title()
    if kind == "SPACING":
        return "  ".join(full.split(" ")) + " "
    if kind == "PUNCTUATION":
        legal = "PVT. LTD." if buyer.legal else ""
        return f"{buyer.core.replace(' ', '-')}, {legal}".rstrip(", ")
    if kind.startswith("SUFFIX_"):
        suffix = {
            "SUFFIX_PVT_LTD": "PVT LTD",
            "SUFFIX_PRIVATE_LIMITED": "PRIVATE LIMITED",
            "SUFFIX_P_LTD": "P LTD",
            "SUFFIX_LTD": "LTD",
            "SUFFIX_NONE": "",
        }[kind]
        return f"{buyer.core} {suffix}".strip()
    if kind == "MS_PREFIX":
        return f"M/S {full}"
    if kind == "ABBREVIATION":
        legal = "PVT LTD" if buyer.legal else ""
        return f"{words[0][0]} {' '.join(words[1:])} {legal}".strip()
    if kind == "REORDER":
        return f"{' '.join(reversed(words))} {buyer.legal}".strip()
    if kind == "TRUNCATED":
        return full[:TRUNCATION_WIDTH]
    if kind == "CITY_TAIL":
        return full + CITY_TAIL
    if kind == "REFERENCE_NO":
        return full + REFERENCE_TAIL
    if kind == "TYPO":
        first = words[0]
        swapped = first[:2] + first[3] + first[2] + first[4:]  # two letters swapped
        return f"{' '.join([swapped, *words[1:]])} {buyer.legal}".strip()
    raise ValueError(f"unknown variant kind {kind!r}")


@dataclass(frozen=True)
class Payer:
    """One sales credit's payer: the buyer, the variant kind and the two printed fields."""

    buyer: Buyer
    kind: str
    counterparty_raw: str
    party_key: str


def payer(buyer: Buyer, kind: str) -> Payer:
    raw = render(buyer, kind)
    return Payer(buyer, kind, raw, party_key_v1(raw))


Schedule = Sequence[tuple[Buyer, str]]
"""One (buyer, variant kind) per sales credit, in month order."""

# Scenario A: five buyers over 12 months, the top buyer ZORVEX on 5 of 12 credits (about 42 %).
SCHEDULE_A: Schedule = (
    (ZORVEX, "AS_WRITTEN"),
    (QUILLON, "CASE"),
    (ZORVEX, "SUFFIX_PVT_LTD"),
    (BRAMBLEWOOD, "MS_PREFIX"),
    (ZORVEX, "PUNCTUATION"),
    (VELDORA_TEXTILES, "AS_WRITTEN"),
    (QUILLON, "SPACING"),
    (ZORVEX, "REORDER"),
    (BRAMBLEWOOD, "ABBREVIATION"),
    (VELDORA_TEXTURES, "AS_WRITTEN"),
    (ZORVEX, "TYPO"),
    (QUILLON, "TRUNCATED"),
)
# Scenario B (and B-single): three credits, three buyers, so no buyer is over half of the credits.
SCHEDULE_B: Schedule = (
    (ZORVEX, "AS_WRITTEN"),
    (QUILLON, "MS_PREFIX"),
    (BRAMBLEWOOD, "SUFFIX_LTD"),
)


def payers_for(schedule: Schedule) -> list[Payer]:
    return [payer(buyer, kind) for buyer, kind in schedule]


def credit_buyers(transactions: Sequence[object], schedule: Schedule) -> tuple[CreditBuyer, ...]:
    """The ground truth per sales credit: its evidence id, true buyer and variant kind."""
    sales = [
        t
        for t in transactions
        if t.direction == "CR" and t.narration.startswith(SALES_NARRATION_PREFIX)  # type: ignore[attr-defined]
    ]
    assert len(sales) == len(schedule), "one scheduled payer per sales credit"
    return tuple(
        CreditBuyer(
            ev_id=t.ev_id,  # type: ignore[attr-defined]
            buyer_id=buyer.buyer_id,
            buyer_name=buyer.name,
            variant_kind=kind,
        )
        for t, (buyer, kind) in zip(sales, schedule, strict=True)
    )
