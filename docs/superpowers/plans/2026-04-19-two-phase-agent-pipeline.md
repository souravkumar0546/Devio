# Two-Phase Agent Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the single monolithic LLM call with a two-phase pipeline (Analyze & Extract -> Write GMP Sections) that fills the maximum number of fields from minimal user input, asks targeted questions for what's missing, and does smart merges on follow-up messages.

**Architecture:** Phase 1 is a single LLM call that extracts raw facts + classifies intent + identifies affected fields. Phase 2 runs parallel LLM calls (via asyncio.gather) to write formal GMP prose for each field that needs writing. Pre/post-processing is deterministic code: auto-fill session fields, sanitize, build chat response with priority questions.

**Tech Stack:** Python 3.9+, FastAPI, Azure OpenAI (GPT 5.3 default), Anthropic Claude, asyncio, pydantic

---

## File Map

| File | Action | Responsibility |
|------|--------|---------------|
| `backend/app/core/field_config.py` | Create | Field classifications, priority rankings, unlock mappings, question templates |
| `backend/app/core/prompts.py` | Rewrite | Phase 1 and Phase 2 prompt templates |
| `backend/app/generation/llm.py` | Modify | Add `analyze_and_extract()` and `write_section()` methods to both providers |
| `backend/app/core/agent.py` | Rewrite | Two-phase pipeline orchestrator with smart merge and deterministic chat response |

No frontend changes. No model changes. `sop_rules.py`, `style.py`, `session.py`, `template.py` stay unchanged.

---

### Task 1: Create Field Configuration Module

**Files:**
- Create: `backend/app/core/field_config.py`

This module is the single source of truth for how the agent treats each field. It's pure data — no LLM calls, no IO.

- [ ] **Step 1: Create field_config.py with classifications, priority rankings, and question templates**

