"""`CaseBundle`: everything one synthetic generation run produces for one case, plus rendering
each document family to JSON files on disk (the "real input" ingestion-shaped fixtures).

Owner: Nikhil.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel

from saakshya.contracts import (
    BankStatement,
    BureauReport,
    Document,
    Evidence,
    FinancialStatements,
    GstReturn,
    ItrReturn,
    KycPack,
    LoanApplication,
    UdyamRecord,
)
from synthetic.generator.version import GENERATOR_VERSION

_FAMILY_BY_TYPE: dict[type, str] = {
    GstReturn: "gst_returns",
    ItrReturn: "itr_returns",
    FinancialStatements: "financial_statements",
    KycPack: "kyc_packs",
    UdyamRecord: "udyam_records",
    BureauReport: "bureau_reports",
    LoanApplication: "loan_applications",
}


@dataclass
class CaseBundle:
    """Every contract object generated for one synthetic case. An empty family list simply
    means this scenario does not generate that document family — never a guess."""

    scenario_id: str
    seed: int
    case_id: str
    generator_version: str = field(default=GENERATOR_VERSION)
    documents: list[Document] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    bank_statements: list[BankStatement] = field(default_factory=list)
    gst_returns: list[GstReturn] = field(default_factory=list)
    itr_returns: list[ItrReturn] = field(default_factory=list)
    financial_statements: list[FinancialStatements] = field(default_factory=list)
    kyc_packs: list[KycPack] = field(default_factory=list)
    udyam_records: list[UdyamRecord] = field(default_factory=list)
    bureau_reports: list[BureauReport] = field(default_factory=list)
    loan_applications: list[LoanApplication] = field(default_factory=list)
    _doc_models: dict[str, BaseModel] = field(default_factory=dict, repr=False)

    def add_bank_statement(
        self, document: Document, evidence: list[Evidence], statement: BankStatement
    ) -> None:
        self.documents.append(document)
        self.evidence.extend(evidence)
        self.bank_statements.append(statement)
        self._doc_models[document.doc_id] = statement

    def add_doc(self, document: Document, evidence: list[Evidence], model: BaseModel) -> None:
        """Add one non-bank document and the parsed model it describes. `model`'s type decides
        which family list it lands in; an unrecognised type is a programmer error."""
        self.documents.append(document)
        self.evidence.extend(evidence)
        family_name = _FAMILY_BY_TYPE.get(type(model))
        if family_name is None:
            raise TypeError(f"unrecognised synthetic document model type: {type(model)!r}")
        getattr(self, family_name).append(model)
        self._doc_models[document.doc_id] = model

    def model_for(self, doc_id: str) -> BaseModel | None:
        """The parsed model a given `doc_id` describes, or `None` if `doc_id` is unknown."""
        return self._doc_models.get(doc_id)

    def all_evidence_ids(self) -> set[str]:
        return {e.ev_id for e in self.evidence}

    def all_cited_ev_ids(self) -> set[str]:
        """Every evidence id any generated object cites, for the "every ev_id resolves" check."""
        cited: set[str] = set()
        for stmt in self.bank_statements:
            cited.add(stmt.doc_ev_id)
            for txn in stmt.transactions:
                cited.add(txn.ev_id)
                if txn.reversal_of is not None:
                    cited.add(txn.reversal_of)
        for group in (
            self.gst_returns,
            self.itr_returns,
            self.financial_statements,
            self.kyc_packs,
            self.udyam_records,
            self.bureau_reports,
            self.loan_applications,
        ):
            for model in group:
                cited.update(model.field_ev_ids.values())
                if isinstance(model, KycPack):
                    cited.update(rp.ev_id for rp in model.related_persons)
        return cited

    def to_json_files(self, out_dir: Path) -> dict[str, str]:
        """Render every document to one JSON file under `out_dir/<case_id>/`, plus a manifest.
        Returns a manifest mapping doc_id -> file path relative to `out_dir`."""
        case_dir = out_dir / self.case_id
        case_dir.mkdir(parents=True, exist_ok=True)
        manifest: dict[str, str] = {}

        for doc in self.documents:
            model = self._doc_models.get(doc.doc_id)
            payload = {
                "synthetic": True,
                "generator_version": self.generator_version,
                "scenario_id": self.scenario_id,
                "seed": self.seed,
                "document": json.loads(doc.model_dump_json()),
                "model": json.loads(model.model_dump_json()) if model is not None else None,
            }
            rel_path = f"{self.case_id}/{doc.doc_id}.json"
            (case_dir / f"{doc.doc_id}.json").write_text(
                json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            manifest[doc.doc_id] = rel_path

        (case_dir / "manifest.json").write_text(
            json.dumps({"synthetic": True, "documents": manifest}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return manifest
