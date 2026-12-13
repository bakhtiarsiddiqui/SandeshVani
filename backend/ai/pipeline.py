"""LangGraph pipeline for AI campaign draft generation.

Graph structure:
  generate → validate → persist → END

The pipeline is stateless across calls: each invocation receives a fresh
PipelineState, runs all nodes, and returns the final state dict.

The AI **never publishes** content. The 'persist' node saves drafts with
status='pending_approval'; a human must explicitly approve before the draft
can enter the campaign workflow.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from langgraph.graph import END, StateGraph

from ai.prompts.campaign import build_campaign_system_prompt, build_campaign_user_prompt
from ai.providers.base import LLMProvider
from ai.schemas import GeneratedDraft, GeneratedVariation
from ai.state import PipelineState
from ai.structured_output import extract_variations
from ai.validators import validate_draft

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Node implementations
# ---------------------------------------------------------------------------


def _make_generate_node(provider: LLMProvider):
    """Factory: returns a generate node bound to the given provider."""

    async def generate(state: PipelineState) -> dict[str, Any]:
        brief = state["brief"]
        system = build_campaign_system_prompt()
        prompt = build_campaign_user_prompt(brief)
        logger.info(
            "Generating draft: provider=%s model=%s channel=%s lang=%s type=%s",
            provider.name,
            provider.model,
            brief.channel,
            brief.language,
            brief.content_type,
        )
        raw_response = await provider.generate(prompt=prompt, system=system)
        primary_text, variations = extract_variations(raw_response)
        return {
            "raw_text": primary_text,
            "raw_variations": variations,
            "provider_name": provider.name,
            "provider_model": provider.model,
        }

    return generate


def _validate_node(state: PipelineState) -> dict[str, Any]:
    """Build the GeneratedDraft object and run all validators."""
    brief = state["brief"]
    raw_text = state["raw_text"]
    provider_name = state.get("provider_name", "unknown")
    provider_model = state.get("provider_model", "unknown")

    draft = GeneratedDraft.build(
        language=brief.language,
        channel=brief.channel,
        text=raw_text,
        provider=provider_name,
        model=provider_model,
    )

    key_facts_dict = brief.key_facts.model_dump()
    warnings = validate_draft(draft, key_facts_dict, tone=brief.tone)

    variations: list[GeneratedVariation] = []
    for idx, item in enumerate(state.get("raw_variations") or []):
        v_draft = GeneratedDraft.build(
            language=brief.language,
            channel=brief.channel,
            text=item["text"],
            provider=provider_name,
            model=provider_model,
        )
        variations.append(
            GeneratedVariation(
                index=idx,
                label=item["label"],
                text=v_draft.text,
                char_count=v_draft.char_count,
                within_limit=v_draft.within_limit,
                validation_warnings=validate_draft(
                    v_draft, key_facts_dict, tone=brief.tone
                ),
            )
        )

    if warnings:
        logger.warning(
            "Validation warnings for request %s: %s", state["request_id"], warnings
        )

    return {
        "draft": draft,
        "variations": variations,
        "validation_warnings": warnings,
    }


def _make_persist_node(db_writer):
    """Factory: returns a persist node that uses the supplied async db_writer."""

    async def persist(state: PipelineState) -> dict[str, Any]:
        try:
            await db_writer(
                request_id=state["request_id"],
                brief=state["brief"],
                draft=state["draft"],
                warnings=state.get("validation_warnings", []),
            )
            return {"persisted": True, "error": None}
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to persist draft: %s", exc)
            return {"persisted": False, "error": str(exc)}

    return persist


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------


def build_pipeline(provider: LLMProvider, db_writer) -> StateGraph:
    """Construct and compile the LangGraph pipeline."""
    graph = StateGraph(PipelineState)

    graph.add_node("generate", _make_generate_node(provider))
    graph.add_node("validate", _validate_node)
    graph.add_node("persist", _make_persist_node(db_writer))

    graph.set_entry_point("generate")
    graph.add_edge("generate", "validate")
    graph.add_edge("validate", "persist")
    graph.add_edge("persist", END)

    return graph.compile()


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


async def run_pipeline(
    brief,
    provider: LLMProvider,
    db_writer,
    request_id: uuid.UUID | None = None,
) -> PipelineState:
    """Run the full generation pipeline and return the final state."""
    request_id = request_id or uuid.uuid4()
    initial_state: PipelineState = {
        "request_id": request_id,
        "brief": brief,
    }
    pipeline = build_pipeline(provider, db_writer)
    final_state: PipelineState = await pipeline.ainvoke(initial_state)
    return final_state
