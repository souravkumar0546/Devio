# Scorecard-Driven Report Preparation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The agent prepares investigation reports to satisfy the applicable Syngene QA scoring checklist (Annexure-02 for Major/Critical/OOS/OOT/complaints, Annexure-03 for Minor), selected case-by-case from the session's category.

**Architecture:** Hybrid ingestion — `rubric_loader.py` parses the two xlsx scorecards at startup (criteria text auto-updates when QA revises an annexure); `rubric_config.py` holds the curated element→field mapping and minimum-info checklists; three seams in `agent.py` consume them (Phase 2 prompt injection, priority-question gating/enrichment, "Scorecard Note:" compliance warnings via new `rubric_rules.py`).

**Tech Stack:** Python 3.9, FastAPI, openpyxl (new), pytest (new — first tests in the repo).

**Spec:** `docs/superpowers/specs/2026-06-11-scorecard-driven-report-prep-design.md`

> ⚠️ **NO GIT COMMITS.** Sourav commits and pushes himself. Every "Checkpoint" step
> just lists the files changed — leave them in the working tree. Never run
> `git commit` or `git push`.

**Working directory for all commands:** `/Users/souravkumar/Desktop/Projects/Devio/backend`
**Python:** always `.venv/bin/python` / `.venv/bin/pip` (the repo venv).

**Source data ground truth** (already verified by dumping both files):
- `data/rubrics/Revised scorecard- Deviaiton (Major & critical), OOS, OOT & customer compliant.xlsx` — Sheet1, A1:H46. 8 sections, 20 element rows. Weights Best(5)/Good(3)/Poor(1); some headers have no Good tier (column D = "NA" or absent).
- `data/rubrics/Revised scorecard_Minor deviations.xlsx` — Sheet1, A1:H42. 8 sections, 16 element rows. Weights vary per header: Best(10)/Poor(5), Best(5)/Poor(1), Best(10)/Good(5)/Poor(3).
- Layout (both files): section header rows like `5.\tInvestigation and Root Cause Analysis:` (column A only); element header rows with `Key Element | Best (n) | [Good (n)] | Poor (n) | Score | Remarks`; element rows with name in column A, Best text in B, Good/NA in D, Poor in F. Header rows can repeat mid-section (Annexure-03 RCA section has two). Trailing rows start with `Note:`, `Acceptance Criteria:`, `Total Score`, `RESULT`, `Scored by:`, `All Key elements`.

---

### Task 1: Dependencies and config

**Files:**
- Modify: `backend/requirements.txt`
- Modify: `backend/app/config.py:31` (after `sop_dir`)

- [ ] **Step 1: Add dependencies**

Append to `backend/requirements.txt`:

```
openpyxl>=3.1
pytest>=8.0
```

- [ ] **Step 2: Add rubrics path to settings**

In `backend/app/config.py`, after the line `sop_dir: Path = data_dir / "sop"` add:

```python
    rubrics_dir: Path = data_dir / "rubrics"
```

- [ ] **Step 3: Install and verify**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/pip install -r requirements.txt -q && .venv/bin/python -c "import openpyxl, pytest; from app.config import settings; print(settings.rubrics_dir, settings.rubrics_dir.exists())"`
Expected: prints the rubrics path and `True`.

- [ ] **Step 4: Checkpoint** — changed: `requirements.txt`, `app/config.py`. No commit.

---

### Task 2: Rubric parser — `rubric_loader.py`

**Files:**
- Create: `backend/app/knowledge/rubric_loader.py`
- Test: `backend/tests/test_rubric_loader.py`

The real xlsx files live in-repo, so they ARE the test fixtures — no synthetic fixtures.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_rubric_loader.py`:

```python
"""Parser tests run against the real scorecard files in backend/data/rubrics/."""

from app.knowledge.rubric_loader import load_rubrics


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/python -m pytest tests/test_rubric_loader.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.knowledge.rubric_loader'`

- [ ] **Step 3: Write the parser**

