# Synthetic PDF renderers

Owner: Hansika. Status on Thu 3 Dec 2026: **PLANNED (Week 2); no renderer exists yet.** The renderers will turn
Nikhil's canonical synthetic scenarios (`synthetic/generator`, `synthetic/scenarios`, labels in `synthetic/labels`)
into PDFs with reportlab, so ingestion can be tested end to end against known ground truth: at most 3 bank-statement
layouts and 2 GST layouts in Week 2. Rules: synthetic data only ("TEST TRADERS PVT LTD", PAN-like `ABCDE1234F`), never
a real document or a real identifier; output is deterministic (same scenario, same bytes); page numbering follows the
decided convention (1-based physical pages, page 0 reserved for whole-document evidence), and evidence ids are read
from the generated labels or built with `contracts.ids.make_ev_id`, never hard-coded. Generated PDFs are not
committed.
