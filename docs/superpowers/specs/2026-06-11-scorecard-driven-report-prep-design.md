# Devio: Scorecard-Driven Report Preparation Design

## Problem

The Syngene QA business team reviewed the agent's preliminary output and provided two
scoring checklists ("revised scorecards") that QA reviewers use to grade completed GMP
investigation reports:

- `backend/data/rubrics/Revised scorecard- Deviaiton (Major & critical), OOS, OOT & customer compliant.xlsx`
  — **Annexure-02**: Critical & Major deviations, OOS, OOT, customer complaints.
  8 sections, ~17 key elements, anchored Best (5) / Good (3) / Poor (1).
  Acceptance: total ≥ 80/100 AND every key element ≥ 3.
- `backend/data/rubrics/Revised scorecard_Minor deviations.xlsx`
  — **Annexure-03**: Minor deviations. Same 8 sections, condensed elements,
  weights Best (10/5) / Good (5) / Poor (5/3/1). Acceptance: total ≥ 80/100.

Business requirement (email, 2026-06): the agent is instructed **case by case** whether a
deviation is Minor or Major/Critical, and must prepare the report **in line with the
applicable scorecard**, covering at least the **minimum information** it specifies. The
two scorecards are the complete input (the "RCA details" mentioned in the email refers to
the RCA sections inside them, not a third file).

This is a write-time requirement: no grading UI, no score output. The report content
itself must be prepared to scorecard standard.

## Design Decisions (from brainstorming)

1. **Hybrid ingestion (Approach C)**: parse the xlsx files at startup for the criteria
   text (auto-updates when QA revises an annexure); keep the element→field mapping and
   minimum-information checklists curated in code (interpretation that can't be derived
   from the sheets).
2. **Rubric selection keys off existing fields** — no new field, no UI: `source_type`
   OOS/OOT/customer-complaint → Annexure-02; deviations by `source_category`
   (Minor → Annexure-03, Major/Critical → Annexure-02). The case-by-case instruction
   arrives in chat and Phase 1 already extracts it into `source_category`.
3. **Gaps surface as questions + notes** (chosen over silent prompts-only or
   pre-export check): scorecard minimum-info drives the existing priority-question
   mechanism, and shortfalls emit "Scorecard Note:" chat warnings mirroring the
   existing "SOP Note:" mechanism.
4. **Graceful degradation everywhere**: missing folder, unparseable xlsx, or unset
   category → current behavior, never block chat.

## Flow Change Summary

Startup loads the scorecards; the user's case-by-case Minor/Major instruction selects
one; that selection (a) injects write-to-Best criteria into every Phase 2 section
prompt, (b) targets priority questions at the scorecard's minimum information, and
(c) adds Scorecard Notes in chat when a filled section still falls short. Coverage,
phases, template panel, and .docx export are untouched.

```
STARTUP (lifespan)
    - get_rubrics() parses both xlsx -> {minor, major_critical} rubric objects (cached)
    - mapping integrity check -> print warnings for orphan elements/fields

PER MESSAGE (process_user_message)
    Phase 1 (unchanged) — may extract source_category from "investigate as minor/major"
    Smart merge (unchanged)
    Phase 2 _write_field_gmp:
        + if select_rubric(session) and field is mapped:
              append SCORECARD REQUIREMENTS block (element's Best anchor text)
    Post-processing:
        + category unset -> top priority question: "Minor or Major/Critical?"
        + category set   -> unmet MIN_INFO items appended to field question wording
        + validate_rubric_compliance(session) -> "Scorecard Note: ..." lines
          appended next to SOP Notes
```

## Component 1: Rubric parser — `backend/app/knowledge/rubric_loader.py`

New module; `openpyxl` added to `requirements.txt`.

Parses every `.xlsx` in `backend/data/rubrics/`. Anchors on **structure, not cell
coordinates**, so it survives row insertion/removal when QA revises an annexure:

- **Rubric identity**: filename containing `minor` (case-insensitive) → `minor`;
  otherwise → `major_critical`.
- **Section headers**: rows whose first cell matches `^\d+\.\s*(.+?):?\s*$`
  (e.g. "5. Investigation and Root Cause Analysis"). Tab characters stripped.
- **Element header rows**: rows containing `Key Element` in column A; the
  `Best (n)` / `Good (n)` / `Poor (n)` weights are parsed from the header text of
  columns B/D/F — this is the only place weights come from, which is how the two
  annexures' different weightings are handled without special-casing.
- **Element rows**: the row(s) following a header row until the next section/header/
  note row. Captured as
  `RubricElement {rubric_id, section, name, best_text, good_text, poor_text, max_score}`.
  `good_text` is `None` when column D holds "NA". Cell text is cleaned: newlines
  normalized to `; `-separated clauses, whitespace collapsed, full text retained
  (no truncation).
- **Stop rows**: rows starting with `Note:`, `Acceptance Criteria:`, `Total Score`,
  `RESULT`, `Scored by:` end element capture.

API mirrors `loader.py`: `load_rubrics() -> dict[str, Rubric]` plus cached
`get_rubrics()`; preloaded in the FastAPI lifespan with a startup print of element
counts per rubric.

**Failure handling**: missing `rubrics/` dir → `{}` with a printed warning (same
degradation as `examples/`); a file that raises during parse is skipped with a warning,
the other file still loads. `get_rubrics()` returning `{}` disables all rubric features.

## Component 2: Curated mapping — `backend/app/core/rubric_config.py`

Hand-written interpretation layer, following the `field_config.py` style:

