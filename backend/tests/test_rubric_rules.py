import pytest

from app.config import settings

pytestmark = pytest.mark.skipif(
    not (settings.rubrics_dir.exists() and any(settings.rubrics_dir.glob("*.xlsx"))),
    reason="scorecard xlsx files not present (backend/data/ is gitignored)",
)

from app.core.rubric_rules import validate_rubric_compliance
from app.models.session import Session
from app.models.template import FieldStatus


def _session(**field_values) -> Session:
    s = Session()
    for fid, value in field_values.items():
        s.fields[fid].value = value
        s.fields[fid].status = FieldStatus.FILLED
    return s


def test_no_rubric_no_warnings():
    s = _session(historical_similar_events="Similar events were reviewed last year.")
    assert validate_rubric_compliance(s) == []


def test_historical_without_pr_reference_warns():
    s = _session(source_category="Major",
                 historical_similar_events="Similar events were observed in the past year.")
    assert any("PR references" in w for w in validate_rubric_compliance(s))


def test_historical_with_pr_reference_passes():
    s = _session(source_category="Major",
                 historical_similar_events="One similar event was found: PR-2024-0117.")
    assert not any("PR references" in w for w in validate_rubric_compliance(s))


def test_historical_none_found_passes():
    s = _session(source_category="Major",
                 historical_similar_events="No similar events were identified in the last 12 months.")
    assert not any("PR references" in w for w in validate_rubric_compliance(s))


def test_capa_without_timeline_warns():
    s = _session(source_category="Minor",
                 corrective_actions="1. Update the SOP and retrain staff. (QA)")
    assert any("timeline" in w for w in validate_rubric_compliance(s))


def test_capa_with_timeline_passes():
    s = _session(source_category="Minor",
                 corrective_actions="1. Update the SOP. (QA, within 30 working days from approval)")
    assert not any("timeline" in w for w in validate_rubric_compliance(s))


def test_sequence_datetime_check_major_only():
    text = "The operator loaded the batch and the system flagged an error."
    major = _session(source_category="Major", sequence_of_events=text)
    minor = _session(source_category="Minor", sequence_of_events=text)
    assert any("date/time" in w for w in validate_rubric_compliance(major))
    assert not any("date/time" in w for w in validate_rubric_compliance(minor))


def test_historical_pr_citation_styles_pass():
    for text in ("Ref PR No. 2024-117 was reviewed.",
                 "See PR# 2024-117.",
                 "Logged as PR no: 12345."):
        s = _session(source_category="Major", historical_similar_events=text)
        assert not any("PR references" in w for w in validate_rubric_compliance(s)), text


def test_capa_date_based_deadlines_pass():
    for text in ("1. Revise SOP. Target completion date: 30-Sep-2024.",
                 "1. Revise SOP. TCD: 30-Sep-2024.",
                 "1. Revise SOP by 30-Sep-2024."):
        s = _session(source_category="Minor", corrective_actions=text)
        assert not any("timeline" in w for w in validate_rubric_compliance(s)), text
