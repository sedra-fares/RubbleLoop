
"""Tests for verified geographic conversation context."""

import pytest

from rubbleloop.llm.conversation import (
    ConversationContext,
    ConversationTurn,
)
from rubbleloop.llm.geographic_context import (
    GeographicArea,
    GeographicContext,
    update_geographic_context,
)
from rubbleloop.llm.geographic_provenance import (
    GeographicProvenance,
)
from rubbleloop.llm.provider import ToolCall, ToolResult
from rubbleloop.llm.tool_validation import ToolValidationError


JABALIA = GeographicArea("locality", "MOCK_001")
RAFAH = GeographicArea("locality", "MOCK_002")


def resolution(area):
    return ToolResult(
        name="resolve_location",
        result={
            "status": "resolved",
            "matches": [
                {
                    "area_type": area.area_type,
                    "area_code": area.area_code,
                }
            ],
        },
    )


def resolved_context(area):
    return GeographicContext(
        status="resolved",
        areas=(area,),
    )


def area_call(area):
    return ToolCall(
        name="get_debris_by_area",
        arguments={
            "area_type": area.area_type,
            "area_code": area.area_code,
        },
    )


def test_initial_context():
    context = GeographicContext()

    assert context.status == "none"
    assert context.areas == ()
    assert context.active_area is None
    assert not context.requires_clarification


def test_single_location_resolution():
    context = update_geographic_context(
        GeographicContext(),
        (resolution(JABALIA),),
    )

    assert context.status == "resolved"
    assert context.active_area == JABALIA


def test_follow_up_preserves_context():
    previous = resolved_context(JABALIA)

    context = update_geographic_context(previous, ())

    assert context == previous


def test_new_location_replaces_previous_context():
    context = update_geographic_context(
        resolved_context(JABALIA),
        (resolution(RAFAH),),
    )

    assert context.active_area == RAFAH
    assert JABALIA not in context.areas


def test_multiple_locations():
    context = update_geographic_context(
        GeographicContext(),
        (resolution(JABALIA), resolution(RAFAH)),
    )

    assert context.status == "multiple"
    assert context.areas == (JABALIA, RAFAH)
    assert context.active_area is None


def test_duplicate_locations_are_removed():
    context = update_geographic_context(
        GeographicContext(),
        (resolution(JABALIA), resolution(JABALIA)),
    )

    assert context.status == "resolved"
    assert context.areas == (JABALIA,)


@pytest.mark.parametrize(
    "status",
    ["ambiguous", "not_found"],
)
def test_unresolved_location_clears_previous_context(status):
    result = ToolResult(
        name="resolve_location",
        result={
            "status": status,
            "matches": [],
        },
    )

    context = update_geographic_context(
        resolved_context(JABALIA),
        (result,),
    )

    assert context.status == "unresolved"
    assert context.areas == ()
    assert context.active_area is None
    assert context.requires_clarification


def test_failed_resolution_clears_context():
    result = ToolResult(
        name="resolve_location",
        result={"error": "Resolution failed"},
        is_error=True,
    )

    context = update_geographic_context(
        resolved_context(JABALIA),
        (result,),
    )

    assert context.status == "unresolved"
    assert context.active_area is None


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"status": "resolved", "matches": []},
        {"status": "resolved", "matches": ["invalid"]},
        {
            "status": "resolved",
            "matches": [
                {
                    "area_type": "invalid",
                    "area_code": "MOCK_001",
                }
            ],
        },
        {
            "status": "resolved",
            "matches": [
                {
                    "area_type": "locality",
                    "area_code": "",
                }
            ],
        },
    ],
)
def test_malformed_resolution(payload):
    result = ToolResult(
        name="resolve_location",
        result=payload,
    )

    context = update_geographic_context(
        resolved_context(JABALIA),
        (result,),
    )

    assert context.status == "unresolved"
    assert context.areas == ()


def test_clarification_restores_context():
    context = update_geographic_context(
        GeographicContext(status="unresolved"),
        (resolution(RAFAH),),
    )

    assert context.status == "resolved"
    assert context.active_area == RAFAH


def test_non_geographic_result_preserves_context():
    result = ToolResult(
        name="get_debris_statistics",
        result={"total_debris_tonnes": 5000},
    )

    previous = resolved_context(JABALIA)

    assert update_geographic_context(
        previous,
        (result,),
    ) == previous


