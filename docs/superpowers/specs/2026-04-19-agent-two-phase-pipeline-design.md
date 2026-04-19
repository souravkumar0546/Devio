# Devio Agent: Two-Phase Pipeline Design

## Problem

The current agent is a single monolithic LLM call that either:
- Refuses to fill analysis fields (5-Why, RCA, CAPA) from short descriptions
- Or fills everything including facts it shouldn't invent (PR numbers, employee IDs)

There's no deterministic control over which fields get filled, which get asked about, and which get auto-filled from session data.

## Design Decisions (from brainstorming)

1. **Fill everything the AI can derive**, even from minimal input — full analysis chain in one pass
2. **Auto-fill initiator** from session login data (name, employee ID, department)
3. **Ask targeted questions** prioritized by what unlocks the most additional fields
4. **Smart merge** on follow-up — update affected fields, leave unaffected alone
5. **Flag low-confidence fields** in chat, but still fill them

## Architecture: Two-Phase Pipeline

```
User Message
    |
    v
PRE-PROCESSING (zero tokens)
    - Auto-fill initiator from session (name, emp ID, department)
    - Auto-fill historical_timeframe = "12 months"
    - Build current field state snapshot
    - Compute priority questions (empty user-fields ranked by unlock potential)
    |
    v
PHASE 1: ANALYZE & EXTRACT (single LLM call, ~4K tokens)
    Input: user message + last 3 messages + current field state summary
    Output (structured via tool call):
        - extractions[]: { field_id, raw_value, confidence }
        - affected_fields[]: field IDs to rewrite due to new info
        - intent: "new_info" | "correction" | "question" | "command"
    |
    v
SMART MERGE (zero tokens)
    - New fields: queue for Phase 2 writing
    - Affected existing fields: queue for Phase 2 rewrite
    - Unaffected filled fields: leave alone
    - User-edited fields (last_edited_by = "user"): NEVER overwrite
    |
    v
PHASE 2: WRITE GMP SECTIONS (LLM calls, parallel via asyncio.gather)
    For each field queued:
        Input: raw facts for THIS field + one style example + field-specific SOP rule
        Output: formal GMP prose for this one field
    Only fires for fields that actually changed.
    |
    v
POST-PROCESSING (zero tokens)
    - Sanitize short fields (source_type, source_category via regex)
    - Strip markdown from all output
    - Validate SOP compliance (existing sop_rules.py)
    - Build chat response:
        - 1-2 sentences about what was filled
        - Top 2-3 priority questions (deterministic, not LLM-decided)
        - Low-confidence field flags
    - Update phase based on coverage %
```

## Field Classification

Every field has a hardcoded classification:

### Session Fields (auto-filled from login, never ask)
- `initiator` — "{name}, Employee ID: {emp_id}, {department}"

### User Fields (only user can provide, ask if missing)
- `document_ref_number`
- `investigation_team`
- `sequence_of_events`
- `immediate_actions`
- `reference_docs`
- `historical_similar_events`
- `historical_data_source`
- `gemba_walk`

### Analysis Fields (agent MUST fill from whatever info it has)
- `description`
- `source_type`, `source_category`
- `preliminary_impact`
- `five_why`, `root_causes`, `brainstorming`, `fishbone`, `process_mapping`, `fault_tree`, `pareto`
- `data_summary`
- All 6 impact assessment fields
- `corrections`, `corrective_actions`, `preventive_actions`
- `conclusion`

### Auto Fields (filled by code, no LLM tokens)
- `historical_timeframe` — always "12 months" per SOP 7.4.3.1
- `historical_justification` — empty unless timeframe < 12mo
- `historical_root_cause_eval` — only populated if similar events exist
- `abbreviations` — scraped from written content via regex

## Priority Question Ranking

When asking the user for missing info, prioritize by unlock potential:

| Rank | Field | Unlocks |
|------|-------|---------|
| 1 | `immediate_actions` | corrections, better CAPA, better conclusion |
| 2 | `sequence_of_events` | better 5-Why chain, root cause, process_mapping |
| 3 | `reference_docs` | equipment-specific impact, abbreviations |
| 4 | `document_ref_number` | historical_root_cause_eval, historical_similar_events |
| 5 | `investigation_team` | cosmetic only |
| 6 | `historical_data_source` | historical_root_cause_eval |
| 7 | `gemba_walk` | optional RCA tool |
| 8 | `historical_similar_events` | historical_root_cause_eval |

Ask top 2-3 missing fields per turn. Never ask for `initiator` (session data).

## Smart Merge Rules

On follow-up messages:
1. **intent = "new_info"**: Extract new facts, identify which existing fields are affected, rewrite only those + any new fields
2. **intent = "correction"**: User is fixing something — update the specific field(s) mentioned, cascade to dependent fields (e.g., correcting root cause → rewrite CAPA + conclusion)
3. **intent = "question"**: User asking about the form/process — respond only, no field changes
4. **intent = "command"**: User says "complete it" / "fill everything" — re-run full analysis on all empty analysis fields
5. **Never overwrite** fields where `last_edited_by = "user"` unless the user explicitly asks

## Phase 1 Prompt (Analyze & Extract)

Focused prompt that tells the LLM:
- Here's the user's message and recent context
- Here's what's already filled in the template
- You are a senior GMP QA expert at Syngene
- For analysis fields: derive the full investigation chain (description -> source type -> impact -> 5-Why -> root cause -> CAPA -> conclusion)
- For user fields: do NOT invent — only extract if user explicitly stated
- Return: extractions with confidence, list of affected existing fields, intent classification

## Phase 2 Prompt (Write GMP Sections)

Per-field prompt:
- You are writing section {X} of FORM-GMP-QA-0504
- Here are the raw facts extracted for this field: {facts}
- Here is an example of how this section is written at Syngene: {style_example}
- Write formal GMP prose. Plain text, no markdown. Match the depth and tone of the example.
- For this field specifically: {field_specific_sop_rule}

## Chat Response Construction (Deterministic)

```python
response_parts = []

# What was done
filled_count = len(newly_filled_fields)
updated_count = len(rewritten_fields)
if filled_count:
    response_parts.append(f"I've filled {filled_count} sections of the investigation report based on your description.")
if updated_count:
    response_parts.append(f"Updated {updated_count} sections with the new information.")

# Low confidence flags
low_conf = [f for f in extractions if f.confidence < 0.6]
if low_conf:
    names = ", ".join(field_label(f.field_id) for f in low_conf[:3])
    response_parts.append(f"Note: {names} may need your review — I had limited information for these.")

# Priority questions (deterministic, not LLM-decided)
missing_user_fields = get_empty_user_fields_by_priority(session)
if missing_user_fields:
    top_questions = missing_user_fields[:3]
    q_text = format_questions(top_questions)
    response_parts.append(f"To strengthen the report, could you tell me: {q_text}")
```

## Files to Change

| File | Change |
|------|--------|
| `backend/app/core/agent.py` | Full rewrite: two-phase pipeline, smart merge, deterministic chat response |
| `backend/app/generation/llm.py` | Add `analyze_and_extract()` and `write_section()` methods to providers |
| `backend/app/core/prompts.py` | Phase 1 and Phase 2 prompt templates |
| `backend/app/core/field_config.py` | New file: field classifications, priority rankings, unlock mappings |
| `backend/app/core/sop_rules.py` | No change |
| `backend/app/generation/style.py` | No change (already has per-section extraction) |
| `backend/app/models/session.py` | No change (already has facts, user_entities, field_edit_history) |
| `backend/app/models/template.py` | No change |
| Frontend | No change (already wires field edits to backend) |

## Token Budget

| Step | Input | Output | Total |
|------|-------|--------|-------|
| Phase 1 (analyze) | ~3K | ~1K | ~4K |
| Phase 2 (per field, ~20 fields) | ~800 each | ~400 each | ~24K total |
| Chat response | 0 (deterministic) | 0 | 0 |
| **Total first message** | | | **~28K** |
| **Follow-up (3 fields)** | | | **~4-7K** |

Phase 2 fields run in parallel via asyncio.gather, so wall-clock time is ~1 Phase 2 call, not 20.