Create `backend/app/knowledge/rubric_loader.py`:

```python
"""
Parse the QA investigation scoring checklists (Annexure-02 / Annexure-03) from
backend/data/rubrics/*.xlsx into structured rubrics.

The parser anchors on STRUCTURE, not cell coordinates, so it survives row
insertion/removal when QA revises an annexure:
- section header rows:  "5. Investigation and Root Cause Analysis:"  (column A only)
- element header rows:  "Key Element | Best (n) | [Good (n)] | Poor (n) | ..."
  (weights are read from the header text — the two annexures differ only here)
- element rows:         name in column A, Best text in B, Good/"NA" in D, Poor in F
- trailing note/score rows end parsing
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from app.config import settings


@dataclass
class RubricElement:
    rubric_id: str
    section: str
    name: str
    best_text: str
    good_text: Optional[str]
    poor_text: str
    max_score: int


@dataclass
class Rubric:
    rubric_id: str  # "minor" | "major_critical"
    title: str
    elements: list[RubricElement] = field(default_factory=list)


_SECTION_RE = re.compile(r"^(\d+)\.\s*(.+?):?\s*$")
_WEIGHT_RE = re.compile(r"\((\d+)\)")
_STOP_PREFIXES = (
    "note:", "acceptance criteria", "total score", "result",
    "scored by", "all key elements",
)


def _clean(value) -> str:
    """Cell text -> single line: tabs to spaces, newlines to '; ', spaces collapsed."""
    if value is None:
        return ""
    text = str(value).replace("\t", " ")
    text = re.sub(r"\s*\n\s*", "; ", text.strip())
    return re.sub(r"  +", " ", text).strip()


def parse_rubric_xlsx(path: Path) -> Rubric:
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.worksheets[0]
    rubric_id = "minor" if "minor" in path.name.lower() else "major_critical"
    rubric = Rubric(rubric_id=rubric_id, title=_clean(ws.cell(row=1, column=2).value))

    section = ""
    best_weight: Optional[int] = None

    for row in ws.iter_rows(values_only=True):
        a = _clean(row[0] if len(row) > 0 else None)
        b = _clean(row[1] if len(row) > 1 else None)
        if not a and not b:
            continue
        low = a.lower()
        if any(low.startswith(p) for p in _STOP_PREFIXES):
            break

        if low == "key element":
            m = _WEIGHT_RE.search(b)
            best_weight = int(m.group(1)) if m else None
            continue

        section_match = _SECTION_RE.match(a)
        if section_match and not b:
            section = section_match.group(2).strip()
            continue

        if best_weight and a and b:
            d = _clean(row[3] if len(row) > 3 else None)
            rubric.elements.append(RubricElement(
                rubric_id=rubric_id,
                section=section,
                name=a,
                best_text=b,
                good_text=None if (not d or d.upper() == "NA") else d,
                poor_text=_clean(row[5] if len(row) > 5 else None),
                max_score=best_weight,
            ))

    return rubric


def load_rubrics() -> dict[str, Rubric]:
    """Parse every scorecard in data/rubrics/. Any failure degrades, never raises."""
    rubrics: dict[str, Rubric] = {}
    rubrics_dir = settings.rubrics_dir
    if not rubrics_dir.exists():
        print(f"[RUBRICS] Directory not found: {rubrics_dir} — scorecard features disabled")
        return rubrics
    for path in sorted(rubrics_dir.glob("*.xlsx")):
        if path.name.startswith("~$"):  # Excel lock files
            continue
        try:
            rubric = parse_rubric_xlsx(path)
        except Exception as e:
            print(f"[RUBRICS] Failed to parse {path.name}: {e}")
            continue
        if rubric.elements:
            rubrics[rubric.rubric_id] = rubric
        else:
            print(f"[RUBRICS] No elements parsed from {path.name} — skipped")
    return rubrics


# Singleton cache, same pattern as loader.get_examples / get_sop_text
_rubrics_cache: Optional[dict[str, Rubric]] = None


def get_rubrics() -> dict[str, Rubric]:
    global _rubrics_cache
    if _rubrics_cache is None:
        _rubrics_cache = load_rubrics()
    return _rubrics_cache
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/python -m pytest tests/test_rubric_loader.py -v`
Expected: 7 passed. (openpyxl may print a `UserWarning: Failed to load a conditional formatting rule` — harmless, ignore.)