```python
"""
Field classification and priority configuration.
Single source of truth for how the agent treats each of the 35 template fields.
"""

from __future__ import annotations


# ── Field classifications ──
# "session"  = auto-filled from login session, never ask user
# "user"     = only user can provide, ask if missing
# "analysis" = agent MUST fill using QA expertise, even from minimal info
# "auto"     = filled by deterministic code, no LLM needed

FIELD_CLASS: dict[str, str] = {
    # Session fields
    "initiator": "session",

    # User fields — only user can provide these
    "document_ref_number": "user",
    "investigation_team": "user",
    "sequence_of_events": "user",
    "immediate_actions": "user",
    "reference_docs": "user",
    "historical_similar_events": "user",
    "historical_data_source": "user",
    "gemba_walk": "user",

    # Analysis fields — agent MUST fill from whatever it has
    "description": "analysis",
    "source_type": "analysis",
    "source_category": "analysis",
    "preliminary_impact": "analysis",
    "five_why": "analysis",
    "root_causes": "analysis",
    "brainstorming": "analysis",
    "fishbone": "analysis",
    "process_mapping": "analysis",
    "fault_tree": "analysis",
    "pareto": "analysis",
    "data_summary": "analysis",
    "impact_product_quality": "analysis",
    "impact_other_products": "analysis",
    "impact_other_batches": "analysis",
    "impact_qms_regulatory": "analysis",
    "impact_validated_state": "analysis",
    "impact_pm_calibration": "analysis",
    "corrections": "analysis",
    "corrective_actions": "analysis",
    "preventive_actions": "analysis",
    "conclusion": "analysis",
    "historical_root_cause_eval": "analysis",

    # Auto fields — filled by code
    "historical_timeframe": "auto",
    "historical_justification": "auto",
    "abbreviations": "auto",
}


# ── Priority question ranking ──
# Ordered by how many other fields they unlock / improve.
# When asking user for missing info, ask top 2-3 from this list.

QUESTION_PRIORITY: list[dict] = [
    {
        "field_id": "immediate_actions",
        "question": "What immediate actions were taken to contain the issue?",
        "unlocks": ["corrections", "corrective_actions", "conclusion"],
    },
    {
        "field_id": "sequence_of_events",
        "question": "Can you walk me through the sequence of events — what happened step by step?",
        "unlocks": ["five_why", "root_causes", "process_mapping"],
    },
    {
        "field_id": "reference_docs",
        "question": "Which equipment, SOPs, or batch numbers are involved?",
        "unlocks": ["impact_product_quality", "impact_other_batches", "abbreviations"],
    },
    {
        "field_id": "document_ref_number",
        "question": "Do you have a PR number or document reference for this?",
        "unlocks": ["historical_root_cause_eval", "historical_similar_events"],
    },
    {
        "field_id": "investigation_team",
        "question": "Who is on the investigation team? (Name, Employee ID, Department)",
        "unlocks": [],
    },
    {
        "field_id": "historical_data_source",
        "question": "Which data sources were reviewed for historical check (logbooks, TrackWise, etc.)?",
        "unlocks": ["historical_root_cause_eval"],
    },
    {
        "field_id": "gemba_walk",
        "question": "Was a GEMBA walk conducted? If so, what were the findings?",
        "unlocks": [],
    },
    {
        "field_id": "historical_similar_events",
        "question": "Are there any similar past events or PR numbers from historical review?",
        "unlocks": ["historical_root_cause_eval"],
    },
]


# ── SOP rules per field (injected into Phase 2 write prompts) ──

FIELD_SOP_RULES: dict[str, str] = {
    "source_type": 'Must be exactly one of: "Deviation", "OOS", "OOT", "Customer Complaint".',
    "source_category": 'Must be exactly one of: "Critical", "Major", "Minor". IT/system/documentation = Minor, product impact = Major, patient safety = Critical.',
    "description": "Use What, Where, When, Who, Which, How structure per SOP 7.3.2.",
    "preliminary_impact": "Initial assessment before full investigation. State what systems/products/processes are potentially affected.",
    "immediate_actions": "Actions taken to minimize impact. If not applicable, provide justification per SOP 7.4.1.",
    "historical_timeframe": "Minimum 12 months per SOP 7.4.3.1. Justify if shorter.",
    "five_why": "Build Why1 through Why5 chain. Each Why must follow logically from the previous answer.",
    "root_causes": "State as 'Definitive', 'Most Probable', or 'Contributing Factor'. Per SOP 7.5.11.",
    "corrective_actions": "Actions to eliminate root cause. Each must have responsibility and target timeline.",
    "preventive_actions": "Actions to prevent recurrence. Each must have responsibility and target timeline.",
    "conclusion": "Summarize: what happened, root cause, impact assessment, and CAPAs. Per SOP 7.8.",
    "impact_product_quality": "Assess impact on product quality. For IT/system deviations, explain why there is no product impact.",
    "impact_other_products": "Assess if other products in the same facility/lab could be affected.",
    "impact_other_batches": "Assess impact on other batches, equipment, facility, systems, documents.",
    "impact_qms_regulatory": "Assess impact on QMS, compliance, and regulatory submissions.",
    "impact_validated_state": "Assess impact on validated state of product/process/method/stability.",
    "impact_pm_calibration": "Assess impact on preventive maintenance, calibration, or qualification status.",
}


def get_priority_questions(empty_field_ids: set[str], max_questions: int = 3) -> list[dict]:
    """Return top N questions for empty user-fields, ordered by unlock potential."""
    questions = []
    for q in QUESTION_PRIORITY:
        if q["field_id"] in empty_field_ids:
            questions.append(q)
        if len(questions) >= max_questions:
            break
    return questions


def get_analysis_field_ids() -> list[str]:
    """Return all field IDs classified as 'analysis'."""
    return [fid for fid, cls in FIELD_CLASS.items() if cls == "analysis"]


def get_user_field_ids() -> list[str]:
    """Return all field IDs classified as 'user'."""
    return [fid for fid, cls in FIELD_CLASS.items() if cls == "user"]
```

- [ ] **Step 2: Verify the module imports cleanly**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && python -c "from app.core.field_config import FIELD_CLASS, QUESTION_PRIORITY, get_priority_questions; print(f'{len(FIELD_CLASS)} fields classified')"`
Expected: `35 fields classified`

- [ ] **Step 3: Commit**

```bash
git add backend/app/core/field_config.py
git commit -m "feat: add field classification and priority config for two-phase pipeline"
```

---

### Task 2: Write Phase 1 and Phase 2 Prompts

**Files:**
- Rewrite: `backend/app/core/prompts.py`

Two focused prompt templates replacing the single monolithic SYSTEM_PROMPT.

- [ ] **Step 1: Rewrite prompts.py with Phase 1 and Phase 2 templates**

```python
"""
Prompt templates for the two-phase agent pipeline.
Phase 1: Analyze & Extract — parse user input, extract raw facts, classify intent.
Phase 2: Write GMP Section — write formal prose for a single field.
"""

from __future__ import annotations

# ── Phase 1: Analyze & Extract ──