def test_conversation_updates_geographic_context():
    conversation = ConversationContext()

    conversation.add_turn(
        ConversationTurn(
            question="How much debris is in Jabalia?",
            answer="Location resolved.",
            tool_results=(resolution(JABALIA),),
        )
    )

    assert conversation.geographic_context.active_area == JABALIA


@pytest.mark.parametrize(
    "question",
    [
        "What about its population?",
        "طيب كم عدد السكان فيها؟",
    ],
)
def test_conversation_follow_up_preserves_context(question):
    conversation = ConversationContext()

    conversation.add_turn(
        ConversationTurn(
            question="Jabalia locality",
            answer="Location resolved.",
            tool_results=(resolution(JABALIA),),
        )
    )

    conversation.add_turn(
        ConversationTurn(
            question=question,
            answer="Follow-up response.",
        )
    )

    assert conversation.geographic_context.active_area == JABALIA


def test_context_survives_history_truncation():
    conversation = ConversationContext(max_turns=1)

    conversation.add_turn(
        ConversationTurn(
            question="Jabalia locality",
            answer="Location resolved.",
            tool_results=(resolution(JABALIA),),
        )
    )

    conversation.add_turn(
        ConversationTurn(
            question="What about its population?",
            answer="Follow-up response.",
        )
    )

    assert conversation.turn_count == 1
    assert conversation.geographic_context.active_area == JABALIA


def test_clear_resets_geographic_context():
    conversation = ConversationContext()

    conversation.add_turn(
        ConversationTurn(
            question="Jabalia locality",
            answer="Location resolved.",
            tool_results=(resolution(JABALIA),),
        )
    )

    conversation.clear()

    assert conversation.turn_count == 0
    assert conversation.geographic_context.status == "none"


def test_conversations_have_independent_contexts():
    first = ConversationContext()
    second = ConversationContext()

    first.add_turn(
        ConversationTurn(
            question="Jabalia locality",
            answer="Location resolved.",
            tool_results=(resolution(JABALIA),),
        )
    )

    assert first.geographic_context.active_area == JABALIA
    assert second.geographic_context.status == "none"


def test_provenance_restores_verified_context():
    provenance = GeographicProvenance()

    provenance.register_context(
        resolved_context(JABALIA)
    )

    assert provenance.is_verified(
        JABALIA.area_type,
        JABALIA.area_code,
    )


def test_active_location_is_allowed():
    provenance = GeographicProvenance()

    context = resolved_context(JABALIA)
    provenance.register_context(context)

    call = area_call(JABALIA)

    provenance.validate_call(call)
    provenance.validate_context_call(call, context)


def test_old_verified_location_is_rejected():
    provenance = GeographicProvenance()

    provenance.register_result(resolution(JABALIA))
    provenance.register_result(resolution(RAFAH))

    context = resolved_context(RAFAH)
    call = area_call(JABALIA)

    provenance.validate_call(call)

    with pytest.raises(ToolValidationError):
        provenance.validate_context_call(call, context)


def test_unresolved_context_blocks_area_call():
    provenance = GeographicProvenance()

    provenance.register_result(resolution(JABALIA))

    with pytest.raises(ToolValidationError):
        provenance.validate_context_call(
            area_call(JABALIA),
            GeographicContext(status="unresolved"),
        )


def test_multiple_context_allows_verified_members():
    provenance = GeographicProvenance()

    context = GeographicContext(
        status="multiple",
        areas=(JABALIA, RAFAH),
    )

    provenance.register_context(context)

    for area in context.areas:
        call = area_call(area)

        provenance.validate_call(call)
        provenance.validate_context_call(call, context)


def test_multiple_context_rejects_unrelated_area():
    provenance = GeographicProvenance()

    other = GeographicArea("locality", "MOCK_003")

    context = GeographicContext(
        status="multiple",
        areas=(JABALIA, RAFAH),
    )

    provenance.register_context(context)
    provenance.register_result(resolution(other))

    with pytest.raises(ToolValidationError):
        provenance.validate_context_call(
            area_call(other),
            context,
        )


def test_resolution_allowed_during_unresolved_context():
    provenance = GeographicProvenance()

    call = ToolCall(
        name="resolve_location",
        arguments={"query": "Rafah"},
    )

    provenance.validate_context_call(
        call,
        GeographicContext(status="unresolved"),
    )
