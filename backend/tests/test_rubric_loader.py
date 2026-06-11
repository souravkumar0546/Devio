"""Parser tests run against the real scorecard files in backend/data/rubrics/."""

import pytest

from app.config import settings
from app.knowledge.rubric_loader import load_rubrics

pytestmark = pytest.mark.skipif(
    not (settings.rubrics_dir.exists() and any(settings.rubrics_dir.glob("*.xlsx"))),
    reason="scorecard xlsx files not present (backend/data/ is gitignored)",
)


def test_both_rubrics_load():
    rubrics = load_rubrics()
    assert set(rubrics) == {"minor", "major_critical"}
    assert "ANNEXURE-02" in rubrics["major_critical"].title
    assert "ANNEXURE-03" in rubrics["minor"].title


def test_major_critical_element_inventory():
    rubric = load_rubrics()["major_critical"]
    assert len(rubric.elements) == 20
    assert len({el.section for el in rubric.elements}) == 8


def test_minor_element_inventory():
    rubric = load_rubrics()["minor"]
    assert len(rubric.elements) == 16
    assert len({el.section for el in rubric.elements}) == 8


def test_weights_come_from_headers():
    rubrics = load_rubrics()
    minor_rca = next(el for el in rubrics["minor"].elements if el.name == "Root cause analysis")
    major_rca = next(el for el in rubrics["major_critical"].elements if el.name == "Root cause analysis")
    assert minor_rca.max_score == 10
    assert major_rca.max_score == 5


def test_good_tier_optional():
    major = load_rubrics()["major_critical"]
    description = next(el for el in major.elements if el.name == "Description of the Event")
    rca = next(el for el in major.elements if el.name == "Root cause analysis")
    assert description.good_text is None  # column D is "NA"
    assert rca.good_text is not None      # has a Good (3) anchor


def test_anchor_text_and_section():
    minor = load_rubrics()["minor"]
    rca = next(el for el in minor.elements if el.name == "Root cause analysis")
    assert "Appropriate investigational tool" in rca.best_text
    assert rca.section == "Investigation and Root Cause Analysis"


def test_missing_dir_degrades(monkeypatch, tmp_path):
    from app.config import settings
    monkeypatch.setattr(settings, "rubrics_dir", tmp_path / "missing")
    assert load_rubrics() == {}
