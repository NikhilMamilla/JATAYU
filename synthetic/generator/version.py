"""Generator version. Bump whenever generated output for an existing scenario/seed would change.

Owner: Nikhil. Part of the W1-08 synthetic data foundation (see synthetic/README.md).
"""

from __future__ import annotations

GENERATOR_VERSION = "0.7.0"  # 16 Dec 2026: the applicant's sales credits name a payer, with name variants (W3-NK-03)
# 0.6.1 (15 Dec 2026): B label expects GST_BANK_MISMATCH, HIGH (label only; no row moves)
# 0.6.0 (15 Dec 2026): Udyam record carries a NIC 2008 code with evidence (W3-NK-03)
# 0.5.0 (8 Dec 2026): A and C bureau report dated 2026-11-20, so POL-BUR-002 passes at the demo dates
# 0.4.0, W2-SW-13 (7 Dec 2026): scenario B's quarterly GSTR-3B
# 0.3.0, R-RS-03 (7 Dec 2026): evidence ids for the four bureau factors
# 0.2.0, W2-SW-12 (6 Dec 2026): new fields and evidence, real identifiers