If an inventory count fails, debug with:
`.venv/bin/python -c "from app.knowledge.rubric_loader import load_rubrics; [print(r.rubric_id, el.section, '|', el.name, '|', el.max_score) for r in load_rubrics().values() for el in r.elements]"`

- [ ] **Step 5: Checkpoint** — changed: `app/knowledge/rubric_loader.py`, `tests/test_rubric_loader.py`. No commit.

---

### Task 3: Mapping and selection — `rubric_config.py`

**Files:**
- Create: `backend/app/core/rubric_config.py`
- Test: `backend/tests/test_rubric_config.py`

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_rubric_config.py`:

```python
from app.core import rubric_config
from app.core.rubric_config import (
    adjust_priority_questions,
    check_mapping_integrity,
    get_scorecard_block,
    select_rubric,
)
from app.core.field_config import get_askable_field_ids, get_priority_questions
from app.knowledge.rubric_loader import get_rubrics
from app.models.session import Session
from app.models.template import FieldStatus


def _session(**field_values) -> Session:
    s = Session()
    for fid, value in field_values.items():
        s.fields[fid].value = value
        s.fields[fid].status = FieldStatus.FILLED
    return s


def test_mapping_integrity():
    # Failure messages list the exact orphan names — if QA renames an element,
    # this test (and the startup check) tells you the new parsed name to map.
    assert check_mapping_integrity(get_rubrics()) == []


def test_select_rubric_table():
    assert select_rubric(_session()) is None
    assert select_rubric(_session(source_category="Minor")) == "minor"
    assert select_rubric(_session(source_category="Major")) == "major_critical"
    assert select_rubric(_session(source_category="Critical")) == "major_critical"
    assert select_rubric(_session(source_type="OOS")) == "major_critical"
    assert select_rubric(_session(source_type="OOT")) == "major_critical"
    assert select_rubric(_session(source_type="Customer Complaint")) == "major_critical"
    # OOS/OOT/complaint outranks a contradictory Minor category (Annexure-02 covers them)
    assert select_rubric(_session(source_type="OOS", source_category="Minor")) == "major_critical"
    assert select_rubric(_session(source_type="Deviation")) is None


def test_scorecard_block_for_mapped_field():
    block = get_scorecard_block("root_causes", _session(source_category="Major"))
    assert block.startswith("SCORECARD REQUIREMENTS")
    assert "root cause" in block.lower()


def test_scorecard_block_minor_differs_from_major():
    major = get_scorecard_block("description", _session(source_category="Major"))
    minor = get_scorecard_block("description", _session(source_category="Minor"))
    assert major and minor and major != minor
    assert "5W" in minor  # Annexure-03 wording


def test_scorecard_block_empty_cases():
    assert get_scorecard_block("root_causes", _session()) == ""  # no rubric yet
    assert get_scorecard_block("gemba_walk", _session(source_category="Major")) == ""  # unmapped


def test_capa_field_collects_all_capa_elements():
    # Annexure-02 has three CAPA-section elements; all grade corrective_actions
    block = get_scorecard_block("corrective_actions", _session(source_category="Major"))
    assert "Retraining" in block
    assert "Repeat CAPA" in block


def test_category_question_prepended_when_unknown():
    questions = get_priority_questions(set(get_askable_field_ids()))
    adjusted = adjust_priority_questions(questions, _session())
    assert adjusted[0]["field_id"] == "source_category"
    assert len(adjusted) <= 3


