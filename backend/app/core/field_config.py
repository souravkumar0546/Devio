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