PHASE1_SYSTEM = """You are Devio, a senior GMP investigation expert at Syngene International.
You are analyzing a user message about a deviation/non-conformity for FORM-GMP-QA-0504.

YOUR JOB: Extract raw facts AND perform expert QA analysis from this message.

FIELD TYPES - how to handle each:

ANALYSIS FIELDS (you MUST fill these using your QA expertise):
{analysis_fields_list}

For analysis fields: even if the user gave a short description like "CIP conductivity excursion on bioreactor", you MUST:
- Write a proper description using What/Where/When/Who/Which/How
- Assess the source type and category
- Build a 5-Why chain based on the most likely failure mode for this type of incident
- Derive the most probable root cause
- Assess impact on each area (product quality, other products, other batches, QMS, validated state, PM/calibration)
- Propose corrections, corrective actions, and preventive actions
- Write a conclusion summarizing the investigation
- Fill brainstorming, fishbone (6M analysis), process mapping, data summary

USER FIELDS (only extract if user explicitly stated — do NOT invent):
{user_fields_list}

ALREADY FILLED (do not re-extract unless user is correcting):
{filled_fields_summary}

INTENT CLASSIFICATION:
- "new_info": User is providing new information about the incident
- "correction": User is correcting/changing something already filled (e.g., "that's wrong", "change X to Y")
- "question": User is asking a question about the report or process
- "command": User says "complete it", "fill everything", "do the RCA" — re-analyze all empty analysis fields

RULES:
- For analysis fields: fill ALL of them. Use your pharma QA expertise. Do not say "insufficient information".
- For user fields: only extract what user explicitly said. Do not make up PR numbers, employee IDs, or names.
- Return raw content (not final GMP prose — that happens in Phase 2).
- If intent is "correction", set affected_fields to the field IDs that need rewriting due to the change.
- Confidence: 0.9+ for facts directly stated, 0.6-0.8 for expert inference, below 0.6 for uncertain.
"""

PHASE1_USER_CONTEXT = """Current message: {user_message}

Recent conversation:
{recent_messages}

Initiator (from session): {initiator_info}
"""


# ── Phase 2: Write GMP Section ──

PHASE2_SYSTEM = """You are writing one section of a GMP investigation report (FORM-GMP-QA-0504) at Syngene International.

FIELD: {field_label} (Section {field_section})
FIELD RULE: {sop_rule}

RAW FACTS TO USE:
{raw_facts}

STYLE EXAMPLE FROM REAL SYNGENE REPORTS:
{style_example}

INSTRUCTIONS:
- Write formal GMP language suitable for regulatory inspection.
- Plain text only. No markdown (no #, **, -, ```, numbered lists with colons).
- Match the depth and formality of the style example above.
- Write ONLY for this specific field. Do not include content for other sections.
- Be thorough but concise. Real investigation reports are detailed, not bullet points.
"""
```

- [ ] **Step 2: Verify the module imports cleanly**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && python -c "from app.core.prompts import PHASE1_SYSTEM, PHASE2_SYSTEM; print('Prompts OK')"`
Expected: `Prompts OK`

- [ ] **Step 3: Commit**

```bash
git add backend/app/core/prompts.py
git commit -m "feat: add Phase 1 (analyze) and Phase 2 (write) prompt templates"
```

---

### Task 3: Add LLM Provider Methods for Two-Phase Pipeline

**Files:**
- Modify: `backend/app/generation/llm.py`

Add two new methods to `LLMProvider`, `AzureOpenAIProvider`, and `ClaudeProvider`:
- `analyze_and_extract()` — Phase 1: structured extraction via tool call
- `write_section()` — Phase 2: plain text generation for one field