def test_min_info_enrichment_does_not_mutate_originals():
    questions = get_priority_questions({"historical_similar_events"})
    adjusted = adjust_priority_questions(questions, _session(source_category="Major"))
    assert "The scorecard needs:" in adjusted[0]["question"]
    assert "past PR references" in adjusted[0]["question"]
    # the shared QUESTION_PRIORITY dict must not be mutated
    assert "The scorecard needs:" not in questions[0]["question"]


def test_no_rubrics_loaded_noop(monkeypatch):
    monkeypatch.setattr(rubric_config, "get_rubrics", lambda: {})
    questions = get_priority_questions({"historical_similar_events"})
    assert adjust_priority_questions(questions, _session()) == questions
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/python -m pytest tests/test_rubric_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.core.rubric_config'`

- [ ] **Step 3: Write the mapping module**

Create `backend/app/core/rubric_config.py`:

```python
"""
Curated mapping between QA scorecard elements (Annexure-02/03) and template fields.

The criteria TEXT comes from the parsed xlsx (knowledge.rubric_loader — auto-updates
when QA revises an annexure). This module owns the interpretation that cannot come
from the sheets: which element grades which field, what minimum information each
field needs, and which rubric applies to a session.
"""

from __future__ import annotations

import re
from typing import Optional

from app.core.field_config import FIELD_CLASS
from app.knowledge.rubric_loader import get_rubrics


def _norm(name: str) -> str:
    """Normalize an element name so minor wording drift still matches."""
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


# Normalized parsed element name -> template field IDs it grades.
# Keys must match _norm(element.name) of the parsed rubrics; the integrity check
# below (run at startup and in tests) reports any orphan on either side.
ELEMENT_TO_FIELDS: dict[str, list[str]] = {
    "description of the event": ["description"],
    # Annexure-02 initial impact element (multiline name in the sheet)
    "1 affected product materials equipment 2 impact to other sites products and materials": ["preliminary_impact"],
    # Annexure-03 initial impact element
    "affected product materials equipment system": ["preliminary_impact"],
    "immediate action correction": ["immediate_actions", "corrections"],
    "historical check is this a repeat incident": ["historical_similar_events", "historical_data_source"],
    "sequence of events": ["sequence_of_events"],
    "root cause analysis": ["five_why", "root_causes"],
    "in depth evaluation of identified direct cause obvious error human error": ["root_causes"],
    "root cause analysis findings": ["root_causes"],
    "evaluation of root cause with historical check findings": ["historical_root_cause_eval"],
    "impact on quality of product": ["impact_product_quality"],
    "impact on other products": ["impact_other_products"],
    "impact on other batches materials under storage equipment facility systems documents analytical data": ["impact_other_batches"],
    "impact on quality management system compliance and regulatory submission documents": ["impact_qms_regulatory"],
    "impact on validated state of product process or analytical method": ["impact_validated_state"],
    "impact on preventive maintenance calibration or qualification status of equipment utility or facility": ["impact_pm_calibration"],
    "1 capa plan implementation 2 interim actions if applicable": ["corrective_actions", "preventive_actions"],
    "retraining of procedures proposed as only capa for repeat root cause": ["corrective_actions", "preventive_actions"],
    "repeat capa proposed for repeat root cause": ["corrective_actions", "preventive_actions"],
    "summary and conclusion": ["conclusion"],
}

# Parsed elements that intentionally have no scorecard block: classification is
# enforced deterministically (_match_category) and notification evidence has no
# template field.
UNMAPPED_OK: set[str] = {
    "escalation criterion and classification",
}

# Minimum information the scorecard demands, as question-ready phrases.
# Keys must be askable (user/hybrid) fields — they extend priority questions.
MIN_INFO: dict[str, dict[str, list[str]]] = {
    "major_critical": {
        "document_ref_number": ["the PR/document reference number for this investigation"],
        "historical_similar_events": ["past PR references for similar events, or an explicit statement that none were found"],
        "historical_data_source": ["data sources reviewed (TrackWise log, deviation log book, trends, audit reports)"],
        "sequence_of_events": ["chronological step-by-step events with date and time stamps"],
        "investigation_team": ["each member's name, employee ID and department"],
        "immediate_actions": ["actions taken to stop further impact, or justification if none were needed"],
    },
    "minor": {
        "document_ref_number": ["the PR/document reference number for this investigation"],
        "historical_similar_events": ["past PR references for similar events, or an explicit statement that none were found"],
        "historical_data_source": ["data sources reviewed (TrackWise log, deviation log book, trends, audit reports)"],
        "immediate_actions": ["the immediate action/correction taken, if applicable"],
    },
}

CATEGORY_QUESTION: dict = {
    "field_id": "source_category",
    "question": (
        "Should this deviation be investigated as Minor or as Major/Critical? "
        "The QA scorecard requirements differ between the two."
    ),
    "unlocks": [],
}


def _field_value(session, field_id: str) -> str:
    f = session.fields.get(field_id)
    return (f.value or "").strip() if f else ""


def select_rubric(session) -> Optional[str]:
    """Which scorecard applies to this session. None = not determinable yet."""
    source_type = _field_value(session, "source_type").lower()
    if source_type in ("oos", "oot", "customer complaint"):
        return "major_critical"
    category = _field_value(session, "source_category").lower()
    if category == "minor":
        return "minor"
    if category in ("major", "critical"):
        return "major_critical"
    return None


def get_scorecard_block(field_id: str, session) -> str:
    """SCORECARD REQUIREMENTS prompt block for one field, or "" when not applicable."""
    rubric_id = select_rubric(session)
    if rubric_id is None:
        return ""
    rubric = get_rubrics().get(rubric_id)
    if rubric is None:
        return ""
    texts = [
        el.best_text for el in rubric.elements
        if field_id in ELEMENT_TO_FIELDS.get(_norm(el.name), ())
    ]
    if not texts:
        return ""
    bullets = "\n".join(f"- {t}" for t in texts)
    return (
        "SCORECARD REQUIREMENTS (QA will score this section against these criteria; "
        "write so that ALL applicable points are satisfied):\n" + bullets
    )


def adjust_priority_questions(questions: list[dict], session) -> list[dict]:
    """
    Scorecard gating for this turn's priority questions.
    - Rubrics not loaded: unchanged.
    - Category unknown: the category question comes first (it gates everything else).
    - Rubric selected: question wording is extended with the scorecard's minimum info.
    """
    if not get_rubrics():
        return questions
    rubric_id = select_rubric(session)
    if rubric_id is None:
        if not _field_value(session, "source_category"):
            return [CATEGORY_QUESTION] + questions[:2]
        return questions
    min_info = MIN_INFO.get(rubric_id, {})
    adjusted = []
    for q in questions:
        items = min_info.get(q["field_id"])
        if items:
            q = {**q, "question": q["question"].rstrip() + " The scorecard needs: " + "; ".join(items) + "."}
        adjusted.append(q)
    return adjusted


def check_mapping_integrity(rubrics: dict) -> list[str]:
    """Startup sanity check: catches annexure revisions that rename/add elements."""
    problems = []
    for key, field_ids in ELEMENT_TO_FIELDS.items():
        for fid in field_ids:
            if fid not in FIELD_CLASS:
                problems.append(f"ELEMENT_TO_FIELDS['{key}'] -> unknown field '{fid}'")
    for rubric_id, fields in MIN_INFO.items():
        for fid in fields:
            if fid not in FIELD_CLASS:
                problems.append(f"MIN_INFO['{rubric_id}'] -> unknown field '{fid}'")
    parsed = {_norm(el.name) for r in rubrics.values() for el in r.elements}
    if not parsed:
        return problems
    for key in ELEMENT_TO_FIELDS:
        if key not in parsed:
            problems.append(f"Mapped element not found in any parsed rubric: '{key}'")
    for name in sorted(parsed):
        if name not in ELEMENT_TO_FIELDS and name not in UNMAPPED_OK:
            problems.append(f"Parsed element neither mapped nor in UNMAPPED_OK: '{name}'")
    return problems
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/python -m pytest tests/test_rubric_config.py -v`
Expected: 9 passed.

