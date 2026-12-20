
"""Tests for spatial query intent detection."""

import pytest
from rubbleloop.llm.spatial_routing import (
    build_contextual_routing_guidance,
    detect_spatial_intents,
    get_analysis_intents,
    build_historical_reuse_guidance,
    requires_spatial_data,
    get_candidate_tools,
    build_spatial_routing_guidance,
    apply_spatial_routing_fallback,
    should_apply_spatial_routing_fallback,
    is_contextual_follow_up,
    is_historical_reuse_request,
can_reuse_historical_spatial_evidence,
    is_factory_siting_request,
)
from rubbleloop.llm.provider import ToolCall, ToolResult
from rubbleloop.llm.conversation import (
    ConversationContext,
    ConversationTurn,
)
from rubbleloop.llm.provider import ToolResult

from rubbleloop.llm.spatial_routing import (
    detect_spatial_intents,
    requires_spatial_data,
    get_candidate_tools,
    has_relevant_tool_evidence,
    has_missing_spatial_evidence,
    get_contextual_spatial_intents,
    get_tools_for_intents,
    get_contextual_candidate_tools,
)
from rubbleloop.llm.spatial_routing import (
    detect_spatial_intents,
)
from rubbleloop.llm.spatial_routing import (
    detect_spatial_intents,
    requires_spatial_data,
)

@pytest.mark.parametrize(
    "question,expected",
    [
        ("How much debris is there?", {"debris"}),
        ("Show rubble quantities", {"debris"}),
        ("Show damaged buildings", {"buildings"}),
        ("Show damaged roads", {"roads"}),
        ("What is the population?", {"population"}),
        ("Show debris clusters", {"debris", "clusters"}),
        ("What is the reconstruction priority?", {"priority"}),
        ("Which residential areas should be prioritized?", {"priority", "residential"}),
        ("Show hospitals", {"facilities"}),
        ("Show residential areas", {"residential"}),
        ("Where is Jabalia?", {"geography"}),
        ("كم كمية الركام؟", {"debris"}),
        ("كم عدد المباني؟", {"buildings"}),
        ("اعرض الطرق", {"roads"}),
        ("كم عدد السكان؟", {"population"}),
        ("اعرض تجمعات الركام", {"debris", "clusters"}),
        ("ما هي الأولويات؟", {"priority"}),
        ("اعرض المناطق السكنية التي يجب إعطاؤها الأولوية", {"priority", "residential"}),
        ("اعرض المستشفيات", {"facilities"}),
        ("اعرض المناطق السكنية", {"residential"}),
        ("أين تقع جباليا؟", {"geography"}),
    ],
)
def test_detect_spatial_intents(question, expected):
    assert detect_spatial_intents(question) == expected


@pytest.mark.parametrize(
    "question,expected",
    [
        (
            "Show roads near debris",
            {"roads", "proximity", "debris"},
        ),
        (
            "Population near debris",
            {"population", "proximity", "debris"},
        ),
        (
            "كم عدد السكان بالقرب من الركام؟",
            {"population", "proximity", "debris"},
        ),
        (
            "Compare building damage and debris",
            {"buildings", "debris"},
        ),
        (
            "Show hospitals near debris clusters",
            {"facilities", "proximity", "debris", "clusters"},
        ),
    ],
)
def test_detect_multiple_spatial_intents(question, expected):
    assert detect_spatial_intents(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        "Where is a suitable site for a debris recycling factory?",
        "Recommend a location for a recycling plant near debris",
        "أين الموقع المناسب لمصنع إعادة تدوير الركام؟",
    ],
)
def test_factory_siting_requests_require_spatial_data(question):
    assert is_factory_siting_request(question)
    assert requires_spatial_data(question)


def test_factory_siting_detection_does_not_capture_nearby_existing_facilities():
    assert not is_factory_siting_request(
        "Find existing recycling facilities near debris."
    )


def test_priority_criteria_preserve_independently_requested_debris():
    question = (
        "Show priority rankings based on building damage and also "
        "provide total debris quantities."
    )

    intents = get_analysis_intents(question)

    assert intents == {"priority", "debris"}
    assert "get_debris_statistics" in get_candidate_tools(question)
    assert "get_priority_ranking" in get_candidate_tools(question)


@pytest.mark.parametrize(
    "question",
    [
        "Hello",
        "Thank you",
        "What can you do?",
        "مرحبا",
        "شكرا",
        "",
        "   ",
    ],
)
def test_general_conversation(question):
    assert detect_spatial_intents(question) == frozenset()


def test_case_insensitive_detection():
    assert detect_spatial_intents(
        "SHOW DEBRIS AND ROADS"
    ) == {"debris", "roads"}


def test_english_word_boundaries():
    assert detect_spatial_intents(
        "The broadcast is starting"
    ) == frozenset()


