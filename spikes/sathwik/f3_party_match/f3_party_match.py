"""Spike F3: counterparty name matching with the standard library only (difflib + token sets).

Throwaway experiment. Names are SYNTHETIC (invented), never real customers.
Run from the repo root:
    docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/f3_party_match/f3_party_match.py

Score = max(SequenceMatcher ratio, token Jaccard) on canonical names, in integer basis points
(computed from matching-block counts, no float), as the kernel version will do.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

HONORIFICS = {"MR", "MRS", "MS", "SHRI", "SMT", "DR", "KUMARI"}
LEGAL = {
    "PVT",
    "PRIVATE",
    "LTD",
    "LIMITED",
    "LLP",
    "ENTERPRISES",
    "ENTERPRISE",
    "TRADERS",
    "TRADING",
    "CO",
    "COMPANY",
    "AND",
    "SONS",
    "THE",
}
ABBREV = {"INDS": "INDUSTRIES", "INTL": "INTERNATIONAL", "CORPN": "CORPORATION", "TRDRS": "TRADERS"}


def _tokens(name: str) -> list[str]:
    s = name.upper()
    s = re.sub(r"@[A-Z0-9.]+", " ", s)  # UPI handle domain
    s = re.sub(r"\bM/S\b", " ", s)
    s = s.replace("&", " AND ")
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    out = []
    for tok in s.split():
        if tok.isdigit() and len(tok) >= 4:  # references, phone numbers
            continue
        if re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", tok):  # IFSC codes
            continue
        if tok in ("UPI", "NEFT", "RTGS", "IMPS"):
            continue
        out.append(ABBREV.get(tok, tok))
    return out


def canonical_v1(name: str) -> str:
    """v1 (as proposed in the brief): drops legal AND firm-type words such as TRADERS."""
    return " ".join(sorted(t for t in _tokens(name) if t not in HONORIFICS and t not in LEGAL))


# v2: keep firm-type words (TRADERS, ENTERPRISES, TRADING are part of WHICH firm it is);
# drop only legal-form words; one spelling for SRI/SHRI/SREE/SHREE; singular == plural.
LEGAL_FORM_ONLY = {"PVT", "PRIVATE", "LTD", "LIMITED", "LLP", "CO", "COMPANY", "THE", "AND"}
HONORIFICS_V2 = {"MR", "MRS", "MS", "SMT", "DR", "KUMARI"}
SRI_FORMS = {"SRI", "SHRI", "SREE", "SHREE", "SHRE"}


def _stem(tok: str) -> str:
    if tok in SRI_FORMS:
        return "SRI"
    if len(tok) > 4 and tok.endswith("IES"):
        return tok[:-3] + "Y"
    if len(tok) > 3 and tok.endswith("S") and not tok.endswith("SS"):
        return tok[:-1]
    return tok


def canonical_v2(name: str) -> str:
    return " ".join(
        sorted(
            _stem(t) for t in _tokens(name) if t not in HONORIFICS_V2 and t not in LEGAL_FORM_ONLY
        )
    )


canonical = canonical_v1


def score_bp(a: str, b: str, canon=None) -> int:
    canon = canon or canonical
    ca, cb = canon(a), canon(b)
    if not ca or not cb:
        return 0
    if ca == cb:
        return 10_000
    matched = sum(
        block.size for block in SequenceMatcher(None, ca, cb, autojunk=False).get_matching_blocks()
    )
    seq = 2 * matched * 10_000 // (len(ca) + len(cb))
    ta, tb = set(ca.split()), set(cb.split())
    jac = len(ta & tb) * 10_000 // len(ta | tb)
    return max(seq, jac)


SAME = [
    ("SHAKTI TEXTILES PVT LTD", "Shakti Textiles Private Limited"),
    ("M/S SHAKTI TEXTILES", "SHAKTI TEXTILES PVT. LTD."),
    ("SHAKTI TEXTILES", "SHAKTHI TEXTILES"),
    ("SHAKTI TEXTILES", "SHAKTI TEXTILE"),
    ("UPI/9876543210/SHAKTI TEXTILES", "SHAKTI TEXTILES"),
    ("NEFT-UTIB0001234-SHAKTI TEXTILES", "SHAKTI TEXTILES LTD"),
    ("RAVI KUMAR", "KUMAR RAVI"),
    ("MR RAVI KUMAR", "RAVI KUMAR"),
    ("Mr. Ravi Kumar", "RAVI  KUMAR"),
    ("RAVI KUMAR", "RAVI KUMAAR"),
    ("RAVI KUMAR", "RAVI KUMR"),
    ("SRI LAKSHMI ENTERPRISES", "SRI LAXMI ENTERPRISES"),
    ("SRI LAKSHMI ENTERPRISES", "SHRI LAKSHMI ENTERPRISES"),
    ("GANESH STEEL INDS", "GANESH STEEL INDUSTRIES"),
    ("GANESH STEEL INDUSTRIES PVT LTD", "GANESH STEEL INDUSTRIES"),
    ("ANNAPURNA FOODS & BEVERAGES", "ANNAPURNA FOODS AND BEVERAGES"),
    ("KRISHNA TRADING CO", "KRISHNA TRADING COMPANY"),
    ("KRISHNA TRADERS", "KRISHNA TRADERS."),
    ("BHARAT ELECTRICALS", "BHARAT ELECTRICAL"),
    ("BHARAT ELECTRICALS", "BHARATH ELECTRICALS"),
    ("VENKATESWARA RICE MILL", "VENKATESHWARA RICE MILL"),
    ("VENKATESWARA RICE MILL", "SRI VENKATESWARA RICE MILL"),
    ("SMT PADMA REDDY", "PADMA REDDY"),
    ("PADMA REDDY", "REDDY PADMA"),
    ("DR SURESH BABU", "SURESH BABU"),
    ("SURESH BABU K", "K SURESH BABU"),
    ("MAHALAXMI PLASTICS LLP", "MAHALAXMI PLASTICS"),
    ("MAHALAXMI PLASTICS", "MAHALAKSHMI PLASTICS"),
    ("SAI BALAJI MOTORS", "SAI BALAJI MOTOR"),
    ("SAI BALAJI MOTORS", "SRI SAI BALAJI MOTORS"),
    ("NEW INDIA HARDWARE", "NEW INDIA HARDWARES"),
    ("PRIYA GARMENTS", "PRIYA GARMENT"),
    ("PRIYA GARMENTS", "PRIYAA GARMENTS"),
    ("JAIN AGENCIES", "JAIN AGENCY"),
    ("ASHOK SPARES", "ASHOK SPARE PARTS"),
    ("RAMESH & SONS", "RAMESH AND SONS"),
    ("GLOBAL INTL EXPORTS", "GLOBAL INTERNATIONAL EXPORTS"),
    ("SUNRISE CORPN", "SUNRISE CORPORATION"),
    ("ARUNA TEXTILES", "ARUNA TEXTILES PVT LTD"),
    ("ARUNA TEXTILES", "ARUNA TEXTLES"),
    ("KAVYA MEDICALS", "KAVYA MEDICAL"),
    ("KAVYA MEDICALS", "KAVYA MEDICALS AND GENERAL STORES"),
    ("VIJAYA DAIRY", "VIJAYA DAIRY FARM"),
    ("SRINIVASA STEELS", "SREENIVASA STEELS"),
    ("SRINIVASA STEELS", "SRINIVAS STEELS"),
    ("TIRUMALA AGENCIES", "THIRUMALA AGENCIES"),
    ("LAKSHMI NARAYANA TRADERS", "LAKSHMINARAYANA TRADERS"),
    ("HARI OM TRADERS", "HARIOM TRADERS"),
    ("NAVEEN KUMAR REDDY", "NAVEEN REDDY"),
    ("ravikumar@okhdfcbank", "RAVI KUMAR"),
    ("shaktitextiles@ybl", "SHAKTI TEXTILES"),
    ("ANIL FOOTWEAR", "ANIL FOOT WEAR"),
    ("DURGA CEMENT AGENCIES", "DURGA CEMENT AGENCY"),
    ("PRAGATHI PRINTERS", "PRAGATI PRINTERS"),
    ("MANJUNATHA STORES", "MANJUNATH STORES"),
    ("APEX PHARMA DISTRIBUTORS", "APEX PHARMA DISTRIBUTOR"),
]
DIFFERENT = [
    ("SHAKTI TEXTILES", "SHAKTI TRADERS"),
    ("SHAKTI TEXTILES", "SHANTI TEXTILES"),
    ("RAVI KUMAR", "RAVI SHANKAR"),
    ("RAVI KUMAR", "RAJ KUMAR"),
    ("SRI LAKSHMI ENTERPRISES", "SRI LAKSHMI TRADERS"),
    ("GANESH STEEL INDUSTRIES", "GANESH CEMENT INDUSTRIES"),
    ("KRISHNA TRADERS", "KRISHNA TEXTILES"),
    ("KRISHNA TRADERS", "RADHA KRISHNA TRADERS"),
    ("BHARAT ELECTRICALS", "BHARAT ELECTRONICS"),
    ("BHARAT ELECTRICALS", "BHARAT CHEMICALS"),
    ("VENKATESWARA RICE MILL", "VENKATESWARA OIL MILL"),
    ("PADMA REDDY", "PADMA RAO"),
    ("SURESH BABU", "RAMESH BABU"),
    ("MAHALAXMI PLASTICS", "MAHALAXMI JEWELLERS"),
    ("SAI BALAJI MOTORS", "SAI KRISHNA MOTORS"),
    ("NEW INDIA HARDWARE", "NEW INDIA ASSURANCE"),
    ("PRIYA GARMENTS", "PRIYA FOODS"),
    ("JAIN AGENCIES", "JAIN BROTHERS"),
    ("RAMESH AND SONS", "SURESH AND SONS"),
    ("GLOBAL EXPORTS", "GLOBAL IMPORTS"),
    ("SUNRISE CORPORATION", "SUNSHINE CORPORATION"),
    ("ARUNA TEXTILES", "KARUNA TEXTILES"),
    ("KAVYA MEDICALS", "KAVYA ELECTRICALS"),
    ("VIJAYA DAIRY", "VIJAYA BANK"),
    ("SRINIVASA STEELS", "SRINIVASA PIPES"),
    ("TIRUMALA AGENCIES", "TIRUMALA HOSPITAL"),
    ("HARI OM TRADERS", "HARI KRISHNA TRADERS"),
    ("NAVEEN KUMAR", "PRAVEEN KUMAR"),
    ("ANIL FOOTWEAR", "SUNIL FOOTWEAR"),
    ("DURGA CEMENT AGENCIES", "DURGA STEEL AGENCIES"),
    ("PRAGATI PRINTERS", "PRAGATI PACKERS"),
    ("MANJUNATHA STORES", "MANJUNATHA MEDICALS"),
    ("APEX PHARMA", "APEX FOODS"),
    ("AMAZON SELLER SERVICES", "AMAZON PAY"),
    ("FLIPKART INTERNET", "FLIPKART PAYMENTS"),
    ("HDFC BANK", "ICICI BANK"),
    ("STATE BANK OF INDIA", "STATE BANK OF MYSORE"),
    ("RAJESH SHARMA", "RAKESH SHARMA"),
    ("ANITA DESAI", "ANIL DESAI"),
    ("MOHAN LAL", "SOHAN LAL"),
    ("GUPTA TRADERS", "GUPTA TRADING CO"),
    ("SHREE GANESH TRADERS", "SHREE GANESH ENTERPRISES"),
    ("A ONE TRADERS", "A ONE TRAVELS"),
    ("SAI RAM TEXTILES", "SITA RAM TEXTILES"),
    ("OM SAI ENTERPRISES", "OM SHIV ENTERPRISES"),
    ("SRI DURGA TRADERS", "SRI DURGA TRANSPORT"),
    ("GOLDEN BAKERY", "GOLDEN JEWELLERY"),
    ("RAINBOW PAINTS", "RAINBOW PRINTS"),
    ("ROYAL FURNITURE", "ROYAL FURNISHINGS"),
    ("KUMAR STORES", "KUMARAN STORES"),
    ("LAKSHMI TEXTILES", "LAKSHMI TILES"),
    ("SURYA SOLAR", "SURYA SOAPS"),
    ("PATEL MOTORS", "PATIL MOTORS"),
]


def evaluate(label: str, canon) -> None:
    pairs = [(a, b, True) for a, b in SAME] + [(a, b, False) for a, b in DIFFERENT]
    scored = [(score_bp(a, b, canon), same, a, b) for a, b, same in pairs]
    print(f"\n######## {label}")
    print(f"labelled pairs: {len(pairs)} ({len(SAME)} same party, {len(DIFFERENT)} different)")
    print(f"{'threshold':>9s} {'TP':>3s} {'FP':>3s} {'FN':>3s} {'precision':>10s} {'recall':>7s}")
    for threshold in range(7000, 10001, 250):
        tp = sum(1 for s, same, *_ in scored if same and s >= threshold)
        fp = sum(1 for s, same, *_ in scored if not same and s >= threshold)
        fn = sum(1 for s, same, *_ in scored if same and s < threshold)
        prec = f"{tp * 1000 // (tp + fp) / 10:.1f}%" if tp + fp else "n/a"
        rec = f"{tp * 1000 // (tp + fn) / 10:.1f}%"
        print(f"{threshold:9d} {tp:3d} {fp:3d} {fn:3d} {prec:>10s} {rec:>7s}")
    exact_same = sum(1 for a, b in SAME if canon(a) == canon(b))
    exact_diff = [(a, b) for a, b in DIFFERENT if canon(a) == canon(b)]
    print(
        f"EXACT = identical canonical names: same-party {exact_same}/{len(SAME)}, "
        f"different-party merged wrongly {len(exact_diff)}/{len(DIFFERENT)} {exact_diff}"
    )
    print("different-party pairs scoring >= 8500 (would be POSSIBLE or EXACT):")
    for s, same, a, b in sorted(scored, reverse=True):
        if not same and s >= 8500:
            print(f"  {s:5d}  {a!r} vs {b!r}  ->  {canon(a)!r} / {canon(b)!r}")
    print("same-party pairs scoring < 8500 (missed even as POSSIBLE):")
    for s, same, a, b in sorted(scored):
        if same and s < 8500:
            print(f"  {s:5d}  {a!r} vs {b!r}  ->  {canon(a)!r} / {canon(b)!r}")
    again = [score_bp(a, b, canon) for a, b, _ in pairs]
    print(f"deterministic (same scores on a second pass): {again == [s for s, *_ in scored]}")


def main() -> None:
    evaluate("v1: drop legal AND firm-type words (brief's proposal)", canonical_v1)
    evaluate("v2: keep firm-type words, SRI forms unified, singular == plural", canonical_v2)


if __name__ == "__main__":
    main()
