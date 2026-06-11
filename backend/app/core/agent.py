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
from app.core.rubric_config import adjust_priority_questions, get_scorecard_block
from app.core.rubric_rules import validate_rubric_compliance
from app.core.field_config import (
    FIELD_CLASS, FIELD_SOP_RULES,
    get_priority_questions, get_analysis_field_ids, get_user_field_ids,
    get_askable_field_ids,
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
    scorecard_block = get_scorecard_block(field_id, session)
    if scorecard_block:
        prompt += "\n" + scorecard_block

    try:
        gmp_text = await provider.write_section(prompt)
        return field_id, _strip_markdown(gmp_text)
    except Exception as e:
        print(f"[PHASE2] Failed to write {field_id}: {e}")
        # Fall back to raw value
        return field_id, _strip_markdown(raw_value)


# ── Auto-fill abbreviations from content ──

KNOWN_ABBREVIATIONS: dict[str, str] = {
    "GMP": "Good Manufacturing Practice",
    "SOP": "Standard Operating Procedure",
    "QA": "Quality Assurance",
    "QC": "Quality Control",
    "QMS": "Quality Management System",
    "CAPA": "Corrective and Preventive Action",
    "OOS": "Out of Specification",
    "OOT": "Out of Trend",
    "PR": "Problem Report",
    "LMS": "Learning Management System",
    "CIP": "Clean in Place",
    "SIP": "Sterilize in Place",
    "WFI": "Water for Injection",
    "PW": "Purified Water",
    "API": "Active Pharmaceutical Ingredient",
    "FP": "Finished Product",
    "RM": "Raw Material",
    "PM": "Preventive Maintenance",
    "IQ": "Installation Qualification",
    "OQ": "Operational Qualification",
    "PQ": "Performance Qualification",
    "DQ": "Design Qualification",
    "FAT": "Factory Acceptance Test",
    "SAT": "Site Acceptance Test",
    "URS": "User Requirement Specification",
    "FRS": "Functional Requirement Specification",
    "CSV": "Computer System Validation",
    "SAP": "Systems, Applications and Products",
    "HR": "Human Resources",
    "IT": "Information Technology",
    "SSO": "Single Sign-On",
    "RCA": "Root Cause Analysis",
    "EHS": "Environment, Health and Safety",
    "BMR": "Batch Manufacturing Record",
    "BPR": "Batch Packaging Record",
    "SDS": "Safety Data Sheet",
    "MSDS": "Material Safety Data Sheet",
    "PPE": "Personal Protective Equipment",
    "GDP": "Good Documentation Practice",
    "GLP": "Good Laboratory Practice",
    "ICH": "International Council for Harmonisation",
    "FDA": "Food and Drug Administration",
    "WHO": "World Health Organization",
    "HVAC": "Heating, Ventilation and Air Conditioning",
    "AHU": "Air Handling Unit",
    "LAF": "Laminar Air Flow",
    "HEPA": "High Efficiency Particulate Air",
    "EDMS": "Electronic Document Management System",
    "ERP": "Enterprise Resource Planning",
    "LIMS": "Laboratory Information Management System",
    "MFR": "Master Formula Record",
    "BOM": "Bill of Materials",
    "COA": "Certificate of Analysis",
    "MOC": "Management of Change",
    "FMEA": "Failure Mode and Effects Analysis",
    "FTA": "Fault Tree Analysis",
    "NA": "Not Applicable",
    "ID": "Identification",
    "Emp": "Employee",
    "HOD": "Head of Department",
}


def _extract_abbreviations(session: Session) -> str:
    """Scan all filled fields for uppercase abbreviations and return with full forms."""
    abbrevs = set()
    for f in session.fields.values():
        if f.value:
            found = re.findall(r'\b[A-Z]{2,6}\b', f.value)
            abbrevs.update(found)

    # Filter out common non-abbreviations and Roman numerals
    skip = {"THE", "AND", "FOR", "BUT", "NOT", "ALL", "ARE", "WAS", "HAS", "HAD",
            "WILL", "CAN", "MAY", "MUST", "FROM", "WITH", "THIS", "THAT", "BEEN",
            "NO", "OR", "IF", "SO", "AS", "BY", "TO", "IN", "ON", "AT", "OF",
            "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII",
            "AN", "IS", "DO", "UP", "HE", "WE", "AM", "BE", "GO"}
    abbrevs -= skip

    if not abbrevs:
        return ""

    lines = []
    unknown = []
    for abbr in sorted(abbrevs):
        full_form = KNOWN_ABBREVIATIONS.get(abbr, "")
        if full_form:
            lines.append(f"{abbr} - {full_form}")
        else:
            unknown.append(abbr)
    return lines, unknown


async def _fill_abbreviations(session: Session, provider):
    """Extract abbreviations from content. Use hardcoded dict + LLM for unknowns."""
    known_lines, unknown = _extract_abbreviations(session)

    if unknown:
        # Ask LLM to expand unknown abbreviations
        try:
            abbr_list = ", ".join(unknown)
            prompt = (
                f"Expand these abbreviations used in a GMP pharmaceutical investigation report. "
                f"Return ONLY the expansions in the format 'ABBR - Full Form', one per line. "
                f"If you cannot determine the expansion, skip it.\n\n{abbr_list}"
            )
            result = await provider.write_section(prompt)
            for line in result.strip().split("\n"):
                line = line.strip()
                if " - " in line and line.split(" - ")[0].strip().isupper():
                    known_lines.append(line)
        except Exception as e:
            print(f"[ABBREV] LLM expansion failed: {e}")
            # Fall back to just the abbreviation without full form
            for abbr in unknown:
                known_lines.append(abbr)

    if not known_lines:
        return

    known_lines.sort()
    session.fields["abbreviations"].value = "\n".join(known_lines)
    session.fields["abbreviations"].status = FieldStatus.FILLED
    session.fields["abbreviations"].last_edited_by = "auto"


# ── Build chat response (deterministic) ──

def _build_chat_response(
    fields_written: list[str],
    fields_rewritten: list[str],
    low_confidence_fields: list[tuple[str, float]],
    priority_questions: list[dict],
    intent: str,
    session: Session,
    fields_cleared: list[str] = None,
) -> str:
    """Build the agent's chat response. No LLM call — deterministic."""
    parts = []

    # What was done
    if intent == "question":
        return ""  # Will be handled separately if needed

    new_count = len(fields_written)
    updated_count = len(fields_rewritten)
    cleared_count = len(fields_cleared or [])

    action_parts = []
    if new_count > 0:
        action_parts.append(f"filled {new_count} sections")
    if updated_count > 0:
        action_parts.append(f"updated {updated_count} sections")
    if cleared_count > 0:
        cleared_names = [session.fields[fid].label for fid in (fields_cleared or []) if fid in session.fields]
        action_parts.append(f"cleared {', '.join(cleared_names)}")

    if action_parts:
        parts.append("I've " + " and ".join(action_parts) + ".")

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

async def process_user_message(session: Session, user_text: str, attachments: list = None) -> str:
    """Process a user message through the two-phase pipeline."""

    # Record user message
    user_msg = Message(role=MessageRole.USER, content=user_text, attachments=attachments or [])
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
        clear_fields = result.get("clear_fields", [])
        print(f"[PHASE1] Intent: {intent}, Extracted: {len(extractions)} fields, Affected: {affected_fields}, Clear: {clear_fields}")
    except Exception as e:
        print(f"[PHASE1] FAILED: {e}")
        import traceback; traceback.print_exc()
        session.add_message(Message(
            role=MessageRole.AGENT,
            content=f"I encountered an error analyzing your message. Please try again.",
            fields_updated=[],
        ))
        return f"I encountered an error analyzing your message. Please try again."

    # ── QUESTION INTENT: answer only, do NOT touch fields ──
    if intent == "question":
        # Build context from filled fields so the LLM can answer accurately
        field_summary = []
        for fid, f in session.fields.items():
            if f.value:
                field_summary.append(f"{f.label}: {f.value[:200]}")
        context = "\n".join(field_summary[:20])

        try:
            q_prompt = (
                f"You are Devio, a GMP investigation assistant at Syngene. "
                f"The user asked: '{user_text}'\n\n"
                f"Answer based on the current investigation report:\n{context}\n\n"
                f"Answer concisely in 2-3 sentences using specific details from the report. "
                f"Do NOT make up information not in the report."
            )
            agent_text = await provider.write_section(q_prompt)
            agent_text = _strip_markdown(agent_text)
        except Exception:
            agent_text = "I can help with that. Could you clarify what you'd like me to do?"

        session.add_message(Message(
            role=MessageRole.AGENT,
            content=agent_text,
            fields_updated=[],
        ))
        return agent_text

    # ── CLEAR FIELDS (user said "remove X") ──
    fields_cleared = []
    for fid in clear_fields:
        if fid in session.fields and session.fields[fid].value:
            old = session.fields[fid].value
            session.fields[fid].value = ""
            session.fields[fid].status = FieldStatus.EMPTY
            session.fields[fid].last_edited_by = "agent"
            session.record_field_edit(fid, old, "", "agent")
            fields_cleared.append(fid)
            print(f"[CLEAR] Cleared {fid}")

    # ── SMART MERGE ──
    to_write = _compute_fields_to_write(session, extractions, affected_fields, intent)
    print(f"[MERGE] {len(to_write)} fields queued for Phase 2 writing")

    # Track which are new vs rewritten
    existing_filled = {fid for fid, f in session.fields.items() if f.value}
    fields_written = []
    fields_rewritten = []

    # Commit deterministic short fields (source_type, source_category, ...) before
    # the parallel Phase 2 writes so this turn's scorecard selection sees them.
    # Original values are kept so the audit trail records the true old value.
    pre_commit_old: dict[str, str] = {}
    for ext in to_write:
        if ext["field_id"] in SHORT_FIELD_RULES:
            sanitized = _sanitize_field(ext["field_id"], ext["value"])
            if sanitized:
                pre_commit_old[ext["field_id"]] = session.fields[ext["field_id"]].value
                session.fields[ext["field_id"]].value = sanitized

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

            old_value = pre_commit_old.get(fid, session.fields[fid].value)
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

    # Auto-fill abbreviations (hardcoded dict + LLM for unknowns)
    await _fill_abbreviations(session, provider)

    # SOP compliance check
    warnings = validate_sop_compliance(session)

    # Scorecard compliance check (Annexure-02/03)
    rubric_warnings = validate_rubric_compliance(session)

    # Determine priority questions — ask about user + hybrid fields still empty after extraction
    empty_user_fields = {
        fid for fid in get_askable_field_ids()
        if not session.fields[fid].value
    }
    priority_questions = get_priority_questions(empty_user_fields)
    priority_questions = adjust_priority_questions(priority_questions, session)

    # Build chat response
    all_updated = fields_written + fields_rewritten + fields_cleared
    low_conf_for_response = [(fid, c) for fid, c in low_confidence] if to_write else []

    agent_text = _build_chat_response(
        fields_written=fields_written,
        fields_rewritten=fields_rewritten,
        low_confidence_fields=low_conf_for_response,
        priority_questions=priority_questions,
        intent=intent,
        session=session,
        fields_cleared=fields_cleared,
    )

    # Append SOP warnings
    if warnings:
        agent_text += "\n\n" + "\n".join(f"SOP Note: {w}" for w in warnings)

    # Append scorecard warnings
    if rubric_warnings:
        agent_text += "\n\n" + "\n".join(f"Scorecard Note: {w}" for w in rubric_warnings)

    _update_phase(session)

    print(f"[AGENT] Written: {len(fields_written)}, Rewritten: {len(fields_rewritten)}, "
          f"Total filled: {sum(1 for f in session.fields.values() if f.value)}")

    session.add_message(Message(
        role=MessageRole.AGENT,
        content=agent_text,
        fields_updated=all_updated,
    ))
    return agent_text