@pytest.mark.parametrize(
    "question",
    [
        "How much debris is in Jabalia?",
        "How many buildings are damaged?",
        "Show roads near debris",
        "Calculate total debris",
        "Compare building damage and debris",
        "Where is Jabalia?",
        "What is the population of Rafah?",
        "What is the reconstruction priority?",
        "Which residential areas should be prioritized?",
        "Show hospitals near debris clusters",
        "List residential areas",
        "كم كمية الركام في جباليا؟",
        "كم عدد السكان؟",
        "اعرض الطرق المتضررة",
        "أين تقع جباليا؟",
        "قارن كمية الركام",
        "اعرض المناطق السكنية التي يجب إعطاؤها الأولوية",
    ],
)
def test_requires_spatial_data(question):
    assert requires_spatial_data(question) is True


@pytest.mark.parametrize(
    "question",
    [
        "Hello",
        "Thank you",
        "What can you do?",
        "What does debris mean?",
        "Define population exposure",
        "What is the definition of debris?",
        "Explain the concept of residential areas",
        "ما معنى الركام؟",
        "ما المقصود بالأولوية؟",
        "اشرح مفهوم الركام",
        "مرحبا",
        "",
    ],
)
def test_does_not_require_spatial_data(question):
    assert requires_spatial_data(question) is False



@pytest.mark.parametrize(
    "question,expected",
    [
        (
            "How much debris is there?",
            {
                "get_debris_statistics",
                "get_debris_by_area",
                "get_residential_debris_exposure",
            },
        ),
        (
            "Show damaged buildings",
            {
                "get_building_damage",
                "get_features_by_area",
            },
        ),
        (
            "Show damaged roads",
            {
                "get_road_damage",
                "get_features_by_area",
            },
        ),
        (
            "What is the population of Rafah?",
            {
                "get_locality_population",
                "get_population_exposure",
            },
        ),
        (
            "Where is Jabalia?",
            {
                "resolve_location",
                "get_area_geometry",
                "get_area_relationships",
            },
        ),
        (
            "What is the reconstruction priority?",
            {
                "get_priority_ranking",
                "get_locality_priority_comparison",
            },
        ),
        (
            "Which residential areas should be prioritized?",
            {
                "get_priority_ranking",
                "get_locality_priority_comparison",
            },
        ),
        (
            "Show priority rankings based on building damage, debris, and population.",
            {
                "get_priority_ranking",
                "get_locality_priority_comparison",
            },
        ),
        (
            "اعرض المناطق السكنية التي يجب إعطاؤها الأولوية",
            {
                "get_priority_ranking",
                "get_locality_priority_comparison",
            },
        ),
        (
            "Show hospitals",
            {"get_features_by_area"},
        ),
        (
            "Show debris clusters",
            {
                "get_debris_statistics",
                "get_debris_by_area",
                "get_residential_debris_exposure",
                "get_debris_clusters",
            },
        ),
    ],
)
def test_candidate_tools(question, expected):
    assert get_candidate_tools(question) == expected


@pytest.mark.parametrize(
    "question,expected",
    [
        (
            "Show population near debris",
            {"get_population_near_debris"},
        ),
        (
            "Show hospitals near debris clusters",
            {"get_cluster_facility_proximity"},
        ),
        (
            "Find roads near debris",
            {"find_nearby_features"},
        ),
        (
            "Find buildings near debris",
            {"find_nearby_features"},
        ),
        (
            "Find hospitals near debris",
            {"find_nearby_features"},
        ),
        (
            "كم عدد السكان بالقرب من الركام؟",
            {"get_population_near_debris"},
        ),
        (
            "اعرض المستشفيات بالقرب من تجمعات الركام",
            {"get_cluster_facility_proximity"},
        ),
        (
            "اعرض الطرق بالقرب من الركام",
            {"find_nearby_features"},
        ),
    ],
)
def test_specialized_candidate_tools(question, expected):
    assert get_candidate_tools(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        "Hello",
        "Thank you",
        "What does debris mean?",
        "ما معنى الركام؟",
        "",
    ],
)
def test_no_candidate_tools(question):
    assert get_candidate_tools(question) == frozenset()


def test_multiple_analysis_candidates():
    candidates = get_candidate_tools(
        "Compare building damage and debris"
    )

    assert "get_building_damage" in candidates
    assert "get_debris_statistics" in candidates
    assert "get_debris_by_area" in candidates


def test_candidate_tools_return_immutable_set():
    assert isinstance(
        get_candidate_tools("Show roads"),
        frozenset,
    )


def test_relevant_tool_evidence():
    result = ToolResult(
        name="get_debris_statistics",
        result={"total_known_debris_tonnes": 5000},
    )

    assert has_relevant_tool_evidence(
        "How much debris is there?",
        (result,),
    )


def test_unrelated_tool_evidence():
    result = ToolResult(
        name="get_road_damage",
        result={"total_road_segments": 100},
    )

    assert not has_relevant_tool_evidence(
        "How much debris is there?",
        (result,),
    )


def test_no_tool_evidence():
    assert not has_relevant_tool_evidence(
        "How much debris is there?",
        (),
    )


def test_failed_tool_evidence():
    result = ToolResult(
        name="get_debris_statistics",
        result={"error": "Dataset unavailable"},
        is_error=True,
    )

    assert not has_relevant_tool_evidence(
        "How much debris is there?",
        (result,),
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"value": None},
        {"status": "unavailable"},
        {"error": "Analysis failed"},
    ],
)
def test_unusable_tool_evidence(payload):
    result = ToolResult(
        name="get_debris_statistics",
        result=payload,
    )

    assert not has_relevant_tool_evidence(
        "How much debris is there?",
        (result,),
    )


