"""T-CAM-130..: the template planner (W2-SK-05 part 2). Every sentence is a template filled by
code and checked by the verifier; a sentence that fails is deleted and counted, never repaired."""

from __future__ import annotations

import re
from collections.abc import Mapping

import pytest
from tests.cam.test_claims import SCENARIOS, runs  # noqa: F401  (module fixture)

from saakshya.agents.cam_writer.claims import ClaimInputs, build_claims
from saakshya.agents.cam_writer.planner import SECTION_ORDER, TEMPLATES, plan_sentences
from saakshya.agents.cam_writer.verifier import PLACEHOLDER_RE
from saakshya.contracts.cam import Claim, PlaceholderSpec
from saakshya.contracts.enums import FactBasis
from saakshya.contracts.ids import make_claim_id

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-X-0001"
EV = "ev:ABCDEF:T:p001:r001"


def _claim(code: str, template: str | None = None, **values: str) -> Claim:
    names = PLACEHOLDER_RE.findall(template or TEMPLATES[code])
    placeholders = {n: PlaceholderSpec(kind="TEXT", value_text=values.get(n, "x")) for n in names}
    params: dict[str, str | int | bool] = {k: v.value_text for k, v in placeholders.items()}
    return Claim(
        claim_id=make_claim_id(CASE, 1, code, params, (EV,)),
        claim_code=code,
        section="cash_flow",
        placeholders=placeholders,
        params=params,
        ev_ids=(EV,),
        basis=FactBasis.OBSERVED,
        confidence=100,
    )


def _plan(claims: list[Claim], templates: Mapping[str, str] = TEMPLATES):  # type: ignore[no-untyped-def]
    return plan_sentences(
        case_id=CASE, run_no=1, claims=claims, resolves=lambda ev: True, templates=templates
    )


@pytest.mark.parametrize("code", sorted(TEMPLATES))
def test_t_cam_130_every_template_passes_the_verifier_on_its_own(code: str) -> None:
    planned = _plan([_claim(code)])
    assert planned.deleted_count == 0 and len(planned.sentences) == 1
    sentence = planned.sentences[0]
    assert "{" not in sentence.rendered_text and sentence.template == TEMPLATES[code]


def test_t_cam_131_the_templates_cover_all_17_claim_codes_and_have_no_digit() -> None:
    from saakshya.contracts.codes import CLAIM_CODES

    assert set(TEMPLATES) == CLAIM_CODES and len(TEMPLATES) == 17
    for template in TEMPLATES.values():
        assert not re.search(r"\d", PLACEHOLDER_RE.sub("", template))


def test_t_cam_132_a_template_with_a_number_is_deleted_and_counted() -> None:
    tampered = {**TEMPLATES, "CLAIM_ABB": "The average bank balance is about 5 lakh."}
    planned = _plan([_claim("CLAIM_ABB", TEMPLATES["CLAIM_ABB"])], tampered)
    assert planned.sentences == () and planned.deleted_count == 1
    assert "V5_NUMERAL" in {str(r) for r in planned.deleted[0].reasons}


def test_t_cam_133_decision_words_only_in_the_proposal_claim() -> None:
    tampered = {**TEMPLATES, "CLAIM_ABB": "We approve the loan because {{ABB}} is high."}
    planned = _plan([_claim("CLAIM_ABB", tampered["CLAIM_ABB"])], tampered)
    assert planned.sentences == () and "V7_DECISION_WORD" in {
        str(r) for r in planned.deleted[0].reasons
    }
    # the proposal claim may say "recommend ... consider" but not "approve" without recommending
    bad = {
        **TEMPLATES,
        "CLAIM_PROPOSAL": "The loan is sanctioned for {{AMOUNT}}, {{TENURE}}, {{EMI}}.",
    }
    planned = _plan([_claim("CLAIM_PROPOSAL", bad["CLAIM_PROPOSAL"])], bad)
    assert planned.sentences == ()


def test_t_cam_134_a_claim_without_a_template_is_deleted_not_invented() -> None:
    planned = _plan([_claim("CLAIM_ABB")], {})
    assert planned.sentences == () and planned.deleted[0].reasons == ("NO_TEMPLATE",)


def test_t_cam_135_two_claims_on_one_template_get_different_sentence_ids() -> None:
    a, b = (
        _claim("CLAIM_FRAUD_FLAG", CODE="ROUND_TRIPPING"),
        _claim("CLAIM_FRAUD_FLAG", CODE="CYCLE"),
    )
    planned = _plan([a, b])
    ids = [s.sentence_id for s in planned.sentences]
    assert len(set(ids)) == 2 and planned.deleted_count == 0


def test_t_cam_136_scenarios_give_sentences_in_section_order_without_a_stray_figure(
    runs: dict[str, ClaimInputs],  # noqa: F811
) -> None:
    for name in SCENARIOS:
        inp = runs[name]
        planned = plan_sentences(
            case_id=inp.case_id, run_no=1, claims=build_claims(inp), resolves=inp.resolves
        )
        assert planned.sentences and planned.total_candidates == len(build_claims(inp))
        sections = [SECTION_ORDER.index(s.section) for s in planned.sentences]
        assert sections == sorted(sections)
        assert len({s.sentence_id for s in planned.sentences}) == len(planned.sentences)
        assert planned.deleted_count + len(planned.sentences) == planned.total_candidates
        for s in planned.sentences:
            assert not re.search(r"\d", PLACEHOLDER_RE.sub("", s.template))


def test_t_cam_137_the_same_claims_give_the_same_sentences(runs: dict[str, ClaimInputs]) -> None:  # noqa: F811
    inp = runs["B"]
    kw = {"case_id": inp.case_id, "run_no": 1, "resolves": inp.resolves}
    assert plan_sentences(claims=build_claims(inp), **kw) == plan_sentences(  # type: ignore[arg-type]
        claims=build_claims(inp),
        **kw,  # type: ignore[arg-type]
    )
