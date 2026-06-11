"""Phase 2 prompt assembly: scorecard block present iff a rubric is selected."""

import asyncio

import pytest

from app.config import settings

pytestmark = pytest.mark.skipif(
    not (settings.rubrics_dir.exists() and any(settings.rubrics_dir.glob("*.xlsx"))),
    reason="scorecard xlsx files not present (backend/data/ is gitignored)",
)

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


def test_same_turn_category_extraction_applies_scorecard(monkeypatch):
    """Saying 'investigate as Major' must put the scorecard block into THAT turn's writes."""
    from app.core import agent as agent_mod

    class PipelineStub:
        def __init__(self):
            self.prompts = []

        async def analyze_and_extract(self, system, context):
            return {
                "intent": "new_info",
                "extractions": [
                    {"field_id": "source_category", "value": "Major", "confidence": 0.95},
                    {"field_id": "root_causes", "value": "Server misconfiguration", "confidence": 0.9},
                ],
                "affected_fields": [],
                "clear_fields": [],
            }

        async def write_section(self, prompt: str) -> str:
            self.prompts.append(prompt)
            return "Formal GMP text."

    stub = PipelineStub()
    monkeypatch.setattr(agent_mod, "get_provider", lambda model_id: stub)
    session = Session()
    asyncio.run(agent_mod.process_user_message(
        session, "Investigate this as a Major deviation. Root cause was a server misconfiguration."
    ))
    assert any("SCORECARD REQUIREMENTS" in p for p in stub.prompts), \
        "same-turn category extraction did not reach Phase 2 prompts"
