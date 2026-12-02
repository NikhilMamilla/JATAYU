"""UntrustedText: the marker for document-derived or LLM-authored text. CCR-004 item 9
(decisions B9).

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Applied to every field whose text comes from a document or an LLM (S-1: documents are data).
The marker appears in the OpenAPI schema (`x-untrusted`) so generated TypeScript types can flag
those fields and a web test can assert they render as plain text — it carries no runtime
behaviour of its own.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, StringConstraints

UntrustedText = Annotated[
    str,
    StringConstraints(max_length=2000),
    Field(json_schema_extra={"x-untrusted": True}),
]