def test_zero_is_relevant_evidence():
    result = ToolResult(
        name="get_debris_statistics",
        result={"total_known_debris_tonnes": 0},
    )

    assert has_relevant_tool_evidence(
        "How much debris is there?",
        (result,),
    )


def test_location_resolution_alone_is_insufficient():
    result = ToolResult(
        name="resolve_location",
        result={
            "status": "resolved",
            "matches": [
                {
                    "area_type": "locality",
                    "area_code": "24552790",
                }
            ],
        },
    )

    assert not has_relevant_tool_evidence(
        "How much debris is in Jabalia?",
        (result,),
    )


def test_specialized_analysis_requires_relevant_tool():
    result = ToolResult(
        name="get_population_exposure",
        result={"estimated_population": 1000},
    )

    assert not has_relevant_tool_evidence(
        "Show population near debris",
        (result,),
    )


def test_specialized_analysis_with_correct_tool():
    result = ToolResult(
        name="get_population_near_debris",
        result={"estimated_population": 1000},
    )

    assert has_relevant_tool_evidence(
        "Show population near debris",
        (result,),
    )


def test_multiple_results_with_relevant_evidence():
    results = (
        ToolResult(
            name="health_check",
            result={"status": "ok"},
        ),
        ToolResult(
            name="get_debris_statistics",
            result={"total_known_debris_tonnes": 5000},
        ),
    )

    assert has_relevant_tool_evidence(
        "How much debris is there?",
        results,
    )


@pytest.mark.parametrize(
    "question",
    [
        "How much debris is there?",
        "Show damaged roads",
        "Where is Jabalia?",
        "كم كمية الركام؟",
        "اعرض الطرق",
    ],
)
def test_missing_spatial_evidence(question):
    assert has_missing_spatial_evidence(question)


@pytest.mark.parametrize(
    "question",
    [
        "Hello",
        "Thank you",
        "What does debris mean?",
        "ما معنى الركام؟",
    ],
)
def test_general_questions_do_not_require_evidence(question):
    assert not has_missing_spatial_evidence(question)


def test_spatial_request_with_available_evidence():
    result = ToolResult(
        name="get_debris_statistics",
        result={"total_known_debris_tonnes": 5000},
    )

    assert not has_missing_spatial_evidence(
        "How much debris is there?",
        (result,),
    )


def test_spatial_request_with_unrelated_evidence():
    result = ToolResult(
        name="get_road_damage",
        result={"total_road_segments": 100},
    )

    assert has_missing_spatial_evidence(
        "How much debris is there?",
        (result,),
    )


def test_spatial_routing_guidance():
    guidance = build_spatial_routing_guidance(
        "How much debris is in Jabalia?"
    )

    assert "get_debris_statistics" in guidance
    assert "get_debris_by_area" in guidance
    assert "get_residential_debris_exposure" in guidance


def test_specialized_routing_guidance():
    guidance = build_spatial_routing_guidance(
        "Show population near debris"
    )

    assert "get_population_near_debris" in guidance
    assert "get_population_exposure" not in guidance


def test_routing_guidance_preserves_geographic_scope():
    guidance = build_spatial_routing_guidance(
        "How much debris is in Rafah?"
    )

    assert "Resolve named geographic areas" in guidance
    assert "Do not substitute Gaza-wide results" in guidance


def test_routing_guidance_is_not_exclusive():
    guidance = build_spatial_routing_guidance(
        "Show damaged roads"
    )

    assert "not an exclusive allowlist" in guidance


def test_arabic_routing_guidance():
    guidance = build_spatial_routing_guidance(
        "كم كمية الركام في جباليا؟"
    )

    assert "get_debris_by_area" in guidance


@pytest.mark.parametrize(
    "question",
    [
        "Hello",
        "Thank you",
        "What does debris mean?",
        "ما معنى الركام؟",
        "",
    ],
)
def test_no_guidance_for_general_questions(question):
    assert build_spatial_routing_guidance(question) == ""


def test_routing_guidance_is_deterministic():
    question = "Compare building damage and debris"

    assert (
        build_spatial_routing_guidance(question)
        == build_spatial_routing_guidance(question)
    )


def test_routing_fallback_without_tool_execution():
    answer = apply_spatial_routing_fallback(
        question="How much debris is in Jabalia?",
        answer="There are 999999 tonnes of debris.",
    )

    assert "999999" not in answer
    assert "Relevant spatial results were not obtained" in answer


def test_arabic_routing_fallback():
    answer = apply_spatial_routing_fallback(
        question="كم كمية الركام في جباليا؟",
        answer="كمية الركام 999999 طن.",
    )

    assert "999999" not in answer
    assert "لم يتم الحصول" in answer


def test_routing_fallback_preserves_general_answer():
    answer = "Hello! I am RubbleLoop."

    assert apply_spatial_routing_fallback(
        question="Hello",
        answer=answer,
    ) == answer


