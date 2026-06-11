"""
LLM provider layer.
Single-call extraction: one LLM call extracts all fields + generates response.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Tuple, List, Dict

from app.config import settings

# ── Valid field IDs ──

VALID_FIELD_IDS = [
    "source_type", "source_category", "document_ref_number",
    "description", "reference_docs", "initiator",
    "preliminary_impact", "immediate_actions",
    "historical_data_source", "historical_timeframe", "historical_justification", "historical_similar_events",
    "investigation_team", "sequence_of_events",
    "gemba_walk", "process_mapping", "brainstorming", "fishbone", "fault_tree", "pareto", "five_why",
    "data_summary", "historical_root_cause_eval", "root_causes",
    "impact_product_quality", "impact_other_products", "impact_other_batches",
    "impact_qms_regulatory", "impact_validated_state", "impact_pm_calibration",
    "corrections", "corrective_actions", "preventive_actions",
    "conclusion", "abbreviations",
]

# ── Extraction tool schema ──

EXTRACTION_TOOL_PARAMS = {
    "type": "object",
    "properties": {
        "extractions": {
            "type": "array",
            "description": "ALL fields extracted. Aim for 15+ fields from a detailed message.",
            "items": {
                "type": "object",
                "properties": {
                    "field_id": {"type": "string", "enum": VALID_FIELD_IDS},
                    "value": {"type": "string", "description": "Field content in formal GMP language. Multi-paragraph for content fields."},
                    "confidence": {"type": "number"},
                },
                "required": ["field_id", "value", "confidence"],
            },
        },
    },
    "required": ["extractions"],
}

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
        "clear_fields": {
            "type": "array",
            "items": {"type": "string", "enum": VALID_FIELD_IDS},
            "description": "Field IDs to CLEAR/REMOVE. Use when user says 'remove X', 'delete X', 'clear X'. The field value will be set to empty.",
        },
    },
    "required": ["intent", "extractions", "affected_fields"],
}


# ── Abstract provider ──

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



# ── Azure OpenAI Provider ──

class AzureOpenAIProvider(LLMProvider):
    def __init__(self, deployment: str = ""):
        from openai import AsyncAzureOpenAI
        self.client = AsyncAzureOpenAI(
            api_key=settings.azure_openai_api_key,
            api_version=settings.azure_openai_api_version,
            azure_endpoint=settings.azure_openai_endpoint,
        )
        self.deployment = deployment or settings.azure_openai_deployment

    async def chat_with_extraction(self, conversation_history, system_prompt):
        messages = [{"role": "system", "content": system_prompt}]
        for m in conversation_history:
            messages.append({"role": m["role"], "content": m["content"]})

        tool = {
            "type": "function",
            "function": {
                "name": "extract_fields",
                "description": "Extract ALL investigation template fields from the conversation. Fill as many as possible.",
                "parameters": EXTRACTION_TOOL_PARAMS,
            },
        }

        # Call 1: Force extraction
        response = await self.client.chat.completions.create(
            model=self.deployment,
            max_completion_tokens=8000,
            messages=messages,
            tools=[tool],
            tool_choice={"type": "function", "function": {"name": "extract_fields"}},
        )

        choice = response.choices[0]
        extractions = []
        if choice.message.tool_calls:
            for tc in choice.message.tool_calls:
                if tc.function.name == "extract_fields":
                    try:
                        args = json.loads(tc.function.arguments)
                        extractions = args.get("extractions", [])
                    except json.JSONDecodeError:
                        pass

        # Call 2: Get text response
        messages.append(choice.message.model_dump())
        for tc in (choice.message.tool_calls or []):
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps({"status": "ok", "fields_extracted": len(extractions)}),
            })

        followup = await self.client.chat.completions.create(
            model=self.deployment,
            max_completion_tokens=300,
            messages=messages,
        )
        agent_text = followup.choices[0].message.content or ""

        return agent_text, extractions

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
        result = {"intent": "new_info", "extractions": [], "affected_fields": [], "clear_fields": []}
        if choice.message.tool_calls:
            for tc in choice.message.tool_calls:
                if tc.function.name == "analyze_extraction":
                    try:
                        args = json.loads(tc.function.arguments)
                        result["intent"] = args.get("intent", "new_info")
                        result["extractions"] = args.get("extractions", [])
                        result["affected_fields"] = args.get("affected_fields", [])
                        result["clear_fields"] = args.get("clear_fields", [])
                    except json.JSONDecodeError:
                        pass
        return result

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



# ── Claude Provider ──

class ClaudeProvider(LLMProvider):
    def __init__(self, model: str = ""):
        from anthropic import AsyncAnthropic
        self.client = AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.model = model or settings.claude_chat_model

    async def chat_with_extraction(self, conversation_history, system_prompt):
        claude_tool = {
            "name": "extract_fields",
            "description": "Extract ALL investigation template fields. Fill as many as possible.",
            "input_schema": EXTRACTION_TOOL_PARAMS,
        }

        messages = [{"role": m["role"], "content": m["content"]} for m in conversation_history]

        # Call 1: Force extraction
        response = await self.client.messages.create(
            model=self.model,
            max_completion_tokens=8000,
            system=system_prompt,
            messages=messages,
            tools=[claude_tool],
            tool_choice={"type": "tool", "name": "extract_fields"},
        )

        extractions = []
        for block in response.content:
            if block.type == "tool_use" and block.name == "extract_fields":
                extractions = block.input.get("extractions", [])

        # Call 2: Get text response
        messages.append({"role": "assistant", "content": response.content})
        messages.append({
            "role": "user",
            "content": [{
                "type": "tool_result",
                "tool_use_id": next(b.id for b in response.content if b.type == "tool_use"),
                "content": json.dumps({"status": "ok", "fields_extracted": len(extractions)}),
            }],
        })
        followup = await self.client.messages.create(
            model=self.model,
            max_completion_tokens=300,
            system=system_prompt,
            messages=messages,
        )
        agent_text = ""
        for block in followup.content:
            if block.type == "text":
                agent_text += block.text

        return agent_text, extractions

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

        result = {"intent": "new_info", "extractions": [], "affected_fields": [], "clear_fields": []}
        for block in response.content:
            if block.type == "tool_use" and block.name == "analyze_extraction":
                result["intent"] = block.input.get("intent", "new_info")
                result["extractions"] = block.input.get("extractions", [])
                result["affected_fields"] = block.input.get("affected_fields", [])
                result["clear_fields"] = block.input.get("clear_fields", [])
        return result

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



# ── Provider Registry ──

PROVIDERS = {
    "azure-gpt5.3": lambda: AzureOpenAIProvider(settings.azure_openai_deployment),
    "azure-gpt4o-mini": lambda: AzureOpenAIProvider("gpt-4o-mini"),
    "azure-gpt4o": lambda: AzureOpenAIProvider("gpt-4o"),
    "claude-sonnet": lambda: ClaudeProvider(settings.claude_chat_model),
    "claude-opus": lambda: ClaudeProvider(settings.claude_report_model),
}

AVAILABLE_MODELS = [
    {"id": "azure-gpt5.3", "name": "GPT 5.3", "provider": "azure-openai"},
    {"id": "azure-gpt4o-mini", "name": "GPT-4o Mini", "provider": "azure-openai"},
    {"id": "azure-gpt4o", "name": "GPT-4o", "provider": "azure-openai"},
    {"id": "claude-sonnet", "name": "Claude Sonnet 4", "provider": "anthropic"},
    {"id": "claude-opus", "name": "Claude Opus 4", "provider": "anthropic"},
]


def get_provider(model_id: str = "") -> LLMProvider:
    mid = model_id or settings.default_model
    factory = PROVIDERS.get(mid)
    if not factory:
        raise ValueError(f"Unknown model: {mid}. Available: {list(PROVIDERS.keys())}")
    return factory()