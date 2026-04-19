"""
Style matching - extract CLEAN section content from existing deviation reports.
No TOC junk, no HYPERLINK artifacts. Real section text only.
"""

from __future__ import annotations

import re
from app.knowledge.loader import get_examples

# Section heading patterns that mark boundaries in the example reports
SECTION_HEADERS = [
    "SOURCE OF NON-CONFORMITY",
    "DESCRIPTION OF THE NON-CONFORMITY",
    "Description:",
    "Reference Documents/Instruments/Equipment/Products",
    "Initiator Name and Department",
    "INVESTIGATION TEAM",
    "PRE-EVALUATION",
    "Initial/Preliminary Impact",
    "Immediate Actions or Correction",
    "Historical Check",
    "INVESTIGATION:",
    "Root Cause Analysis",
    "Why?",
    "Brainstorming",
    "Procedural Evaluation",
    "Personnel Evaluation",
    "Summary of data and documents",
    "LIST OF ROOT CAUSES",
    "Evaluation of root cause with historical",
    "IMPACT ASSESSMENT",
    "Impact on the quality",
    "Impact on other products",
    "Impact on other batches",
    "Impact on quality management",
    "Impact on Validated state",
    "Impact on preventive maintenance",
    "CORRECTIVE AND PREVENTIVE",
    "CONCLUSION",
    "ATTACHMENTS",
    "ABBREVIATIONS",
    "INVESTIGATION TEAM SIGNATURES",
    "Sequence of events",
    "Sequence of Events",
    "REVISION HISTORY",
]


def _extract_section(full_text: str, section_start_keywords: list, max_chars: int = 3000) -> str:
    """
    Extract text between a section header and the next section header.
    Returns clean content without TOC/HYPERLINK junk.
    """
    lines = full_text.split('\n')

    # Skip lines that are TOC/HYPERLINK artifacts
    def is_clean(line):
        return 'HYPERLINK' not in line and 'PAGEREF' not in line and 'TOC \\' not in line

    # Find section start
    start_idx = None
    for i, line in enumerate(lines):
        if not is_clean(line):
            continue
        for kw in section_start_keywords:
            if kw.lower() in line.lower():
                start_idx = i + 1  # Start from line after the header
                break
        if start_idx is not None:
            break

    if start_idx is None:
        return ""

    # Find section end (next major section header)
    end_idx = len(lines)
    for i in range(start_idx + 1, len(lines)):
        if not is_clean(lines[i]):
            continue
        line_stripped = lines[i].strip()
        if not line_stripped:
            continue
        # Check if this line is a section header
        for header in SECTION_HEADERS:
            if header.lower() in line_stripped.lower() and header.lower() not in [kw.lower() for kw in section_start_keywords]:
                end_idx = i
                break
        if end_idx != len(lines):
            break

    # Extract and clean
    section_lines = []
    for line in lines[start_idx:end_idx]:
        if is_clean(line):
            section_lines.append(line)

    text = '\n'.join(section_lines).strip()
    return text[:max_chars]


# Map field_id to the keywords that find that section in example reports
FIELD_TO_SECTION_KEYWORDS = {
    "description": ["Description:"],
    "reference_docs": ["Reference Documents/Instruments/Equipment"],
    "initiator": ["Initiator Name and Department"],
    "preliminary_impact": ["Initial/Preliminary Impact", "Preliminary Impact assessment"],
    "immediate_actions": ["Immediate Actions or Correction"],
    "historical_data_source": ["Historical Check"],
    "historical_timeframe": ["Historical Check"],
    "historical_similar_events": ["Historical Check"],
    "investigation_team": ["INVESTIGATION TEAM"],
    "sequence_of_events": ["Sequence of events", "Sequence of Events"],
    "five_why": ["Why?", "Why-Why analysis", "5-WHY"],
    "brainstorming": ["Brainstorming"],
    "fishbone": ["Fish bone", "Fishbone", "Cause and Effect"],
    "process_mapping": ["Process Mapping", "Gap Analysis", "Procedural Evaluation"],
    "root_causes": ["LIST OF ROOT CAUSES", "Root causes and contributing"],
    "data_summary": ["Summary of data and documents"],
    "historical_root_cause_eval": ["Evaluation of root cause with historical"],
    "impact_product_quality": ["Impact on the quality of the product"],
    "impact_other_products": ["Impact on other products"],
    "impact_other_batches": ["Impact on other batches"],
    "impact_qms_regulatory": ["Impact on quality management", "Impact on QMS"],
    "impact_validated_state": ["Impact on Validated state"],
    "impact_pm_calibration": ["Impact on preventive maintenance"],
    "corrections": ["CORRECTIVE AND PREVENTIVE"],
    "corrective_actions": ["CORRECTIVE AND PREVENTIVE"],
    "preventive_actions": ["CORRECTIVE AND PREVENTIVE"],
    "conclusion": ["CONCLUSION"],
}


def get_style_examples_for_section(field_id: str, max_chars: int = 3000) -> str:
    """
    Get CLEAN section content from existing deviation reports
    that matches the field being written.
    """
    examples = get_examples()
    if not examples:
        return ""

    keywords = FIELD_TO_SECTION_KEYWORDS.get(field_id, [])
    if not keywords:
        return ""

    chunks = []
    per_example = max_chars // max(len(examples), 1)

    for ex in examples:
        section_text = _extract_section(ex.full_text, keywords, per_example)
        if section_text and len(section_text) > 30:  # skip if too short
            chunks.append(f"[{ex.filename}]:\n{section_text}")

    if not chunks:
        return ""

    return "\n\n---\n\n".join(chunks)[:max_chars]
