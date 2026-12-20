
"""Tests for geographic resolution safeguards."""

import pytest

from rubbleloop.llm.provider import ToolCall, ToolResult
from rubbleloop.llm.geographic_guard import (
    detect_explicit_area_types,
    enforce_resolution_scope,
    requires_geographic_clarification,
)


@pytest.mark.parametrize(
    "question, expected",
    [
        ("How much debris is in Gaza?", set()),
        ("How much debris is in Gaza city?", {"locality"}),
        ("Gaza locality", {"locality"}),
        ("Gaza Governorate", {"governorate"}),
        ("Jabalia town", {"locality"}),
        ("Al Remal neighborhood", {"neighborhood"}),
        ("Al Remal neighbourhood", {"neighborhood"}),
        ("GAZA GOVERNORATE", {"governorate"}),
        ("كم كمية الركام في غزة؟", set()),
        ("كم كمية الركام في مدينة غزة؟", {"locality"}),
        ("كم كمية الركام في محافظة غزة؟", {"governorate"}),
        ("كم كمية الركام في حي الرمال؟", {"neighborhood"}),
        ("كم كمية الركام في بلدة جباليا؟", {"locality"}),
        ("كم كمية الركام في قطاع غزة؟", set()),
        (
            "Compare Gaza locality and governorate",
            {"locality", "governorate"},
        ),
        (
            "قارن بين مدينة غزة ومحافظة غزة",
            {"locality", "governorate"},
        ),
    ],
)
def test_detect_explicit_area_types(question, expected):
    assert detect_explicit_area_types(question) == expected


@pytest.mark.parametrize(
    "question, arguments, expected",
    [
        (
            "How much debris is in Khan Yunis?",
            {"name": "Khan Yunis", "area_type": "locality"},
            None,
        ),
        (
            "How much debris is in Khan Yunis locality?",
            {"name": "Khan Yunis"},
            "locality",
        ),
        (
            "How much debris is in Khan Yunis city?",
            {"name": "Khan Yunis"},
            "locality",
        ),
        (
            "How much debris is in Khan Yunis Governorate?",
            {"name": "Khan Yunis"},
            "governorate",
        ),
        (
            "How much debris is in Khan Yunis locality?",
            {"name": "Khan Yunis", "area_type": "governorate"},
            "locality",
        ),
        (
            "Compare Khan Yunis locality and governorate",
            {"name": "Khan Yunis", "area_type": "locality"},
            None,
        ),
        (
            "كم كمية الركام في غزة؟",
            {"name": "غزة", "area_type": "locality"},
            None,
        ),
        (
            "كم كمية الركام في مدينة غزة؟",
            {"name": "غزة"},
            "locality",
        ),
        (
            "كم كمية الركام في محافظة غزة؟",
            {"name": "غزة", "area_type": "locality"},
            "governorate",
        ),
        (
            "كم كمية الركام في حي الرمال؟",
            {"name": "الرمال"},
            "neighborhood",
        ),
        (
            "How much debris is in Jabalia?",
            {"name": "Jabalia"},
            None,
        ),
        (
            "Gaza city",
            {"name": "Gaza", "area_type": None},
            "locality",
        ),
    ],
)
def test_enforce_resolution_scope(
    question,
    arguments,
    expected,
):
    call = ToolCall(
        name="resolve_location",
        arguments=arguments,
    )

    guarded = enforce_resolution_scope(
        question,
        call,
    )

    assert guarded.arguments.get("area_type") == expected
    assert guarded.arguments["name"] == arguments["name"]


def test_original_arguments_not_modified():
    call = ToolCall(
        name="resolve_location",
        arguments={
            "name": "Gaza",
            "area_type": "locality",
        },
    )

    guarded = enforce_resolution_scope(
        "How much debris is in Gaza?",
        call,
    )

    assert call.arguments["area_type"] == "locality"
    assert "area_type" not in guarded.arguments


def test_preserve_call_id():
    call = ToolCall(
        name="resolve_location",
        arguments={"name": "Gaza"},
        call_id="call-123",
    )

    guarded = enforce_resolution_scope(
        "Gaza city",
        call,
    )

    assert guarded.call_id == "call-123"


def test_preserve_tool_name():
    call = ToolCall(
        name="resolve_location",
        arguments={"name": "Gaza"},
    )

    guarded = enforce_resolution_scope(
        "Gaza city",
        call,
    )

    assert guarded.name == "resolve_location"


def test_non_geographic_tool_unchanged():
    call = ToolCall(
        name="get_debris_by_area",
        arguments={
            "area_type": "locality",
            "limit": 5,
        },
    )

    guarded = enforce_resolution_scope(
        "Which five localities have the most debris?",
        call,
    )

    assert guarded is call


@pytest.mark.parametrize(
    "status, expected",
    [
        ("resolved", False),
        ("ambiguous", True),
        ("not_found", False),
        ("unexpected_status", True),
        (None, True),
    ],
)
def test_requires_geographic_clarification(
    status,
    expected,
):
    result = ToolResult(
        name="resolve_location",
        result={"status": status},
    )

    assert (
        requires_geographic_clarification(result)
        == expected
    )


def test_failed_location_resolution():
    result = ToolResult(
        name="resolve_location",
        result={"error": "Resolution failed."},
        is_error=True,
    )

    assert requires_geographic_clarification(result)


def test_missing_resolution_status():
    result = ToolResult(
        name="resolve_location",
        result={},
    )

    assert requires_geographic_clarification(result)


def test_missing_resolution_payload_requires_clarification():
    result = ToolResult(
        name="resolve_location",
        result=None,
    )

    assert requires_geographic_clarification(result)


def test_non_geographic_result():
    result = ToolResult(
        name="get_debris_statistics",
        result={"total_debris_tonnes": 1000},
    )

    assert not requires_geographic_clarification(result)


def test_non_geographic_error():
    result = ToolResult(
        name="get_debris_statistics",
        result={"error": "Analysis failed."},
        is_error=True,
    )

    assert not requires_geographic_clarification(result)
