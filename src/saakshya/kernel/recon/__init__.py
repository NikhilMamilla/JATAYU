"""kernel.recon: reconciliation and transaction-graph cycle search.

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*`` (numeric helpers,
periods, monthly flows). Pure: no I/O, no clock, no floats (import-linter ``kernel-pure``).
Status: ``gst_bank`` IMPLEMENTED (W2-SW-04, GST vs bank core); party matching and round-tripping
(W2-SW-05) and the bounded cycle search (W2-SW-06) follow.
"""