def test_routing_fallback_preserves_informational_answer():
    answer = "Debris is material remaining after destruction."

    assert apply_spatial_routing_fallback(
        question="What does debris mean?",
        answer=answer,
    ) == answer


@pytest.mark.parametrize("quantity", [0, 5000])
def test_routing_fallback_preserves_relevant_evidence(quantity):
    result = ToolResult(
        name="get_debris_statistics",
        result={"total_known_debris_tonnes": quantity},
    )

    answer = f"The estimated quantity is {quantity} tonnes."

    assert apply_spatial_routing_fallback(
        question="How much debris is there?",
        answer=answer,
        tool_results=(result,),
    ) == answer


def test_routing_fallback_rejects_unrelated_evidence():
    result = ToolResult(
        name="get_road_damage",
        result={"total_road_segments": 100},
    )

    answer = apply_spatial_routing_fallback(
        question="How much debris is there?",
        answer="There are 999999 tonnes.",
        tool_results=(result,),
    )

    assert "999999" not in answer
    assert "Relevant spatial results" in answer


def test_routing_fallback_rejects_failed_evidence():
    result = ToolResult(
        name="get_debris_statistics",
        result={"error": "Dataset unavailable"},
        is_error=True,
    )

    answer = apply_spatial_routing_fallback(
        question="How much debris is there?",
        answer="There are 999999 tonnes.",
        tool_results=(result,),
    )

    assert "999999" not in answer


@pytest.mark.parametrize(
    "status",
    ["ambiguous", "not_found"],
)
def test_routing_fallback_preserves_geographic_clarification(status):
    result = ToolResult(
        name="resolve_location",
        result={"status": status},
    )

    answer = "Could you clarify the requested location?"

    assert apply_spatial_routing_fallback(
        question="How much debris is in Gaza?",
        answer=answer,
        tool_results=(result,),
    ) == answer


def test_routing_fallback_preserves_resolution_error_response():
    result = ToolResult(
        name="resolve_location",
        result={"error": "Resolution failed"},
        is_error=True,
    )

    answer = "The requested location could not be resolved."

    assert apply_spatial_routing_fallback(
        question="How much debris is in Gaza?",
        answer=answer,
        tool_results=(result,),
    ) == answer


def test_routing_fallback_requires_more_than_location_resolution():
    result = ToolResult(
        name="resolve_location",
        result={
            "status": "resolved",
            "matches": [
                {
                    "area_type": "locality",
                    "area_code": "24552790",
                }
            ],
        },
    )

    answer = apply_spatial_routing_fallback(
        question="How much debris is in Jabalia?",
        answer="There are 999999 tonnes.",
        tool_results=(result,),
    )

    assert "999999" not in answer


def test_should_apply_fallback_without_evidence():
    assert should_apply_spatial_routing_fallback(
        "How much debris is in Jabalia?"
    )


def test_should_not_apply_fallback_for_general_question():
    assert not should_apply_spatial_routing_fallback(
        "Hello"
    )


def test_should_not_apply_fallback_with_relevant_evidence():
    result = ToolResult(
        name="get_debris_statistics",
        result={"total_known_debris_tonnes": 5000},
    )

    assert not should_apply_spatial_routing_fallback(
        "How much debris is there?",
        (result,),
    )


def test_should_apply_fallback_with_unrelated_evidence():
    result = ToolResult(
        name="get_road_damage",
        result={"total_road_segments": 100},
    )

    assert should_apply_spatial_routing_fallback(
        "How much debris is there?",
        (result,),
    )


@pytest.mark.parametrize(
    "status",
    ["ambiguous", "not_found"],
)
def test_should_not_apply_fallback_during_clarification(status):
    result = ToolResult(
        name="resolve_location",
        result={"status": status},
    )

    assert not should_apply_spatial_routing_fallback(
        "How much debris is in Gaza?",
        (result,),
    )


def test_should_apply_fallback_with_failed_analysis():
    result = ToolResult(
        name="get_debris_statistics",
        result={"error": "Analysis unavailable"},
        is_error=True,
    )

    assert should_apply_spatial_routing_fallback(
        "How much debris is there?",
        (result,),
    )


def test_should_not_apply_fallback_with_zero_value():
    result = ToolResult(
        name="get_debris_statistics",
        result={"total_known_debris_tonnes": 0},
    )

    assert not should_apply_spatial_routing_fallback(
        "How much debris is there?",
        (result,),
    )


@pytest.mark.parametrize(
    "question",
    [
        "What about Rafah?",
        "How about Khan Younis?",
        "And what about Jabalia?",
        "And in Rafah?",
        "And for Gaza City?",
        "And the roads?",
        "What about there?",
        "WHAT ABOUT RAFAH?",
        "  What about Rafah?",
        "وماذا عن رفح؟",
        "ماذا عن جباليا؟",
        "وماذا بالنسبة لخان يونس؟",
        "بالنسبة لرفح؟",
        "طيب ماذا عن غزة؟",
        "وفي جباليا؟",
        "وماذا في رفح؟",
    ],
)
def test_detect_contextual_follow_up(question):
    assert is_contextual_follow_up(question)


