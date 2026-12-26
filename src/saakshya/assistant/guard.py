"""Does a question hold something about a customer? Then it never leaves this computer.

Strict on purpose: a question that is kept by mistake costs one answer, a name that gets out can't be taken back. A
question goes out only in plain Latin letters, without an amount, a long number, a number with letters in it, an
address, or a word that is close to a name in the store.

shortcut: the first name of a person who is in no case ("ramesh is angry") is not seen unless a title or "called" stands
before it. Use a list of names when real customers are in the system."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from difflib import SequenceMatcher
from typing import Final

COMMON: Final = frozenset(
    [
        "upi",
        "neft",
        "imps",
        "rtgs",
        "nach",
        "ecs",
        "gst",
        "emi",
        "tds",
        "atm",
        "pos",
        "inr",
        "opening",
        "closing",
        "balance",
        "salaries",
        "insurance",
        "water",
        "phone",
        "gas",
        "fuel",
        "diesel",
        "charges",
        "cheque",
        "withdrawal",
        "self",
        "owner",
        "capital",
        "monthly",
        "weekly",
        "daily",
        "jan",
        "feb",
        "mar",
        "apr",
        "may",
        "jun",
        "jul",
        "aug",
        "sep",
        "oct",
        "nov",
        "dec",
        "january",
        "february",
        "march",
        "april",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
        "applicant",
        "officer",
        "analyst",
        "admin",
        "account",
        "accounts",
        "agencies",
        "agency",
        "agro",
        "amount",
        "bakers",
        "bakery",
        "bank",
        "banks",
        "best",
        "bills",
        "board",
        "brothers",
        "building",
        "business",
        "cash",
        "cement",
        "centre",
        "center",
        "chemicals",
        "city",
        "cloth",
        "clothing",
        "clothes",
        "company",
        "construction",
        "corporation",
        "cotton",
        "credit",
        "customer",
        "customers",
        "dairy",
        "deposit",
        "distributors",
        "drugs",
        "electric",
        "electricals",
        "electricity",
        "electronics",
        "engineering",
        "enterprise",
        "enterprises",
        "exports",
        "fabrics",
        "farm",
        "farms",
        "fashion",
        "fees",
        "fertilisers",
        "fertilizers",
        "finance",
        "firm",
        "flour",
        "food",
        "foods",
        "fresh",
        "fruit",
        "fruits",
        "furniture",
        "garments",
        "general",
        "global",
        "good",
        "goods",
        "grains",
        "green",
        "group",
        "hardware",
        "holdings",
        "home",
        "hotel",
        "house",
        "imports",
        "india",
        "indian",
        "industries",
        "industry",
        "infra",
        "interest",
        "international",
        "iron",
        "jewellers",
        "kitchen",
        "labour",
        "leather",
        "limited",
        "loan",
        "machine",
        "machines",
        "market",
        "mart",
        "medical",
        "metal",
        "metals",
        "mill",
        "mills",
        "milk",
        "mobile",
        "money",
        "motors",
        "national",
        "natural",
        "office",
        "oil",
        "oils",
        "paints",
        "paper",
        "papers",
        "partners",
        "payment",
        "payments",
        "pharma",
        "pharmacy",
        "pipes",
        "plastic",
        "plastics",
        "power",
        "print",
        "printers",
        "printing",
        "private",
        "products",
        "project",
        "provision",
        "public",
        "purchase",
        "rent",
        "rice",
        "salary",
        "sales",
        "service",
        "services",
        "shop",
        "shops",
        "silk",
        "small",
        "solutions",
        "spices",
        "star",
        "steel",
        "steels",
        "stone",
        "store",
        "stores",
        "sugar",
        "sunrise",
        "super",
        "supermarket",
        "supplier",
        "suppliers",
        "supply",
        "sweets",
        "systems",
        "tax",
        "tea",
        "technologies",
        "textile",
        "textiles",
        "tiles",
        "timber",
        "tools",
        "toys",
        "trade",
        "traders",
        "trading",
        "transfer",
        "transport",
        "travels",
        "university",
        "vegetable",
        "vegetables",
        "village",
        "wages",
        "water",
        "wholesale",
        "wood",
        "world",
        "works",
    ]
)
"""Words that stand in names of businesses and in everyday questions too: alone they name nobody."""
_AMOUNT: Final = re.compile(
    r"[₹$€£]|\b(?:rs|inr|rupees?|rupaye|lakhs?|lacs?|crores?|thousands?|hundreds?|millions?|hazaa?r|karod|laakh?)\b"
    r"|\b\d+(?:\.\d+)?\s?(?:k|l|cr|m)\b|\brs\.?\s?\d",
    re.I,
)
_NUMBER_WORD: Final = re.compile(r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine)\b", re.I)
_MIXED: Final = re.compile(r"\b(?=\w*\d)(?=\w*[A-Za-z])\w{5,}\b")
_ADDRESS: Final = re.compile(r"@|\b\w+\s+at\s+\w+\s+dot\s+\w+|\b\w+\.(?:com|in|org|net|co|example)\b|https?:|www\.", re.I)  # fmt: skip
_CASE: Final = re.compile(r"\bcase\W?[0-9a-f]{4,}\b|\b(?:PAN|GSTIN|udyam)\b.*\d|\bX{3,}", re.I)
_NAMED: Final = re.compile(r"\b(?:mr|mrs|ms|miss|shri|sri|smt|dr|m/s|messrs)\b\.?\s+\w|\b(?:called|named|name is|name of)\s+\w|\b\w{3,}\s+garu\b", re.I)  # fmt: skip
_THIS_ONE: Final = re.compile(r"\b(?:this|that|these|the last|the first|his|her|their) (?:cases?|loans?|business|company|firm|shop|applicants?|borrowers?|customers?|owners?|statements?|papers?)\b", re.I)  # fmt: skip
_TWO_CAPITALS: Final = re.compile(r"(?<=[a-z,] )([A-Z][a-z]{2,}) ([A-Z][a-z]{2,})\b")
_PUBLIC: Final = frozenset(["reserve", "bank", "india", "mudra", "yojana", "startup", "stand", "credit", "guarantee", "fund", "trust", "new", "delhi", "andhra", "pradesh", "telangana", "tamil", "nadu", "uttar", "madhya", "west", "bengal", "kerala", "small", "finance", "micro", "enterprises", "income", "tax", "goods", "services", "national"])  # fmt: skip


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _telling(names: Iterable[str]) -> set[str]:
    """The words of the names that point to somebody: not the everyday ones."""
    found: set[str] = set()
    for name in names:
        parts = _plain(name).split()
        own = [p for p in parts if p not in COMMON and len(p) >= 3 and not p.isdigit()]
        found.update(own)
        if len(parts) > 1:  # "Star Foods": each word is common, the whole name is not
            found.add("".join(parts))
    return found


def about_a_customer(question: str, names: Iterable[str]) -> bool:
    """`names`: every business and person that the store knows."""
    text = unicodedata.normalize("NFKC", question)
    if any(ord(c) > 127 and (c.isalpha() or c.isdigit() or unicodedata.category(c) in ("Mn", "Mc", "Cf")) for c in text):  # fmt: skip
        return True  # another alphabet, or a letter that only looks like ours
    if any(p.search(text) for p in (_AMOUNT, _MIXED, _ADDRESS, _CASE, _NAMED, _THIS_ONE)):
        return True
    if len(re.findall(r"\d", text)) >= 5 or re.search(r"\d{4,}", text) or len(_NUMBER_WORD.findall(text)) >= 4:  # fmt: skip
        return True
    if any(not {a.lower(), b.lower()} & _PUBLIC for a, b in _TWO_CAPITALS.findall(text)):
        return True
    low = _plain(text)
    tokens, joined = set(low.split()), low.replace(" ", "")
    for word in _telling(names):
        if word in tokens or (len(word) >= 5 and (word in joined or word in joined[::-1])):
            return True
        if len(word) >= 5 and any(
            len(t) >= 5 and SequenceMatcher(None, word, t).ratio() >= 0.8 for t in tokens
        ):
            return True
    return False