- `ELEMENT_TO_FIELDS: dict[str, list[str]]` — rubric element name → form field IDs.
  Lookup is normalized (lowercase, punctuation/whitespace collapsed) so minor wording
  drift between annexure revisions still matches. Elements spanning several fields map
  to all of them (e.g. the CAPA element → `corrective_actions`, `preventive_actions`).
  The six Final Impact elements map 1:1 onto the six `impact_*` fields. Sequence of
  Events (Annexure-02 only) → `sequence_of_events`. Elements with no form counterpart
  (e.g. Annexure-02's retraining/repeat-CAPA check rows) map into the CAPA fields'
  criteria rather than being dropped.
- `MIN_INFO: dict[str, dict[str, list[str]]]` — `{rubric_id: {field_id: [items]}}`,
  question-ready phrases distilled from the scorecards, e.g. for `historical_review`
  (major_critical): "past PR references for similar events", "data sources reviewed
  (TrackWise log, deviation log, trends, audit reports)", "12-month timeframe or
  justification if shorter". For CAPA fields: "responsible person and target date per
  action", "CAPA mapped to each listed root cause".
- `select_rubric(session) -> str | None` — using the exact field values enforced by
  `_match_source_type` / `_match_category`: `source_type` ∈ {"OOS", "OOT",
  "Customer Complaint"} → `"major_critical"`; else `source_category` "Minor" →
  `"minor"`, "Major" or "Critical" → `"major_critical"`; else `None`.
- `check_mapping_integrity(rubrics) -> list[str]` — run at startup: every
  `ELEMENT_TO_FIELDS` key must match a parsed element (per rubric where expected),
  every field ID must exist in `FIELD_CLASS`, and every parsed element must be either
  mapped or in an explicit `UNMAPPED_OK` set. Mismatches print warnings (a renamed
  element in a revised xlsx is caught at boot, not silently dropped).

## Component 3: Agent integration — three seams in `agent.py` + new `rubric_rules.py`

1. **Phase 2 prompt injection** (`_write_field_gmp`): when `select_rubric(session)`
   returns a rubric and the field maps to an element, append to the writing prompt:

   ```
   SCORECARD REQUIREMENTS (QA will score this section against these; write to meet ALL):
   <element.best_text>
   ```

   Minor sessions therefore get Annexure-03 anchors; Major/Critical get Annexure-02.
   Unmapped fields and `None` rubric → prompt unchanged.

2. **Priority questions** (post-processing, around `get_priority_questions`):
   - Category unset and not derivable → prepend the question
     "Should this deviation be investigated as Minor or as Major/Critical? The QA
     scorecard differs." ahead of the existing ranked questions (still max 3 total).
   - Category set → for each empty/partial user+hybrid field that has `MIN_INFO`
     entries, extend that field's question wording with the missing items.

3. **Compliance notes** — new `backend/app/core/rubric_rules.py` exposing
   `validate_rubric_compliance(session) -> list[str]`, mirroring
   `sop_rules.validate_sop_compliance`. Deterministic, zero-LLM checks of **filled**
   fields against `MIN_INFO`, e.g.: historical review filled but no `PR`-style
   reference pattern and no "no similar" statement → warning; CAPA filled but no
   date-like token → warning. Called next to the SOP check; results appended to the
   chat response as `Scorecard Note: <warning>` lines. Empty fields are never warned
   about (questions cover those).

## What Does NOT Change

- No UI work; no new endpoints; no new session fields.
- No .docx/report changes — `generation/report.py` untouched; the report improves only
  through better field content.
- No scoring engine, no score display (explicitly out of scope per business email).
- Phase 1 prompts, smart merge, coverage/phase computation: untouched.

## Testing

First real tests in the repo; `pytest` is added to `requirements.txt` (the repo's
single dependency file — no separate dev-requirements convention exists).

1. **Parser tests** against the two real xlsx files (they live in-repo, so they are the
   fixtures): both rubrics load; expected section count (8 each); known element present
   with correct `max_score` (e.g. minor "Root cause analysis" Best = 10); a known
   anchor phrase appears in `best_text`; `good_text is None` where column D is NA.
2. **Mapping integrity test**: `check_mapping_integrity(get_rubrics())` returns no
   warnings.
3. **`select_rubric` table test**: OOS/OOT/complaint → major_critical; Minor → minor;
   Major/Critical → major_critical; unset → None.
4. **Prompt assembly test**: for a mapped field on a Minor session,
   `_write_field_gmp`'s prompt contains the Annexure-03 anchor text; for `None`
   rubric it doesn't (LLM call mocked/stubbed).
5. **Compliance test**: session with filled historical review lacking PR references →
   warning produced; with PR reference → no warning.

## Risks / Notes

- The xlsx cell text contains typos and merged-cell quirks; the parser treats text as
  opaque criteria (cleaning whitespace only), so typos flow into prompts. Acceptable:
  LLMs are robust to them, and fidelity to the controlled QA document is preferable to
  silent rewording.
- `openpyxl` is a new runtime dependency (startup parse). It is pure-Python; no system
  packages needed.
- If both `source_type` (e.g. OOS) and a contradictory `source_category` (Minor) are
  set, `source_type` wins — Annexure-02 explicitly covers OOS/OOT/complaints
  regardless of category.
- Scorecard requirements may ask for facts the agent must never invent (PR numbers,
  batch numbers). The block is injected into *writing* prompts only; fact invention
  remains governed by the existing field-class rules — missing user-owned facts are
  asked for via questions, not fabricated to satisfy the rubric.
