"""A record of the applicant's consent, as the API sends and takes it.

It records; it does not block analysis. The note below is sent with every list, so no screen can show the record
without it."""

from __future__ import annotations

from typing import Final, Literal

from pydantic import Field

from saakshya.api.schemas import ApiModel, UntrustedText

NOTE: Final = (
    "This is a record of consent. It is not by itself compliance with the data protection law."
)
_ONE_LINE: Final = r"^[^\x00-\x1f\x7f\x85\u2028\u2029]*$"

Basis = Literal["SIGNED_FORM", "ELECTRONIC", "ON_A_CALL"]


class ConsentBody(ApiModel):
    basis: Basis = Field(
        description="How the applicant gave consent: a signed form, electronically, or on a call"
    )
    purpose: str = Field(
        min_length=1,
        max_length=200,
        pattern=_ONE_LINE,
        description="What the applicant agreed to, in one line",
    )
    notice_version: str = Field(
        pattern=r"^[A-Za-z0-9._-]{1,20}$",
        description="The version of the notice the applicant was shown",
    )


class ConsentView(ApiModel):
    consent_id: str
    basis: Basis
    purpose: UntrustedText
    notice_version: str
    recorded_by_name: str | None = Field(
        description="The user who recorded it; null when that user is not known"
    )
    recorded_at: str


class ConsentListView(ApiModel):
    case_id: str
    records: list[ConsentView] = Field(
        description="Oldest first. A record is never changed: a correction is a new one"
    )
    note: str = Field(description="Shown with the records, always")
