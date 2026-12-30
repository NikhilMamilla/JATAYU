"""Does a question hold something about a customer? Then it never leaves this computer.

Strict on purpose: a question that is kept by mistake costs one answer, a name that gets out can't be taken back. A
question goes out only in plain Latin letters, without an amount, a long number, a number with letters in it, an
address, a word that is close to a name in the store, a common Indian name, or an unknown word after "my customer".

shortcut: a rare name that stands alone ("okonkwo is angry") is not seen. When real customers are in the system, switch
the online model off or use a tool that finds names."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from difflib import SequenceMatcher
from typing import Final

from saakshya.assistant.names import NAMES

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


_OF_MINE: Final = re.compile(r"\b(?:my|our|the|a|an|one|another|some|every|each|any)(?: \w+)?? (?:customer|client|borrower|applicant|owner|buyer|supplier|partner)(?: s)? (\w+)")  # fmt: skip
"""On the plain text: the word that follows "my customer" or "the old borrower"."""
_FOLLOWS: Final = frozenset(re.findall(r"\w+", """
a about after again against all almost already also always am an and any are as asks asked asking at away back be because
been before being behind but buys by calls called came can cannot can't care come comes complains complained complaint
contact could cries data deserves did didn do does doesn doing don during each even ever every expects feels feel felt first
for forgets forgot from gave gets getting gets give gives go goes going got had happy angry has hasn have he her here him his how
i if in information instead into is isn it its journey just keeps kept knows last late later leaves left less lies like likes listens
living loses loyalty made makes make may maybe might more must my needs need never new next no not nothing now of off often on once
only or our out over owes paid pay paying pays per perhaps please politely prefers promises quickly rarely read reads really
refuses relationship replies returns s said satisfaction says see seems sends service she should shouted shouts sign signs
sits smiles so some sometimes soon speaks starts started stay stays still stops support t takes takes talks tells than that the their them then there
these they thinks this those thinks to today together told tomorrow too trust trusts trust understands understand understood until up upset us use uses
usually very visit visits waits waiting walks want wanted wants was wasn we well went were what when where whether which
while who whom whose why will wishes with without won work works worries would writes wrote yesterday yet you your
"""))  # fmt: skip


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
    spelled = {x.replace(" ", "") for x in re.findall(r"\b\w(?: \w\b){2,}", low)}  # r a m e s h
    if (tokens | spelled) & NAMES:
        return True
    if any(w not in _FOLLOWS and w not in COMMON for w in _OF_MINE.findall(low)):
        return True
    for word in _telling(names):
        if word in tokens or (len(word) >= 5 and (word in joined or word in joined[::-1])):
            return True
        if len(word) >= 5 and any(
            len(t) >= 5 and SequenceMatcher(None, word, t).ratio() >= 0.8 for t in tokens
        ):
            return True
    return False