@pytest.mark.parametrize(
    "question",
    [
        "Hello",
        "Thank you",
        "How much debris is in Rafah?",
        "Show damaged roads",
        "What does debris mean?",
        "Compare Rafah and Jabalia",
        "كم كمية الركام في رفح؟",
        "اعرض الطرق المتضررة",
        "ما معنى الركام؟",
        "",
        "   ",
    ],
)
def test_independent_question_is_not_follow_up(question):
    assert not is_contextual_follow_up(question)


@pytest.mark.parametrize(
    "previous_question,question,expected",
    [
        (
            "How much debris is in Jabalia?",
            "What about Rafah?",
            {"debris"},
        ),
        (
            "Show damaged buildings",
            "What about Khan Younis?",
            {"buildings"},
        ),
        (
            "Show damaged buildings",
            "And the roads?",
            {"roads"},
        ),
        (
            "Show population near debris",
            "What about Rafah?",
            {"population", "proximity", "debris"},
        ),
        (
            "Show damaged roads",
            "How much debris is there?",
            {"debris"},
        ),
        (
            "كم كمية الركام في جباليا؟",
            "وماذا عن رفح؟",
            {"debris"},
        ),
        (
            "اعرض المباني المتضررة",
            "وماذا عن الطرق؟",
            {"roads"},
        ),
        (
            "Hello",
            "What about Rafah?",
            set(),
        ),
        (
            "What does debris mean?",
            "What about Rafah?",
            set(),
        ),
        (
            "How much debris is there?",
            "Thank you",
            set(),
        ),
        (
            "How much debris is there?",
            "Hello",
            set(),
        ),
        (
            "ما معنى الركام؟",
            "وماذا عن رفح؟",
            set(),
        ),
    ],
)
def test_contextual_spatial_intents(
    previous_question,
    question,
    expected,
):
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question=previous_question,
            answer="Previous assistant response.",
        )
    )

    assert get_contextual_spatial_intents(
        question,
        context,
    ) == frozenset(expected)


def test_contextual_intents_without_context():
    assert get_contextual_spatial_intents(
        "What about Rafah?"
    ) == frozenset()


def test_contextual_intents_with_empty_context():
    context = ConversationContext()

    assert get_contextual_spatial_intents(
        "What about Rafah?",
        context,
    ) == frozenset()


def test_explicit_intents_without_context():
    assert get_contextual_spatial_intents(
        "How much debris is there?"
    ) == frozenset({"debris"})


def test_contextual_intents_use_latest_turn():
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="How much debris is there?",
            answer="Debris analysis response.",
        )
    )

    context.add_turn(
        ConversationTurn(
            question="Show damaged roads",
            answer="Road analysis response.",
        )
    )

    assert get_contextual_spatial_intents(
        "What about Rafah?",
        context,
    ) == frozenset({"roads"})


def test_contextual_intents_do_not_modify_history():
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="How much debris is there?",
            answer="Debris analysis response.",
        )
    )

    original_turns = context.turns

    get_contextual_spatial_intents(
        "What about Rafah?",
        context,
    )

    assert context.turns == original_turns
    assert context.turn_count == 1


@pytest.mark.parametrize(
    "previous_question,question,expected",
    [
        (
            "How much debris is in Jabalia?",
            "What about Rafah?",
            {
                "get_debris_statistics",
                "get_debris_by_area",
                "get_residential_debris_exposure",
            },
        ),
        (
            "Show damaged buildings",
            "And the roads?",
            {
                "get_road_damage",
                "get_features_by_area",
            },
        ),
        (
            "Show population near debris",
            "What about Rafah?",
            {"get_population_near_debris"},
        ),
        (
            "Show hospitals near debris",
            "What about Jabalia?",
            {"find_nearby_features"},
        ),
        (
            "كم كمية الركام في جباليا؟",
            "وماذا عن رفح؟",
            {
                "get_debris_statistics",
                "get_debris_by_area",
                "get_residential_debris_exposure",
            },
        ),
        (
            "اعرض المباني المتضررة",
            "وماذا عن الطرق؟",
            {
                "get_road_damage",
                "get_features_by_area",
            },
        ),
        (
            "Hello",
            "What about Rafah?",
            set(),
        ),
        (
            "What does debris mean?",
            "What about Rafah?",
            set(),
        ),
        (
            "Show damaged roads",
            "Thank you",
            set(),
        ),
        (
            "Show damaged roads",
            "What does debris mean?",
            set(),
        ),
        (
            "Hello",
            "And the roads?",
            set(),
        ),
    ],
)
def test_contextual_candidate_tools(
    previous_question,
    question,
    expected,
):
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question=previous_question,
            answer="Previous assistant response.",
        )
    )

    assert get_contextual_candidate_tools(
        question,
        context,
    ) == frozenset(expected)


def test_contextual_candidates_without_context():
    assert get_contextual_candidate_tools(
        "What about Rafah?"
    ) == frozenset()


def test_contextual_candidates_with_empty_context():
    assert get_contextual_candidate_tools(
        "What about Rafah?",
        ConversationContext(),
    ) == frozenset()


