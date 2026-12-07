# Synthetic PDF renderers

Owner: Hansika. Status on Mon 7 Dec 2026: **one renderer exists: `bank_statement.py` (W2-HK-03)**, one bank layout ("SYNTHETIC BANK ONE") with the variants CLEAN, TAMPERED, DELETED and HIDDEN_TEXT, rendering Nikhil's canonical `BankStatement` (scenarios A, B and C). Everything else below is still **PLANNED**: a second and third bank layout (P2), the GST layouts, and a shifted-columns variant (added with W2-HK-05). The claim stays "synthetic layouts we render ourselves", never a real bank format. `synthetic/` allows no `float`, so sizes are whole points. The renderers will turn
Nikhil's canonical synthetic scenarios (`synthetic/generator`, `synthetic/scenarios`, labels in `synthetic/labels`)
into PDFs with reportlab, so ingestion can be tested end to end against known ground truth: at most 3 bank-statement
layouts and 2 GST layouts in Week 2. Rules: synthetic data only ("TEST TRADERS PVT LTD", PAN-like `ABCDE1234F`), never
a real document or a real identifier; output is deterministic (same scenario, same bytes); page numbering follows the
decided convention (1-based physical pages, page 0 reserved for whole-document evidence), and evidence ids are read
from the generated labels or built with `contracts.ids.make_ev_id`, never hard-coded. Generated PDFs are not
committed.
