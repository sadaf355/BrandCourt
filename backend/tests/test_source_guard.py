from app.services.source_guard import (
    DOWNGRADE_NOTE,
    enforce_source_required,
    has_valid_source,
)

FACT = {"type": "approved_fact", "source_ref": "FACT-RESULTS v1", "text": "4 weeks"}
RULE = {"type": "active_rule", "source_ref": "IN-5 v1"}
PACK = {"type": "policy_pack", "source_ref": "BrandCourt starter policy pack"}


def test_error_verdict_without_evidence_goes_to_human_review():
    verdict, rationale, downgraded = enforce_source_required("unsupported", "No approved fact found.", [])
    assert verdict == "needs_human_review"
    assert downgraded is True
    assert rationale.endswith(DOWNGRADE_NOTE)


def test_blank_or_placeholder_source_refs_do_not_count():
    for bad in ("", "  ", "unknown", "N/A", None):
        evidence = [{"type": "approved_fact", "source_ref": bad}]
        assert has_valid_source(evidence) is False
        assert enforce_source_required("contradicted", "x", evidence)[0] == "needs_human_review"


def test_untyped_evidence_does_not_count():
    evidence = [{"type": "model_note", "source_ref": "some model said so"}]
    assert enforce_source_required("outdated", "x", evidence)[0] == "needs_human_review"


def test_cited_error_verdicts_are_kept():
    for evidence in ([FACT], [RULE], [PACK]):
        verdict, rationale, downgraded = enforce_source_required("contradicted", "because", evidence)
        assert (verdict, rationale, downgraded) == ("contradicted", "because", False)


def test_non_error_verdicts_pass_through_untouched():
    for verdict in ("supported", "needs_human_review", None):
        assert enforce_source_required(verdict, "r", []) == (verdict, "r", False)


def test_strict_mode_excludes_policy_pack():
    assert has_valid_source([PACK]) is True
    assert has_valid_source([PACK], strict=True) is False
    assert has_valid_source([FACT], strict=True) is True