def test_direct_candidates_preserved():
    question = "How much debris is there?"

    assert get_contextual_candidate_tools(
        question
    ) == get_candidate_tools(question)


def test_direct_request_overrides_previous_topic():
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="Show damaged buildings",
            answer="Building damage response.",
        )
    )

    question = "How much debris is there?"

    assert get_contextual_candidate_tools(
        question,
        context,
    ) == get_candidate_tools(question)


def test_empty_intents_return_no_tools():
    assert get_tools_for_intents(
        frozenset()
    ) == frozenset()


def test_unknown_intents_return_no_tools():
    assert get_tools_for_intents(
        frozenset({"unknown"})
    ) == frozenset()


def test_specialized_intent_mapping():
    assert get_tools_for_intents(
        frozenset({
            "population",
            "proximity",
            "debris",
        })
    ) == frozenset({
        "get_population_near_debris",
    })


def make_routing_context(
    resolution_results: tuple[ToolResult, ...] = (),
) -> ConversationContext:
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="How much debris is in Jabalia?",
            answer="Previous analysis response.",
            tool_results=resolution_results,
        )
    )

    return context


def make_resolved_location(code: str) -> ToolResult:
    return ToolResult(
        name="resolve_location",
        result={
            "status": "resolved",
            "matches": [
                {
                    "area_type": "locality",
                    "area_code": code,
                }
            ],
        },
    )


def test_contextual_guidance_for_new_location():
    context = make_routing_context(
        (make_resolved_location("24552790"),)
    )

    guidance = build_contextual_routing_guidance(
        "What about Rafah?",
        context,
    )

    assert "get_debris_by_area" in guidance
    assert "resolve it" in guidance
    assert "different geographic area" in guidance


def test_contextual_guidance_for_verified_area():
    context = make_routing_context(
        (make_resolved_location("24552790"),)
    )

    guidance = build_contextual_routing_guidance(
        "And the roads?",
        context,
    )

    assert "get_road_damage" in guidance
    assert "Reuse the verified geographic area" in guidance


def test_contextual_guidance_for_multiple_areas():
    context = make_routing_context(
        (
            make_resolved_location("24552790"),
            make_resolved_location("24552800"),
        )
    )

    guidance = build_contextual_routing_guidance(
        "And the roads?",
        context,
    )

    assert "Multiple geographic areas" in guidance
    assert "Ask for clarification" in guidance


@pytest.mark.parametrize(
    "status, expected_guidance",
    [
        ("ambiguous", "previous geographic location is unresolved"),
        ("not_found", "No verified geographic area"),
    ],
)
def test_contextual_guidance_for_unresolved_area(status, expected_guidance):
    context = make_routing_context(
        (
            ToolResult(
                name="resolve_location",
                result={"status": status},
            ),
        )
    )

    guidance = build_contextual_routing_guidance(
        "And the roads?",
        context,
    )

    assert expected_guidance in guidance
    if status == "ambiguous":
        assert "Do not reuse an unverified" in guidance


def test_contextual_guidance_without_verified_area():
    context = make_routing_context()

    guidance = build_contextual_routing_guidance(
        "What about Rafah?",
        context,
    )

    assert "No verified geographic area" in guidance


def test_contextual_guidance_without_context():
    assert build_contextual_routing_guidance(
        "What about Rafah?"
    ) == ""


def test_contextual_guidance_with_empty_context():
    assert build_contextual_routing_guidance(
        "What about Rafah?",
        ConversationContext(),
    ) == ""


@pytest.mark.parametrize(
    "question",
    [
        "Hello",
        "Thank you",
        "What does debris mean?",
        "How much debris is in Rafah?",
    ],
)
def test_contextual_guidance_ignores_independent_questions(
    question,
):
    context = make_routing_context()

    assert build_contextual_routing_guidance(
        question,
        context,
    ) == ""


def test_contextual_guidance_for_arabic_follow_up():
    context = make_routing_context(
        (make_resolved_location("24552790"),)
    )

    guidance = build_contextual_routing_guidance(
        "وماذا عن رفح؟",
        context,
    )

    assert "get_debris_by_area" in guidance
    assert "resolve it" in guidance


def test_contextual_guidance_preserves_geographic_context():
    context = make_routing_context(
        (make_resolved_location("24552790"),)
    )

    original = context.geographic_context

    build_contextual_routing_guidance(
        "What about Rafah?",
        context,
    )

    assert context.geographic_context == original


def test_contextual_guidance_is_advisory():
    context = make_routing_context()

    guidance = build_contextual_routing_guidance(
        "What about Rafah?",
        context,
    )

    assert "advisory, not mandatory" in guidance
    assert "supports the requested geographic scope" in guidance


@pytest.mark.parametrize(
    "question",
    [
        "Repeat the result",
        "Repeat the previous result",
        "Repeat your answer",
        "Summarize the previous results",
        "Restate the previous answer",
        "REPEAT THE RESULT",
        "Repeat the result?",
        "أعد النتيجة",
        "اعد النتيجة",
        "كرر النتيجة",
        "لخص النتيجة السابقة",
        "لخص النتائج السابقة",
        "أعد الإجابة السابقة",
    ],
)
def test_historical_reuse_request(question):
    assert is_historical_reuse_request(question)