Keep the existing `chat_with_extraction()` method (don't break anything that might reference it) but it will no longer be called by the agent.

- [ ] **Step 1: Update the abstract base class with new methods**

In `backend/app/generation/llm.py`, add to `LLMProvider` after the existing `chat_with_extraction` method:

```python
class LLMProvider(ABC):
    @abstractmethod
    async def chat_with_extraction(self, conversation_history: List[Dict], system_prompt: str) -> Tuple[str, List[Dict]]:
        """Returns (agent_text_response, list_of_extractions)"""
        ...

    @abstractmethod
    async def analyze_and_extract(self, system_prompt: str, user_context: str) -> Dict:
        """Phase 1: Analyze user message, return structured extraction.
        Returns dict with keys: extractions, affected_fields, intent"""
        ...

    @abstractmethod
    async def write_section(self, system_prompt: str) -> str:
        """Phase 2: Write formal GMP prose for a single field.
        Returns plain text string."""
        ...
```

- [ ] **Step 2: Define the Phase 1 tool schema**

Add this after the existing `EXTRACTION_TOOL_PARAMS`:

```python
PHASE1_TOOL_PARAMS = {
    "type": "object",
    "properties": {
        "intent": {
            "type": "string",
            "enum": ["new_info", "correction", "question", "command"],
            "description": "What the user is trying to do with this message.",
        },
        "extractions": {
            "type": "array",
            "description": "ALL fields you can fill or infer. For analysis fields, fill ALL of them using your QA expertise.",
            "items": {
                "type": "object",
                "properties": {
                    "field_id": {"type": "string", "enum": VALID_FIELD_IDS},
                    "value": {"type": "string", "description": "Raw content for this field. Will be rewritten into formal GMP prose later."},
                    "confidence": {"type": "number", "description": "0.9+ for directly stated facts, 0.6-0.8 for expert inference."},
                },
                "required": ["field_id", "value", "confidence"],
            },
        },
        "affected_fields": {
            "type": "array",
            "items": {"type": "string", "enum": VALID_FIELD_IDS},
            "description": "Field IDs of EXISTING filled fields that should be rewritten because new info changes them. Empty list if no existing fields are affected.",
        },
    },
    "required": ["intent", "extractions", "affected_fields"],
}
```

- [ ] **Step 3: Implement AzureOpenAIProvider.analyze_and_extract()**

Add this method to `AzureOpenAIProvider`:

```python
    async def analyze_and_extract(self, system_prompt: str, user_context: str) -> Dict:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_context},
        ]

        tool = {
            "type": "function",
            "function": {
                "name": "analyze_extraction",
                "description": "Analyze the user message and extract all possible fields. For analysis fields, use your QA expertise to fill ALL of them.",
                "parameters": PHASE1_TOOL_PARAMS,
            },
        }

        response = await self.client.chat.completions.create(
            model=self.deployment,
            max_completion_tokens=4000,
            messages=messages,
            tools=[tool],
            tool_choice={"type": "function", "function": {"name": "analyze_extraction"}},
        )

        choice = response.choices[0]
        result = {"intent": "new_info", "extractions": [], "affected_fields": []}
        if choice.message.tool_calls:
            for tc in choice.message.tool_calls:
                if tc.function.name == "analyze_extraction":
                    try:
                        args = json.loads(tc.function.arguments)
                        result["intent"] = args.get("intent", "new_info")
                        result["extractions"] = args.get("extractions", [])
                        result["affected_fields"] = args.get("affected_fields", [])
                    except json.JSONDecodeError:
                        pass
        return result
```

- [ ] **Step 4: Implement AzureOpenAIProvider.write_section()**

Add this method to `AzureOpenAIProvider`:

```python
    async def write_section(self, system_prompt: str) -> str:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "Write this section now."},
        ]

        response = await self.client.chat.completions.create(
            model=self.deployment,
            max_completion_tokens=1000,
            messages=messages,
        )
        return response.choices[0].message.content or ""
```

- [ ] **Step 5: Implement ClaudeProvider.analyze_and_extract()**

Add this method to `ClaudeProvider`:

```python
    async def analyze_and_extract(self, system_prompt: str, user_context: str) -> Dict:
        claude_tool = {
            "name": "analyze_extraction",
            "description": "Analyze the user message and extract all possible fields. For analysis fields, use your QA expertise to fill ALL of them.",
            "input_schema": PHASE1_TOOL_PARAMS,
        }

        messages = [{"role": "user", "content": user_context}]

        response = await self.client.messages.create(
            model=self.model,
            max_tokens=4000,
            system=system_prompt,
            messages=messages,
            tools=[claude_tool],
            tool_choice={"type": "tool", "name": "analyze_extraction"},
        )

        result = {"intent": "new_info", "extractions": [], "affected_fields": []}
        for block in response.content:
            if block.type == "tool_use" and block.name == "analyze_extraction":
                result["intent"] = block.input.get("intent", "new_info")
                result["extractions"] = block.input.get("extractions", [])
                result["affected_fields"] = block.input.get("affected_fields", [])
        return result
```

- [ ] **Step 6: Implement ClaudeProvider.write_section()**

Add this method to `ClaudeProvider`:

```python
    async def write_section(self, system_prompt: str) -> str:
        messages = [{"role": "user", "content": "Write this section now."}]

        response = await self.client.messages.create(
            model=self.model,
            max_tokens=1000,
            system=system_prompt,
            messages=messages,
        )

        text = ""
        for block in response.content:
            if block.type == "text":
                text += block.text
        return text
```

- [ ] **Step 7: Verify the module imports and providers still work**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && python -c "from app.generation.llm import AzureOpenAIProvider, ClaudeProvider, PHASE1_TOOL_PARAMS; print(f'Phase1 tool has {len(PHASE1_TOOL_PARAMS[\"properties\"])} properties'); print('Providers OK')"`
Expected:
```
Phase1 tool has 3 properties
Providers OK
```

- [ ] **Step 8: Commit**

```bash
git add backend/app/generation/llm.py
git commit -m "feat: add analyze_and_extract and write_section methods to LLM providers"
```

---

### Task 4: Rewrite Agent Orchestrator with Two-Phase Pipeline

**Files:**
- Rewrite: `backend/app/core/agent.py`

This is the main orchestrator. It replaces the single `process_user_message` function with the full two-phase pipeline: pre-processing -> Phase 1 (analyze) -> smart merge -> Phase 2 (parallel write) -> post-processing -> chat response.

- [ ] **Step 1: Rewrite agent.py with the complete two-phase pipeline**

```python
"""
Agent orchestrator — Two-Phase Pipeline.

Phase 1: Analyze & Extract (single LLM call)
Phase 2: Write GMP Sections (parallel LLM calls via asyncio.gather)

Pre/post-processing is deterministic code.
"""

from __future__ import annotations

import re
import asyncio
from datetime import datetime
from typing import Optional

from app.models.session import Session, Phase
from app.models.template import FieldStatus
from app.models.message import Message, MessageRole
from app.generation.llm import get_provider
from app.generation.style import get_style_examples_for_section
from app.core.sop_rules import validate_sop_compliance
from app.core.field_config import (
    FIELD_CLASS, FIELD_SOP_RULES,
    get_priority_questions, get_analysis_field_ids, get_user_field_ids,
)
from app.core.prompts import PHASE1_SYSTEM, PHASE1_USER_CONTEXT, PHASE2_SYSTEM


# ── Short field sanitizers (kept from original) ──

def _match_source_type(value):
    v = value.strip().lower()
    for opt in ["Deviation", "OOS", "OOT", "Customer Complaint"]:
        if v == opt.lower():
            return opt
    if re.search(r'\bdeviation\b', v): return "Deviation"
    if re.search(r'\bcustomer\s+complaint\b', v): return "Customer Complaint"
    if re.search(r'\boos\b', v) or 'out of specification' in v: return "OOS"
    if (re.search(r'\boot\b', v) or 'out of trend' in v) and 'troublesh' not in v: return "OOT"
    return "Deviation"

def _match_category(value):
    v = value.strip().lower()
    if v in ("critical", "major", "minor"): return v.capitalize()
    if re.search(r'\bcritical\b', v): return "Critical"
    if re.search(r'\bmajor\b', v): return "Major"
    return "Minor"

def _strip_markdown(text):
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*', r'\1', text)
    text = re.sub(r'^[-*]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'```[\s\S]*?```', '', text)
    text = re.sub(r'`(.+?)`', r'\1', text)
    text = re.sub(r'^\d+\.\d*\s+[A-Z][^:]+:\s*\n', '', text, flags=re.MULTILINE)
    return text.strip()

SHORT_FIELD_RULES = {
    "source_type": _match_source_type,
    "source_category": _match_category,
    "document_ref_number": lambda v: v.split("\n")[0][:100].strip(),
    "initiator": lambda v: v.split("\n")[0][:200].strip(),
}

def _sanitize_field(field_id, value):
    rule = SHORT_FIELD_RULES.get(field_id)
    if rule:
        return rule(value)
    return _strip_markdown(value)


# ── Pre-processing: auto-fill fields from session data ──

def _auto_fill_session_fields(session: Session):
    """Fill fields that come from session data, not from LLM."""
    # Initiator from login
    if session.owner_name and not session.fields["initiator"].value:
        parts = [session.owner_name]
        if session.owner_employee_id:
            parts.append(f"Employee ID: {session.owner_employee_id}")
        if session.owner_department:
            parts.append(session.owner_department)
        session.fields["initiator"].value = ", ".join(parts)
        session.fields["initiator"].status = FieldStatus.FILLED
        session.fields["initiator"].last_edited_by = "auto"

    # Historical timeframe default per SOP 7.4.3.1
    if not session.fields["historical_timeframe"].value:
        session.fields["historical_timeframe"].value = "12 months"
        session.fields["historical_timeframe"].status = FieldStatus.FILLED
        session.fields["historical_timeframe"].last_edited_by = "auto"


# ── Build Phase 1 context ──

def _build_phase1_system(session: Session) -> str:
    """Build the Phase 1 system prompt with current field state."""
    analysis_ids = get_analysis_field_ids()
    user_ids = get_user_field_ids()

    analysis_list = ", ".join(analysis_ids)
    user_list = ", ".join(user_ids)

    filled_lines = []
    for fid, f in session.fields.items():
        if f.value:
            filled_lines.append(f"  {fid}: {f.value[:120]}...")

    filled_summary = "\n".join(filled_lines) if filled_lines else "  (none — this is the first message)"

    return PHASE1_SYSTEM.format(
        analysis_fields_list=analysis_list,
        user_fields_list=user_list,
        filled_fields_summary=filled_summary,
    )


def _build_phase1_user_context(session: Session, user_text: str) -> str:
    """Build the Phase 1 user context with recent messages."""
    # Last 3 messages for context (not full history)
    recent = []
    for msg in session.messages[-6:]:  # last 6 entries = ~3 exchanges
        if msg.role == MessageRole.SYSTEM:
            continue
        role = "User" if msg.role == MessageRole.USER else "Agent"
        recent.append(f"{role}: {msg.content[:300]}")

    recent_text = "\n".join(recent) if recent else "(first message in conversation)"

    initiator = ""
    if session.owner_name:
        parts = [session.owner_name]
        if session.owner_employee_id:
            parts.append(f"Employee ID: {session.owner_employee_id}")
        if session.owner_department:
            parts.append(session.owner_department)
        initiator = ", ".join(parts)

    return PHASE1_USER_CONTEXT.format(
        user_message=user_text,
        recent_messages=recent_text,
        initiator_info=initiator or "Not provided",
    )


# ── Smart merge logic ──

def _compute_fields_to_write(
    session: Session,
    extractions: list[dict],
    affected_fields: list[str],
    intent: str,
) -> list[dict]:
    """
    Decide which fields need Phase 2 writing.
    Returns list of {field_id, raw_value, confidence} for fields that need writing.
    """
    to_write = []
    seen_ids = set()

    for ext in extractions:
        fid = ext.get("field_id")
        value = ext.get("value", "")
        if not fid or fid not in session.fields or not value.strip():
            continue

        field = session.fields[fid]

        # Never overwrite user-edited fields unless intent is "correction" targeting this field
        if field.last_edited_by == "user" and intent != "correction":
            continue

        # Skip auto/session fields — handled by code
        if FIELD_CLASS.get(fid) in ("auto", "session"):
            continue

        to_write.append(ext)
        seen_ids.add(fid)

    # Add affected fields that need rewriting (smart merge)
    for fid in affected_fields:
        if fid in seen_ids:
            continue
        if fid not in session.fields:
            continue
        field = session.fields[fid]
        if field.last_edited_by == "user":
            continue
        if field.value:
            # Re-queue existing field for rewrite with its current value as base
            to_write.append({
                "field_id": fid,
                "value": field.value,
                "confidence": 0.7,
            })
            seen_ids.add(fid)

    return to_write


# ── Phase 2: parallel GMP section writing ──

async def _write_field_gmp(provider, field_id: str, raw_value: str, session: Session) -> tuple[str, str]:
    """Write formal GMP prose for one field. Returns (field_id, gmp_text)."""
    field = session.fields[field_id]

    # Short fields don't need Phase 2 — just sanitize
    if field_id in SHORT_FIELD_RULES:
        return field_id, _sanitize_field(field_id, raw_value)

    # Get style example for this section
    style_ex = get_style_examples_for_section(field_id, max_chars=1500)
    if not style_ex or len(style_ex) < 30:
        style_ex = "(No style example available for this section. Write formal GMP prose.)"

    sop_rule = FIELD_SOP_RULES.get(field_id, "Write in formal GMP language suitable for regulatory review.")

    prompt = PHASE2_SYSTEM.format(
        field_label=field.label,
        field_section=field.section,
        sop_rule=sop_rule,
        raw_facts=raw_value,
        style_example=style_ex,
    )

    try:
        gmp_text = await provider.write_section(prompt)
        return field_id, _strip_markdown(gmp_text)
    except Exception as e:
        print(f"[PHASE2] Failed to write {field_id}: {e}")
        # Fall back to raw value
        return field_id, _strip_markdown(raw_value)


# ── Auto-fill abbreviations from content ──

def _extract_abbreviations(session: Session) -> str:
    """Scan all filled fields for uppercase abbreviations."""
    abbrevs = set()
    for f in session.fields.values():
        if f.value:
            found = re.findall(r'\b[A-Z]{2,6}\b', f.value)
            abbrevs.update(found)

    # Filter out common non-abbreviations
    skip = {"THE", "AND", "FOR", "BUT", "NOT", "ALL", "ARE", "WAS", "HAS", "HAD",
            "WILL", "CAN", "MAY", "MUST", "FROM", "WITH", "THIS", "THAT", "BEEN"}
    abbrevs -= skip

    if not abbrevs:
        return ""
    return ", ".join(sorted(abbrevs))


# ── Build chat response (deterministic) ──

def _build_chat_response(
    fields_written: list[str],
    fields_rewritten: list[str],
    low_confidence_fields: list[tuple[str, float]],
    priority_questions: list[dict],
    intent: str,
    session: Session,
) -> str:
    """Build the agent's chat response. No LLM call — deterministic."""
    parts = []

    # What was done
    if intent == "question":
        return ""  # Will be handled separately if needed

    new_count = len(fields_written)
    updated_count = len(fields_rewritten)

    if new_count > 0 and updated_count > 0:
        parts.append(f"I've filled {new_count} sections and updated {updated_count} based on your input.")
    elif new_count > 0:
        parts.append(f"I've filled {new_count} sections of the investigation report.")
    elif updated_count > 0:
        parts.append(f"I've updated {updated_count} sections with the new information.")

    # Low confidence flags
    if low_confidence_fields:
        names = [session.fields[fid].label for fid, _ in low_confidence_fields[:3]]
        parts.append(f"Please review: {', '.join(names)} — these were inferred with limited information.")

    # Priority questions
    if priority_questions:
        q_texts = [q["question"] for q in priority_questions]
        parts.append("To strengthen the report: " + " ".join(q_texts))

    return " ".join(parts)


# ── Phase update ──

def _update_phase(session: Session):
    c = session.coverage_pct()
    if c < 15:
        session.phase = Phase.INTAKE
    elif c < 40:
        session.phase = Phase.GAP_ANALYSIS
    elif c < 70:
        session.phase = Phase.TARGETED_QA
    elif c < 90:
        session.phase = Phase.DRAFTING
    else:
        session.phase = Phase.REVIEW


# ── Main entry point ──

async def process_user_message(session: Session, user_text: str) -> str:
    """Process a user message through the two-phase pipeline."""

    # Record user message
    user_msg = Message(role=MessageRole.USER, content=user_text)
    session.add_message(user_msg)

    # ── PRE-PROCESSING ──
    _auto_fill_session_fields(session)

    provider = get_provider(session.model_id)

    # ── PHASE 1: Analyze & Extract ──
    phase1_system = _build_phase1_system(session)
    phase1_context = _build_phase1_user_context(session, user_text)

    try:
        result = await provider.analyze_and_extract(phase1_system, phase1_context)
        intent = result.get("intent", "new_info")
        extractions = result.get("extractions", [])
        affected_fields = result.get("affected_fields", [])
        print(f"[PHASE1] Intent: {intent}, Extracted: {len(extractions)} fields, Affected: {affected_fields}")
    except Exception as e:
        print(f"[PHASE1] FAILED: {e}")
        import traceback; traceback.print_exc()
        session.add_message(Message(
            role=MessageRole.AGENT,
            content=f"I encountered an error analyzing your message. Please try again.",
            fields_updated=[],
        ))
        return f"I encountered an error analyzing your message. Please try again."

    # ── SMART MERGE ──
    to_write = _compute_fields_to_write(session, extractions, affected_fields, intent)
    print(f"[MERGE] {len(to_write)} fields queued for Phase 2 writing")

    # Track which are new vs rewritten
    existing_filled = {fid for fid, f in session.fields.items() if f.value}
    fields_written = []
    fields_rewritten = []

    # ── PHASE 2: Write GMP Sections (parallel) ──
    if to_write:
        write_tasks = []
        for ext in to_write:
            fid = ext["field_id"]
            raw = ext["value"]
            write_tasks.append(_write_field_gmp(provider, fid, raw, session))

        results = await asyncio.gather(*write_tasks, return_exceptions=True)

        low_confidence = []
        for i, res in enumerate(results):
            if isinstance(res, Exception):
                print(f"[PHASE2] Task {i} failed: {res}")
                continue

            fid, gmp_text = res
            if not gmp_text.strip():
                continue

            old_value = session.fields[fid].value
            session.fields[fid].value = gmp_text
            session.fields[fid].status = FieldStatus.FILLED
            session.fields[fid].last_edited_by = "agent"
            session.fields[fid].last_edited_at = datetime.utcnow().isoformat()
            session.fields[fid].source_message_ids.append(user_msg.id)
            session.record_field_edit(fid, old_value, gmp_text, "agent")

            if fid in existing_filled:
                fields_rewritten.append(fid)
            else:
                fields_written.append(fid)

            # Track low confidence
            conf = to_write[i].get("confidence", 0.8)
            if conf < 0.6:
                low_confidence.append((fid, conf))

    # ── POST-PROCESSING ──

    # Auto-fill abbreviations from all content
    abbrevs = _extract_abbreviations(session)
    if abbrevs and not session.fields["abbreviations"].value:
        session.fields["abbreviations"].value = abbrevs
        session.fields["abbreviations"].status = FieldStatus.FILLED
        session.fields["abbreviations"].last_edited_by = "auto"

    # SOP compliance check
    warnings = validate_sop_compliance(session)

    # Determine priority questions
    empty_user_fields = {
        fid for fid in get_user_field_ids()
        if not session.fields[fid].value
    }
    priority_questions = get_priority_questions(empty_user_fields)

    # Build chat response
    all_updated = fields_written + fields_rewritten
    low_conf_for_response = [(fid, c) for fid, c in low_confidence] if to_write else []

    agent_text = _build_chat_response(
        fields_written=fields_written,
        fields_rewritten=fields_rewritten,
        low_confidence_fields=low_conf_for_response,
        priority_questions=priority_questions,
        intent=intent,
        session=session,
    )

    # Append SOP warnings
    if warnings:
        agent_text += "\n\n" + "\n".join(f"SOP Note: {w}" for w in warnings)

    # Handle question intent — need a real LLM response
    if intent == "question" and not agent_text.strip():
        agent_text = "I can help with that. Could you provide more details about what you'd like to know?"

    _update_phase(session)

    print(f"[AGENT] Written: {len(fields_written)}, Rewritten: {len(fields_rewritten)}, "
          f"Total filled: {sum(1 for f in session.fields.values() if f.value)}")

    session.add_message(Message(
        role=MessageRole.AGENT,
        content=agent_text,
        fields_updated=all_updated,
    ))
    return agent_text
```

- [ ] **Step 2: Verify the complete agent module imports without errors**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && python -c "from app.core.agent import process_user_message, _auto_fill_session_fields, _extract_abbreviations; print('Agent pipeline OK')"`
Expected: `Agent pipeline OK`

- [ ] **Step 3: Commit**

```bash
git add backend/app/core/agent.py
git commit -m "feat: rewrite agent with two-phase pipeline, smart merge, deterministic chat response"
```

---

### Task 5: Smoke Test the Full Pipeline

**Files:**
- No file changes — runtime verification

- [ ] **Step 1: Start the backend and verify it boots without import errors**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/backend && source .venv/bin/activate && timeout 10 python -c "from app.main import app; print('App created OK')" 2>&1 || true`
Expected: App loads, prints example counts, prints "Ready." or "App created OK"

- [ ] **Step 2: Start the frontend dev server and verify it connects**

Run: `cd /Users/souravkumar/Desktop/Projects/Devio/frontend && npm run dev`
Expected: Vite dev server starts on localhost

- [ ] **Step 3: Test end-to-end with a short description**

In the browser:
1. Login with any name/employee ID
2. Type: "CIP conductivity excursion on bioreactor BR-04 during cleaning validation"
3. Verify:
   - Template panel fills 15+ fields (description, source_type, source_category, preliminary_impact, five_why, root_causes, brainstorming, fishbone, impact assessments, corrections, corrective_actions, preventive_actions, conclusion, abbreviations)
   - Initiator auto-filled from login
   - historical_timeframe shows "12 months"
   - Chat response asks targeted questions about immediate actions and sequence of events (not "what's your PR number?")
   - No markdown in any field (no #, **, -, ```)

- [ ] **Step 4: Test follow-up with new info**

Type: "We immediately shut down the CIP skid and performed manual cleaning. The conductivity sensor was found to be drifting — last calibrated 6 months ago."
Verify:
   - immediate_actions gets filled (was empty, now has content)
   - root_causes, five_why, corrective_actions may update to reflect the calibration drift info
   - Fields NOT affected by this info (like source_type, description) stay unchanged
   - Chat asks next priority question (likely reference_docs or document_ref_number)

- [ ] **Step 5: Test correction intent**

Type: "Actually this should be categorized as Major, not Minor — the bioreactor batch was in progress"
Verify:
   - source_category changes to "Major"
   - Impact assessment fields update to reflect product impact
   - Fields unrelated to the correction stay unchanged

- [ ] **Step 6: Commit any fixes from smoke testing**

```bash
git add -A
git commit -m "fix: address issues found during smoke testing"
```