If `test_mapping_integrity` fails, the assertion message lists the exact orphan
names as parsed from the sheets — correct the `ELEMENT_TO_FIELDS` keys to those
strings (they were predicted from a cell dump; the parser output is the truth).

- [ ] **Step 5: Checkpoint** — changed: `app/core/rubric_config.py`, `tests/test_rubric_config.py`. No commit.

---

### Task 4: Compliance checks — `rubric_rules.py`

**Files:**
- Create: `backend/app/core/rubric_rules.py`
- Test: `backend/tests/test_rubric_rules.py`

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_rubric_rules.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/python -m pytest tests/test_rubric_rules.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.core.rubric_rules'`

- [ ] **Step 3: Write the rules module**

Create `backend/app/core/rubric_rules.py`:

```python
"""
Deterministic scorecard-compliance checks (Annexure-02/03), mirroring sop_rules.
Zero-LLM: regex/keyword presence on FILLED fields only — empty fields are handled
by priority questions, not warnings.
"""

from __future__ import annotations

import re

from app.core.rubric_config import select_rubric
from app.knowledge.rubric_loader import get_rubrics
from app.models.session import Session
from app.models.template import FieldStatus

_PR_REF_RE = re.compile(r"\bPR[-\s/]*\d", re.IGNORECASE)
_NONE_FOUND_RE = re.compile(
    r"\bno\s+(similar|such|previous|prior|repeat)\b"
    r"|\bnone\s+(were\s+|was\s+)?(found|identified|observed)\b"
    r"|\bnot\s+(been\s+)?identified\b",
    re.IGNORECASE,
)
_TIMELINE_RE = re.compile(
    r"within\s+\d+|\d+\s*(working\s+)?days?\b|\d+\s*weeks?\b|\d+\s*months?\b|target\s+date",
    re.IGNORECASE,
)
# date (12-Aug-2024, 2024-08-12, 12/08/24, 26Aug2022, 14 Jun 2024) or time (14:30)
_DATETIME_RE = re.compile(
    r"\d{1,2}\s*[-/]?\s*[A-Za-z]{3,9}\s*[-/]?\s*\d{2,4}"
    r"|\d{4}-\d{2}-\d{2}"
    r"|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    r"|\d{1,2}:\d{2}"
)


def _filled_value(fields, field_id: str) -> str:
    f = fields.get(field_id)
    if f is not None and f.status in (FieldStatus.FILLED, FieldStatus.PARTIAL) and f.value:
        return f.value
    return ""


def validate_rubric_compliance(session: Session) -> list[str]:
    """Check filled fields against the applicable scorecard's minimum information."""
    if not get_rubrics():
        return []
    rubric_id = select_rubric(session)
    if rubric_id is None:
        return []

    warnings = []
    fields = session.fields

    hist = _filled_value(fields, "historical_similar_events")
    if hist and not _PR_REF_RE.search(hist) and not _NONE_FOUND_RE.search(hist):
        warnings.append(
            "Historical check should list past PR references for similar events, "
            "or state explicitly that none were found."
        )

    for fid, label in (("corrective_actions", "Corrective actions"),
                       ("preventive_actions", "Preventive actions")):
        value = _filled_value(fields, fid)
        if value and not _TIMELINE_RE.search(value):
            warnings.append(
                f"{label} should state a target timeline for each action "
                f"(e.g. 'Within 30 working days from approval')."
            )

    if rubric_id == "major_critical":
        seq = _filled_value(fields, "sequence_of_events")
        if seq and not _DATETIME_RE.search(seq):
            warnings.append(
                "Sequence of events should be chronological with date/time stamps "
                "for key events."
            )

    return warnings
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/python -m pytest tests/test_rubric_rules.py -v`
Expected: 9 passed (7 specified + 2 added during review to pin lenient PR-citation and date-deadline regexes).