@pytest.mark.parametrize(
    "question",
    [
        "What about Rafah?",
        "And the roads?",
        "Repeat the result for Rafah",
        "Repeat the result and calculate road damage",
        "Summarize the previous results for Jabalia",
        "How much debris is there?",
        "وماذا عن رفح؟",
        "أعد النتيجة في رفح",
        "Hello",
        "",
    ],
)
def test_new_requests_are_not_historical_reuse(question):
    assert not is_historical_reuse_request(question)


def make_historical_routing_context(
    payload,
    tool_name="get_debris_statistics",
    is_error=False,
    call_name=None,
):
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="How much debris is there?",
            answer="Previous analysis response.",
            tool_calls=(
                ToolCall(
                    name=call_name or tool_name,
                    arguments={},
                ),
            ),
            tool_results=(
                ToolResult(
                    name=tool_name,
                    result=payload,
                    is_error=is_error,
                ),
            ),
        )
    )

    return context


@pytest.mark.parametrize("quantity", [0, 5000])
def test_reuse_valid_historical_spatial_evidence(quantity):
    context = make_historical_routing_context(
        {"total_known_debris_tonnes": quantity}
    )

    assert can_reuse_historical_spatial_evidence(
        "Repeat the result",
        context,
    )


def test_reuse_arabic_historical_request():
    context = make_historical_routing_context(
        {"total_known_debris_tonnes": 5000}
    )

    assert can_reuse_historical_spatial_evidence(
        "أعد النتيجة",
        context,
    )


def test_historical_reuse_without_context():
    assert not can_reuse_historical_spatial_evidence(
        "Repeat the result"
    )


def test_historical_reuse_with_empty_context():
    assert not can_reuse_historical_spatial_evidence(
        "Repeat the result",
        ConversationContext(),
    )


def test_historical_reuse_rejects_failed_result():
    context = make_historical_routing_context(
        {"error": "Analysis unavailable"},
        is_error=True,
    )

    assert not can_reuse_historical_spatial_evidence(
        "Repeat the result",
        context,
    )


def test_historical_reuse_rejects_missing_value():
    context = make_historical_routing_context(
        {"total_known_debris_tonnes": None}
    )

    assert not can_reuse_historical_spatial_evidence(
        "Repeat the result",
        context,
    )


def test_historical_reuse_rejects_unrelated_tool():
    context = make_historical_routing_context(
        {"total_road_segments": 100},
        tool_name="get_road_damage",
    )

    assert not can_reuse_historical_spatial_evidence(
        "Repeat the result",
        context,
    )


def test_historical_reuse_rejects_mismatched_call():
    context = make_historical_routing_context(
        {"total_known_debris_tonnes": 5000},
        call_name="get_road_damage",
    )

    assert not can_reuse_historical_spatial_evidence(
        "Repeat the result",
        context,
    )


def test_historical_reuse_rejects_new_location():
    context = make_historical_routing_context(
        {"total_known_debris_tonnes": 5000}
    )

    assert not can_reuse_historical_spatial_evidence(
        "What about Rafah?",
        context,
    )


def test_historical_reuse_requires_latest_spatial_turn():
    context = make_historical_routing_context(
        {"total_known_debris_tonnes": 5000}
    )

    context.add_turn(
        ConversationTurn(
            question="Hello",
            answer="Hello!",
        )
    )

    assert not can_reuse_historical_spatial_evidence(
        "Repeat the result",
        context,
    )


@pytest.mark.parametrize("quantity", [0, 5000])
def test_historical_guidance_with_valid_evidence(quantity):
    context = make_historical_routing_context(
        {"total_known_debris_tonnes": quantity}
    )

    guidance = build_historical_reuse_guidance(
        "Repeat the result",
        context,
    )

    assert "Historical spatial evidence guidance" in guidance
    assert "relevant historical spatial evidence" in guidance
    assert "original geographic scope" in guidance
    assert "newly executed analysis" in guidance


def test_historical_guidance_without_context():
    guidance = build_historical_reuse_guidance(
        "Repeat the result"
    )

    assert "No eligible spatial evidence" in guidance
    assert "Do not substitute unrelated" in guidance


def test_historical_guidance_with_failed_evidence():
    context = make_historical_routing_context(
        {"error": "Analysis unavailable"},
        is_error=True,
    )

    guidance = build_historical_reuse_guidance(
        "Repeat the result",
        context,
    )

    assert "No eligible spatial evidence" in guidance


def test_historical_guidance_with_missing_value():
    context = make_historical_routing_context(
        {"total_known_debris_tonnes": None}
    )

    guidance = build_historical_reuse_guidance(
        "Repeat the result",
        context,
    )

    assert "No eligible spatial evidence" in guidance


def test_historical_guidance_for_arabic_request():
    context = make_historical_routing_context(
        {"total_known_debris_tonnes": 5000}
    )

    guidance = build_historical_reuse_guidance(
        "أعد النتيجة",
        context,
    )

    assert "relevant historical spatial evidence" in guidance


