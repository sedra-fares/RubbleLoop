
"""Tests for deterministic priority tool selection."""

import pytest

from rubbleloop.llm.priority_guard import enforce_priority_scope
from rubbleloop.llm.provider import ToolCall
from rubbleloop.llm.tool_validation import ToolValidationError


LOCALITY_TOOL = "get_locality_priority_comparison"
RESIDENTIAL_TOOL = "get_priority_ranking"


@pytest.mark.parametrize(
    "question",
    [
        "Which localities have the highest priority?",
        "Which locality has the highest priority?",
        "Which cities should be prioritized?",
        "Which city has the highest priority?",
        "Which towns should be prioritized?",
        "Which town has the highest priority?",
        "Rank population centers by priority.",
        "Rank population centres by priority.",
        "ما التجمعات السكانية الأعلى أولوية؟",
        "ما التجمع السكاني الأعلى أولوية؟",
        "ما المدن الأعلى أولوية؟",
        "ما البلدات الأعلى أولوية؟",
    ],
)
def test_locality_scope(question):
    enforce_priority_scope(
        question,
        ToolCall(
            name=LOCALITY_TOOL,
            arguments={"limit": 5},
        ),
    )

    with pytest.raises(
        ToolValidationError,
        match="get_locality_priority_comparison",
    ):
        enforce_priority_scope(
            question,
            ToolCall(
                name=RESIDENTIAL_TOOL,
                arguments={"limit": 5},
            ),
        )


@pytest.mark.parametrize(
    "question",
    [
        "Which residential areas have the highest priority?",
        "Which residential area has the highest priority?",
        "Rank residential polygons by priority.",
        "Which residential polygon ranks first?",
        "ما المناطق السكنية الأعلى أولوية؟",
        "ما المنطقة السكنية الأعلى أولوية؟",
    ],
)
def test_residential_scope(question):
    enforce_priority_scope(
        question,
        ToolCall(
            name=RESIDENTIAL_TOOL,
            arguments={"limit": 5},
        ),
    )

    with pytest.raises(
        ToolValidationError,
        match="get_priority_ranking",
    ):
        enforce_priority_scope(
            question,
            ToolCall(
                name=LOCALITY_TOOL,
                arguments={"limit": 5},
            ),
        )


@pytest.mark.parametrize(
    "tool_name",
    [LOCALITY_TOOL, RESIDENTIAL_TOOL],
)
@pytest.mark.parametrize(
    "question",
    [
        "Show priority rankings.",
        "What should be prioritized?",
        "ما المناطق الأعلى أولوية؟",
        "Compare localities and residential areas.",
        "قارن التجمعات السكانية والمناطق السكنية.",
    ],
)
def test_unspecified_or_mixed_scope(question, tool_name):
    enforce_priority_scope(
        question,
        ToolCall(
            name=tool_name,
            arguments={},
        ),
    )


@pytest.mark.parametrize(
    "tool_name",
    [
        "resolve_location",
        "get_debris_by_area",
        "get_locality_population",
        "get_residential_debris_exposure",
        "get_population_exposure",
        "get_building_damage",
    ],
)
def test_unrelated_tools_not_restricted(tool_name):
    enforce_priority_scope(
        "Which localities have the highest priority?",
        ToolCall(
            name=tool_name,
            arguments={},
        ),
    )


def test_case_insensitive_locality_scope():
    with pytest.raises(ToolValidationError):
        enforce_priority_scope(
            "Rank LOCALITIES by priority.",
            ToolCall(
                name=RESIDENTIAL_TOOL,
                arguments={},
            ),
        )


def test_case_insensitive_residential_scope():
    with pytest.raises(ToolValidationError):
        enforce_priority_scope(
            "Rank RESIDENTIAL AREAS by priority.",
            ToolCall(
                name=LOCALITY_TOOL,
                arguments={},
            ),
        )


def test_allowed_call_arguments_preserved():
    arguments = {"limit": 5}

    call = ToolCall(
        name=LOCALITY_TOOL,
        arguments=arguments,
    )

    enforce_priority_scope(
        "Which localities have the highest priority?",
        call,
    )

    assert call.arguments == {"limit": 5}


def test_rejected_call_arguments_preserved():
    call = ToolCall(
        name=RESIDENTIAL_TOOL,
        arguments={"limit": 5},
    )

    with pytest.raises(ToolValidationError):
        enforce_priority_scope(
            "Which localities have the highest priority?",
            call,
        )

    assert call.name == RESIDENTIAL_TOOL
    assert call.arguments == {"limit": 5}


def test_original_arabic_locality_failure():
    question = (
        "ما التجمعات السكانية التي يجب إعطاؤها "
        "الأولوية لإزالة الركام حسب مؤشر الأولوية؟"
    )

    with pytest.raises(ToolValidationError):
        enforce_priority_scope(
            question,
            ToolCall(
                name=RESIDENTIAL_TOOL,
                arguments={"limit": 10},
            ),
        )

    enforce_priority_scope(
        question,
        ToolCall(
            name=LOCALITY_TOOL,
            arguments={"limit": 10},
        ),
    )


def test_original_arabic_residential_question():
    question = (
        "ما المناطق السكنية الخمس الأعلى "
        "حسب مؤشر الأولوية؟"
    )

    enforce_priority_scope(
        question,
        ToolCall(
            name=RESIDENTIAL_TOOL,
            arguments={"limit": 5},
        ),
    )

    with pytest.raises(ToolValidationError):
        enforce_priority_scope(
            question,
            ToolCall(
                name=LOCALITY_TOOL,
                arguments={"limit": 5},
            ),
        )