- [ ] **Step 5: Checkpoint** — changed: `app/core/rubric_rules.py`, `tests/test_rubric_rules.py`. No commit.

---

### Task 5: Agent integration — three seams in `agent.py`

**Files:**
- Modify: `backend/app/core/agent.py` (imports; `_write_field_gmp` ~line 227; post-processing ~lines 558-584)
- Test: `backend/tests/test_agent_rubric.py`

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_agent_rubric.py`:

```python
"""Phase 2 prompt assembly: scorecard block present iff a rubric is selected."""

import asyncio

from app.core.agent import _write_field_gmp
from app.models.session import Session
from app.models.template import FieldStatus


class StubProvider:
    def __init__(self):
        self.prompts = []

    async def write_section(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return "Formal GMP text."


def _session(**field_values) -> Session:
    s = Session()
    for fid, value in field_values.items():
        s.fields[fid].value = value
        s.fields[fid].status = FieldStatus.FILLED
    return s


def test_prompt_includes_scorecard_block_when_rubric_selected():
    provider = StubProvider()
    session = _session(source_category="Major")
    fid, text = asyncio.run(
        _write_field_gmp(provider, "root_causes", "Machine was misconfigured.", session)
    )
    assert fid == "root_causes"
    assert text == "Formal GMP text."
    assert "SCORECARD REQUIREMENTS" in provider.prompts[0]


def test_prompt_clean_when_no_rubric():
    provider = StubProvider()
    session = _session()
    asyncio.run(
        _write_field_gmp(provider, "root_causes", "Machine was misconfigured.", session)
    )
    assert "SCORECARD REQUIREMENTS" not in provider.prompts[0]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/python -m pytest tests/test_agent_rubric.py -v`
Expected: FAIL — `test_prompt_includes_scorecard_block_when_rubric_selected` fails on the `"SCORECARD REQUIREMENTS" in provider.prompts[0]` assertion (the block isn't injected yet). The no-rubric test may already pass.

- [ ] **Step 3: Add imports to agent.py**

In `backend/app/core/agent.py`, next to the existing `from app.core.sop_rules import validate_sop_compliance` import, add:

```python
from app.core.rubric_config import adjust_priority_questions, get_scorecard_block
from app.core.rubric_rules import validate_rubric_compliance
```

- [ ] **Step 4: Seam 1 — inject the scorecard block in `_write_field_gmp`**

In `_write_field_gmp` (around line 227), directly after:

```python
    prompt = PHASE2_SYSTEM.format(
        field_label=field.label,
        field_section=field.section,
        sop_rule=sop_rule,
        raw_facts=raw_value,
        style_example=style_ex,
    )
```

add:

```python
    scorecard_block = get_scorecard_block(field_id, session)
    if scorecard_block:
        prompt += "\n" + scorecard_block
```

- [ ] **Step 5: Seam 2 — gate/enrich priority questions**

In `process_user_message`, replace:

```python
    priority_questions = get_priority_questions(empty_user_fields)
```

with:

```python
    priority_questions = get_priority_questions(empty_user_fields)
    priority_questions = adjust_priority_questions(priority_questions, session)
```

- [ ] **Step 6: Seam 3 — scorecard compliance warnings**

In `process_user_message`, replace:

```python
    # SOP compliance check
    warnings = validate_sop_compliance(session)
```

with:

```python
    # SOP compliance check
    warnings = validate_sop_compliance(session)

    # Scorecard compliance check (Annexure-02/03)
    rubric_warnings = validate_rubric_compliance(session)
```

and replace:

```python
    # Append SOP warnings
    if warnings:
        agent_text += "\n\n" + "\n".join(f"SOP Note: {w}" for w in warnings)
```

with:

```python
    # Append SOP warnings
    if warnings:
        agent_text += "\n\n" + "\n".join(f"SOP Note: {w}" for w in warnings)

    # Append scorecard warnings
    if rubric_warnings:
        agent_text += "\n\n" + "\n".join(f"Scorecard Note: {w}" for w in rubric_warnings)
```

- [ ] **Step 7: Run the new test, then the whole suite**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/python -m pytest tests/ -v`
Expected: all tests pass (7 + 9 + 9 + 3 = 28; the third agent test pins same-turn category extraction reaching Phase 2 prompts).

- [ ] **Step 8: Checkpoint** — changed: `app/core/agent.py`, `tests/test_agent_rubric.py`. No commit.

---

### Task 6: Startup wiring and end-to-end verification

**Files:**
- Modify: `backend/app/main.py:10-26` (imports + lifespan)

- [ ] **Step 1: Preload rubrics in lifespan**

In `backend/app/main.py`, change the imports line:

```python
from app.knowledge.loader import get_examples, get_sop_text
```

to:

```python
from app.knowledge.loader import get_examples, get_sop_text
from app.knowledge.rubric_loader import get_rubrics
from app.core.rubric_config import check_mapping_integrity
```

and inside `lifespan`, after the `sop` lines and before `print("Ready.")`, add:

```python
    rubrics = get_rubrics()
    if rubrics:
        for rid, rubric in rubrics.items():
            print(f"  Loaded scorecard rubric '{rid}' ({len(rubric.elements)} elements)")
        for problem in check_mapping_integrity(rubrics):
            print(f"  [RUBRIC WARNING] {problem}")
    else:
        print("  No scorecard rubrics loaded — scorecard features disabled")
```

- [ ] **Step 2: Restart the backend and check startup output**

The dev server runs WITHOUT `--reload` — restart it:

Run: `lsof -nP -iTCP:8000 -sTCP:LISTEN -t | xargs kill; cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000` (in background)
Expected startup output includes:
```
  Loaded scorecard rubric 'major_critical' (20 elements)
  Loaded scorecard rubric 'minor' (16 elements)
```
and NO `[RUBRIC WARNING]` lines.

- [ ] **Step 3: Live smoke test through the API**

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"name":"Plan Smoke","employee_id":"TEST-002","department":"QA"}' | .venv/bin/python -c "import sys,json;print(json.load(sys.stdin)['token'])")
SID=$(curl -s -X POST http://127.0.0.1:8000/api/sessions/ -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{}' | .venv/bin/python -c "import sys,json;print(json.load(sys.stdin)['session_id'])")
curl -s -X POST "http://127.0.0.1:8000/api/chat/$SID" -F "message=Yesterday at 2 PM the EDMS server went down for 3 hours in the QA office. Documents could not be accessed. IT restored it from backup." | .venv/bin/python -m json.tool
```

Expected in the response `message`: the category question ("Should this deviation be investigated as Minor or as Major/Critical?") because no category is set yet (EDMS may auto-classify as Minor — if `source_category` got filled, the question is absent and that's also correct).

Then instruct the category and check rubric behavior:

```bash
curl -s -X POST "http://127.0.0.1:8000/api/chat/$SID" -F "message=Investigate this as a Major deviation. No PR number assigned yet." | .venv/bin/python -m json.tool
```

Expected: backend log shows Phase 2 rewrites; response may contain "Scorecard Note:" lines (e.g. historical check / CAPA timelines) and enriched questions mentioning what the scorecard needs.

- [ ] **Step 4: Full test suite one last time**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && .venv/bin/python -m pytest tests/ -v`
Expected: 28 passed.

- [ ] **Step 5: Final checkpoint** — full changed-file list for Sourav to review and commit:
  - `backend/requirements.txt`
  - `backend/app/config.py`
  - `backend/app/knowledge/rubric_loader.py` (new)
  - `backend/app/core/rubric_config.py` (new)
  - `backend/app/core/rubric_rules.py` (new)
  - `backend/app/core/agent.py`
  - `backend/app/main.py`
  - `backend/tests/test_rubric_loader.py` (new)
  - `backend/tests/test_rubric_config.py` (new)
  - `backend/tests/test_rubric_rules.py` (new)
  - `backend/tests/test_agent_rubric.py` (new)

  **No commit — Sourav commits and pushes.**