@pytest.mark.parametrize(
    "question",
    [
        "What about Rafah?",
        "And the roads?",
        "Repeat the result for Rafah",
        "How much debris is there?",
        "Thank you",
        "وماذا عن رفح؟",
    ],
)
def test_historical_guidance_ignores_new_requests(question):
    context = make_historical_routing_context(
        {"total_known_debris_tonnes": 5000}
    )

    assert build_historical_reuse_guidance(
        question,
        context,
    ) == ""


def test_historical_guidance_allows_ordinary_answers():
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="What is GIS?",
            answer="Geographic Information System.",
        )
    )

    guidance = build_historical_reuse_guidance(
        "Repeat the answer",
        context,
    )

    assert "Ordinary non-spatial answers" in guidance


@pytest.mark.parametrize(
    "english,arabic,expected_tool",
    [
        (
            "How much debris is in Jabalia?",
            "كم كمية الركام في جباليا؟",
            "get_debris_by_area",
        ),
        (
            "Show damaged buildings in Rafah",
            "اعرض المباني المتضررة في رفح",
            "get_building_damage",
        ),
        (
            "Show damaged roads",
            "اعرض الطرق المتضررة",
            "get_road_damage",
        ),
        (
            "What is the population of Jabalia?",
            "كم عدد السكان في جباليا؟",
            "get_locality_population",
        ),
        (
            "Show debris clusters",
            "اعرض تجمعات الركام",
            "get_debris_clusters",
        ),
        (
            "Show reconstruction priority",
            "اعرض أولوية إعادة الإعمار",
            "get_priority_ranking",
        ),
        (
            "Show hospitals near debris",
            "اعرض المستشفيات بالقرب من الركام",
            "find_nearby_features",
        ),
        (
            "Show residential areas",
            "اعرض المناطق السكنية",
            "get_residential_exposure",
        ),
        (
            "Show population near debris",
            "اعرض السكان بالقرب من الركام",
            "get_population_near_debris",
        ),
        (
            "Show the boundaries of Rafah",
            "اعرض حدود رفح",
            "get_area_geometry",
        ),
        (
            "Show schools in Jabalia",
            "اعرض المدارس في جباليا",
            "get_features_by_area",
        ),
        (
            "Show facilities near debris clusters",
            "اعرض المرافق بالقرب من تجمعات الركام",
            "get_cluster_facility_proximity",
        ),
    ],
)
def test_bilingual_spatial_routing(
    english,
    arabic,
    expected_tool,
):
    assert requires_spatial_data(english)
    assert requires_spatial_data(arabic)

    english_candidates = get_candidate_tools(english)
    arabic_candidates = get_candidate_tools(arabic)

    assert expected_tool in english_candidates
    assert expected_tool in arabic_candidates

    assert english_candidates == arabic_candidates


@pytest.mark.parametrize(
    "english,arabic",
    [
        (
            "Hello",
            "مرحبا",
        ),
        (
            "Thank you",
            "شكرا",
        ),
        (
            "What does debris mean?",
            "ما معنى الركام؟",
        ),
        (
            "Explain the concept of population density",
            "اشرح مفهوم الكثافة السكانية",
        ),
        (
            "What is the definition of reconstruction priority?",
            "ما المقصود بأولوية إعادة الإعمار؟",
        ),
        (
            "Define road damage",
            "ما معنى تضرر الطرق؟",
        ),
    ],
)
def test_bilingual_non_spatial_routing(
    english,
    arabic,
):
    assert not requires_spatial_data(english)
    assert not requires_spatial_data(arabic)

    assert get_candidate_tools(english) == frozenset()
    assert get_candidate_tools(arabic) == frozenset()


@pytest.mark.parametrize(
    "english_previous,arabic_previous,"
    "english_follow_up,arabic_follow_up",
    [
        (
            "How much debris is in Jabalia?",
            "كم كمية الركام في جباليا؟",
            "What about Rafah?",
            "وماذا عن رفح؟",
        ),
        (
            "Show damaged buildings",
            "اعرض المباني المتضررة",
            "And the roads?",
            "وماذا عن الطرق؟",
        ),
        (
            "Show population near debris",
            "اعرض السكان بالقرب من الركام",
            "What about Rafah?",
            "وماذا عن رفح؟",
        ),
        (
            "Show debris clusters",
            "اعرض تجمعات الركام",
            "What about Jabalia?",
            "وماذا عن جباليا؟",
        ),
    ],
)
def test_bilingual_contextual_routing(
    english_previous,
    arabic_previous,
    english_follow_up,
    arabic_follow_up,
):
    english_context = ConversationContext()
    arabic_context = ConversationContext()

    english_context.add_turn(
        ConversationTurn(
            question=english_previous,
            answer="Previous analysis response.",
        )
    )

    arabic_context.add_turn(
        ConversationTurn(
            question=arabic_previous,
            answer="نتيجة التحليل السابق.",
        )
    )

    english_candidates = get_contextual_candidate_tools(
        english_follow_up,
        english_context,
    )

    arabic_candidates = get_contextual_candidate_tools(
        arabic_follow_up,
        arabic_context,
    )

    assert english_candidates
    assert arabic_candidates

    assert english_candidates == arabic_candidates
