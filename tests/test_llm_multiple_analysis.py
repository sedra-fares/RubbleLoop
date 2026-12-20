"""Tests for individual analysis results and provenance."""

import pytest
from rubbleloop.llm.multiple_analysis import (
    scope_analysis_requirements,
)
from rubbleloop.llm.provider import ToolCall, ToolResult
from rubbleloop.llm.multiple_analysis import (
    AnalysisArea,
    AnalysisCoverage,
    AnalysisResult,
    AnalysisRequirement,
    apply_partial_analysis_notice,
    build_analysis_requirements,
    classify_analysis_status,
    collect_analysis_results,
    evaluate_analysis_coverage,
    evaluate_geographic_coverage,
    extract_analysis_area,
    matches_analysis_requirement,
)

def make_call(name, arguments=None, call_id=None):
    return ToolCall(
        name=name,
        arguments=arguments or {},
        call_id=call_id,
    )


def make_result(
    name,
    payload,
    call_id=None,
    is_error=False,
):
    return ToolResult(
        name=name,
        result=payload,
        call_id=call_id,
        is_error=is_error,
    )


@pytest.mark.parametrize(
    "payload,is_error,expected",
    [
        ({"debris_tonnes": 5000}, False, "available"),
        ({"debris_tonnes": 0}, False, "available"),
        ({"debris_tonnes": None}, False, "unavailable"),
        ({}, False, "unavailable"),
        ({"error": "Unavailable"}, True, "failed"),
        ({"error": "Unavailable"}, False, "unavailable"),
        ({"status": "unavailable"}, False, "unavailable"),
    ],
)
def test_classify_analysis_status(
    payload,
    is_error,
    expected,
):
    result = make_result(
        "get_debris_by_area",
        payload,
        is_error=is_error,
    )

    assert classify_analysis_status(result) == expected


def test_empty_analysis_collection():
    assert collect_analysis_results((), ()) == ()


def test_factory_siting_is_not_covered_by_debris_analysis():
    question = "Where is a suitable site for a debris recycling factory?"
    requirements = build_analysis_requirements(question)
    analyses = (
        AnalysisResult(
            analysis_id="analysis-1",
            tool_name="get_debris_statistics",
            arguments={},
            status="available",
            result={"total_known_debris_tonnes": 5000},
        ),
    )

    coverage = evaluate_analysis_coverage(analyses, requirements)

    assert coverage.status == "partial"
    assert "debris" in coverage.covered_requirements
    assert "factory_siting" in coverage.missing_requirements


def test_collect_single_analysis():
    call = make_call(
        "get_debris_by_area",
        {
            "area_type": "locality",
            "area_code": "101",
        },
        "call-1",
    )

    result = make_result(
        call.name,
        {"debris_tonnes": 5000},
        "call-1",
    )

    analyses = collect_analysis_results(
        (call,),
        (result,),
    )

    assert len(analyses) == 1

    analysis = analyses[0]

    assert analysis.analysis_id == "analysis-1"
    assert analysis.tool_name == call.name
    assert analysis.arguments == call.arguments
    assert analysis.status == "available"
    assert analysis.result == result.result


def test_multiple_different_analyses():
    calls = (
        make_call("get_debris_statistics"),
        make_call("get_building_damage"),
    )

    results = (
        make_result(
            "get_debris_statistics",
            {"total_known_debris_tonnes": 5000},
        ),
        make_result(
            "get_building_damage",
            {"total_buildings": 100},
        ),
    )

    analyses = collect_analysis_results(calls, results)

    assert len(analyses) == 2
    assert analyses[0].analysis_id == "analysis-1"
    assert analyses[1].analysis_id == "analysis-2"
    assert analyses[0].tool_name == calls[0].name
    assert analyses[1].tool_name == calls[1].name


def test_same_tool_different_geographic_areas():
    calls = (
        make_call(
            "get_debris_by_area",
            {
                "area_type": "locality",
                "area_code": "101",
            },
            "call-1",
        ),
        make_call(
            "get_debris_by_area",
            {
                "area_type": "locality",
                "area_code": "102",
            },
            "call-2",
        ),
    )

    results = (
        make_result(
            calls[0].name,
            {"debris_tonnes": 5000},
            "call-1",
        ),
        make_result(
            calls[1].name,
            {"debris_tonnes": 3000},
            "call-2",
        ),
    )

    analyses = collect_analysis_results(calls, results)

    assert len(analyses) == 2

    assert analyses[0].arguments["area_code"] == "101"
    assert analyses[1].arguments["area_code"] == "102"

    assert analyses[0].result["debris_tonnes"] == 5000
    assert analyses[1].result["debris_tonnes"] == 3000


def test_same_tool_different_parameters():
    calls = (
        make_call(
            "get_population_near_debris",
            {"distance_m": 100},
        ),
        make_call(
            "get_population_near_debris",
            {"distance_m": 500},
        ),
    )

    results = (
        make_result(
            calls[0].name,
            {"estimated_population": 1000},
        ),
        make_result(
            calls[1].name,
            {"estimated_population": 3000},
        ),
    )

    analyses = collect_analysis_results(calls, results)

    assert len(analyses) == 2
    assert analyses[0].arguments["distance_m"] == 100
    assert analyses[1].arguments["distance_m"] == 500


@pytest.mark.parametrize(
    "tool_name",
    [
        "health_check",
        "resolve_location",
        "get_area_geometry",
        "get_area_relationships",
    ],
)
def test_supporting_tools_are_excluded(tool_name):
    call = make_call(tool_name)

    result = make_result(
        tool_name,
        {"status": "resolved"},
    )

    assert collect_analysis_results(
        (call,),
        (result,),
    ) == ()


def test_supporting_tools_do_not_consume_analysis_ids():
    calls = (
        make_call("resolve_location"),
        make_call("get_debris_by_area"),
        make_call("get_area_geometry"),
        make_call("get_locality_population"),
    )

    results = (
        make_result(
            calls[0].name,
            {"status": "resolved"},
        ),
        make_result(
            calls[1].name,
            {"debris_tonnes": 5000},
        ),
        make_result(
            calls[2].name,
            {"type": "Feature"},
        ),
        make_result(
            calls[3].name,
            {"population": 10000},
        ),
    )

    analyses = collect_analysis_results(calls, results)

    assert len(analyses) == 2
    assert analyses[0].analysis_id == "analysis-1"
    assert analyses[1].analysis_id == "analysis-2"


def test_partial_analysis_results():
    calls = (
        make_call("get_debris_statistics"),
        make_call("get_building_damage"),
        make_call("get_population_exposure"),
    )

    results = (
        make_result(
            calls[0].name,
            {"total_known_debris_tonnes": 5000},
        ),
        make_result(
            calls[1].name,
            {"error": "Tool failed"},
            is_error=True,
        ),
        make_result(
            calls[2].name,
            {"population": None},
        ),
    )

    analyses = collect_analysis_results(calls, results)

    assert [item.status for item in analyses] == [
        "available",
        "failed",
        "unavailable",
    ]

    assert analyses[0].result is not None
    assert analyses[1].result is None
    assert analyses[2].result is None


def test_mismatched_lengths_are_rejected():
    with pytest.raises(ValueError, match="matching lengths"):
        collect_analysis_results(
            (make_call("get_debris_statistics"),),
            (),
        )


def test_mismatched_tool_names_are_rejected():
    with pytest.raises(ValueError, match="names must match"):
        collect_analysis_results(
            (make_call("get_debris_statistics"),),
            (
                make_result(
                    "get_building_damage",
                    {"count": 10},
                ),
            ),
        )


def test_mismatched_call_ids_are_rejected():
    with pytest.raises(
        ValueError,
        match="identifiers must match",
    ):
        collect_analysis_results(
            (
                make_call(
                    "get_debris_statistics",
                    call_id="call-1",
                ),
            ),
            (
                make_result(
                    "get_debris_statistics",
                    {"debris_tonnes": 100},
                    call_id="call-2",
                ),
            ),
        )


def test_analysis_arguments_are_copied():
    call = make_call(
        "get_debris_by_area",
        {"area_code": "101"},
    )

    result = make_result(
        call.name,
        {"debris_tonnes": 5000},
    )

    analysis = collect_analysis_results(
        (call,),
        (result,),
    )[0]

    analysis.arguments["area_code"] = "999"

    assert call.arguments["area_code"] == "101"


def test_nested_analysis_results_are_copied():
    call = make_call("get_debris_statistics")

    result = make_result(
        call.name,
        {
            "summary": {
                "debris_tonnes": 5000,
            },
        },
    )

    analysis = collect_analysis_results(
        (call,),
        (result,),
    )[0]

    analysis.result["summary"]["debris_tonnes"] = 999

    assert result.result["summary"]["debris_tonnes"] == 5000

@pytest.mark.parametrize(
    "tool_name,arguments,expected",
    [
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "area_code": "101",
            },
            AnalysisArea("locality", "101"),
        ),
        (
            "get_features_by_area",
            {
                "area_type": "governorate",
                "area_code": "201",
            },
            AnalysisArea("governorate", "201"),
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "neighborhood",
                "area_code": "301",
            },
            AnalysisArea("neighborhood", "301"),
        ),
        (
            "get_locality_population",
            {"locality_code": "101"},
            AnalysisArea("locality", "101"),
        ),
        (
            "get_locality_priority_comparison",
            {"locality_code": "102"},
            AnalysisArea("locality", "102"),
        ),
        (
            "get_debris_statistics",
            {},
            None,
        ),
        (
            "get_locality_priority_comparison",
            {},
            None,
        ),
        (
            "get_debris_by_area",
            {},
            None,
        ),
        (
            "get_debris_by_area",
            {"area_type": "locality"},
            None,
        ),
        (
            "get_debris_by_area",
            {"area_code": "101"},
            None,
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "invalid",
                "area_code": "101",
            },
            None,
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "area_code": "",
            },
            None,
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "area_code": "   ",
            },
            None,
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "area_code": 101,
            },
            None,
        ),
        (
            "get_locality_population",
            {"locality_code": None},
            None,
        ),
        (
            "get_debris_statistics",
            {
                "area_type": "locality",
                "area_code": "101",
            },
            None,
        ),
    ],
)
def test_extract_analysis_area(
    tool_name,
    arguments,
    expected,
):
    call = make_call(tool_name, arguments)

    assert extract_analysis_area(call) == expected


def test_collect_preserves_multiple_geographic_areas():
    calls = (
        make_call(
            "get_debris_by_area",
            {
                "area_type": "locality",
                "area_code": "101",
            },
        ),
        make_call(
            "get_debris_by_area",
            {
                "area_type": "locality",
                "area_code": "102",
            },
        ),
    )

    results = (
        make_result(
            calls[0].name,
            {"debris_tonnes": 5000},
        ),
        make_result(
            calls[1].name,
            {"debris_tonnes": 3000},
        ),
    )

    analyses = collect_analysis_results(calls, results)

    assert analyses[0].area == AnalysisArea(
        "locality", "101"
    )

    assert analyses[1].area == AnalysisArea(
        "locality", "102"
    )

    assert analyses[0].area != analyses[1].area


def test_collect_preserves_area_for_failed_analysis():
    call = make_call(
        "get_debris_by_area",
        {
            "area_type": "locality",
            "area_code": "102",
        },
    )

    result = make_result(
        call.name,
        {"error": "Analysis failed"},
        is_error=True,
    )

    analysis = collect_analysis_results(
        (call,),
        (result,),
    )[0]

    assert analysis.status == "failed"
    assert analysis.area == AnalysisArea(
        "locality", "102"
    )
    assert analysis.result is None


def test_collect_preserves_area_for_unavailable_analysis():
    call = make_call(
        "get_locality_population",
        {"locality_code": "101"},
    )

    result = make_result(
        call.name,
        {"population": None},
    )

    analysis = collect_analysis_results(
        (call,),
        (result,),
    )[0]

    assert analysis.status == "unavailable"
    assert analysis.area == AnalysisArea(
        "locality", "101"
    )


def test_collect_does_not_invent_geographic_scope():
    call = make_call("get_debris_statistics")

    result = make_result(
        call.name,
        {"total_known_debris_tonnes": 5000},
    )

    analysis = collect_analysis_results(
        (call,),
        (result,),
    )[0]

    assert analysis.status == "available"
    assert analysis.area is None

def make_area_analysis(
    area_code,
    tool_name="get_debris_by_area",
    payload=None,
    is_error=False,
):
    call = make_call(
        tool_name,
        {
            "area_type": "locality",
            "area_code": area_code,
        },
    )

    result = make_result(
        tool_name,
        payload,
        is_error=is_error,
    )

    return collect_analysis_results(
        (call,),
        (result,),
    )[0]


@pytest.mark.parametrize(
    "available_codes,expected_missing,complete",
    [
        (("101", "102"), (), True),
        (("101",), ("102",), False),
        (("102",), ("101",), False),
        ((), ("101", "102"), False),
        (("101", "102", "103"), (), True),
        (("103",), ("101", "102"), False),
    ],
)
def test_geographic_coverage(
    available_codes,
    expected_missing,
    complete,
):
    required = (
        AnalysisArea("locality", "101"),
        AnalysisArea("locality", "102"),
    )

    analyses = tuple(
        make_area_analysis(
            code,
            payload={"debris_tonnes": 5000},
        )
        for code in available_codes
    )

    coverage = evaluate_geographic_coverage(
        analyses,
        required,
        tool_names=frozenset({"get_debris_by_area"}),
    )

    assert coverage.is_complete is complete

    assert coverage.missing_areas == tuple(
        AnalysisArea("locality", code)
        for code in expected_missing
    )


@pytest.mark.parametrize(
    "payload,is_error",
    [
        ({"error": "Failed"}, True),
        ({"debris_tonnes": None}, False),
        ({}, False),
    ],
)
def test_unavailable_analysis_does_not_cover_area(
    payload,
    is_error,
):
    area = AnalysisArea("locality", "101")

    analysis = make_area_analysis(
        "101",
        payload=payload,
        is_error=is_error,
    )

    coverage = evaluate_geographic_coverage(
        (analysis,),
        (area,),
        tool_names=frozenset({"get_debris_by_area"}),
    )

    assert coverage.covered_areas == ()
    assert coverage.missing_areas == (area,)
    assert not coverage.is_complete


def test_unrelated_tool_does_not_cover_area():
    area = AnalysisArea("locality", "101")

    analysis = make_area_analysis(
        "101",
        tool_name="get_features_by_area",
        payload={"matched_features": 100},
    )

    coverage = evaluate_geographic_coverage(
        (analysis,),
        (area,),
        tool_names=frozenset({"get_debris_by_area"}),
    )

    assert coverage.missing_areas == (area,)
    assert not coverage.is_complete


def test_duplicate_required_areas_are_removed():
    area = AnalysisArea("locality", "101")

    analysis = make_area_analysis(
        "101",
        payload={"debris_tonnes": 5000},
    )

    coverage = evaluate_geographic_coverage(
        (analysis,),
        (area, area),
        tool_names=frozenset({"get_debris_by_area"}),
    )

    assert coverage.required_areas == (area,)
    assert coverage.covered_areas == (area,)
    assert coverage.is_complete


def test_empty_required_areas_are_not_complete():
    coverage = evaluate_geographic_coverage(
        (),
        (),
        tool_names=frozenset({"get_debris_by_area"}),
    )

    assert not coverage.is_complete


def test_zero_debris_is_valid_geographic_evidence():
    area = AnalysisArea("locality", "101")

    analysis = make_area_analysis(
        "101",
        payload={"debris_tonnes": 0},
    )

    coverage = evaluate_geographic_coverage(
        (analysis,),
        (area,),
        tool_names=frozenset({"get_debris_by_area"}),
    )

    assert coverage.covered_areas == (area,)
    assert coverage.is_complete

def make_analysis(
    tool_name,
    payload,
    arguments=None,
    is_error=False,
):
    call = make_call(tool_name, arguments)

    result = make_result(
        tool_name,
        payload,
        is_error=is_error,
    )

    return collect_analysis_results(
        (call,),
        (result,),
    )[0]


@pytest.mark.parametrize(
    "available_tools,expected_status",
    [
        (
            ("get_debris_statistics", "get_building_damage"),
            "complete",
        ),
        (
            ("get_debris_statistics",),
            "partial",
        ),
        (
            ("get_building_damage",),
            "partial",
        ),
        (
            (),
            "unavailable",
        ),
        (
            ("get_population_exposure",),
            "unavailable",
        ),
    ],
)
def test_multiple_analysis_coverage(
    available_tools,
    expected_status,
):
    requirements = (
        AnalysisRequirement(
            "debris",
            frozenset({"get_debris_statistics"}),
        ),
        AnalysisRequirement(
            "buildings",
            frozenset({"get_building_damage"}),
        ),
    )

    analyses = tuple(
        make_analysis(tool, {"count": 100})
        for tool in available_tools
    )

    coverage = evaluate_analysis_coverage(
        analyses,
        requirements,
    )

    assert coverage.status == expected_status


def test_partial_coverage_preserves_requirement_ids():
    requirements = (
        AnalysisRequirement(
            "debris",
            frozenset({"get_debris_statistics"}),
        ),
        AnalysisRequirement(
            "buildings",
            frozenset({"get_building_damage"}),
        ),
        AnalysisRequirement(
            "population",
            frozenset({"get_population_exposure"}),
        ),
    )

    analyses = (
        make_analysis(
            "get_debris_statistics",
            {"debris_tonnes": 5000},
        ),
        make_analysis(
            "get_building_damage",
            {"error": "Failed"},
            is_error=True,
        ),
    )

    coverage = evaluate_analysis_coverage(
        analyses,
        requirements,
    )

    assert coverage.status == "partial"
    assert coverage.covered_requirements == ("debris",)
    assert coverage.missing_requirements == (
        "buildings",
        "population",
    )


@pytest.mark.parametrize(
    "payload,is_error",
    [
        ({"error": "Failed"}, True),
        ({"debris_tonnes": None}, False),
        ({}, False),
    ],
)
def test_unusable_results_do_not_cover_requirement(
    payload,
    is_error,
):
    requirement = AnalysisRequirement(
        "debris",
        frozenset({"get_debris_statistics"}),
    )

    analysis = make_analysis(
        "get_debris_statistics",
        payload,
        is_error=is_error,
    )

    coverage = evaluate_analysis_coverage(
        (analysis,),
        (requirement,),
    )

    assert coverage.status == "unavailable"
    assert coverage.covered_requirements == ()
    assert coverage.missing_requirements == ("debris",)


def test_no_requirements_returns_undetermined():
    coverage = evaluate_analysis_coverage((), ())

    assert coverage.status == "undetermined"
    assert coverage.covered_requirements == ()
    assert coverage.missing_requirements == ()


def test_duplicate_requirement_ids_are_rejected():
    requirements = (
        AnalysisRequirement(
            "debris",
            frozenset({"get_debris_statistics"}),
        ),
        AnalysisRequirement(
            "debris",
            frozenset({"get_debris_by_area"}),
        ),
    )

    with pytest.raises(ValueError, match="must be unique"):
        evaluate_analysis_coverage((), requirements)


@pytest.mark.parametrize(
    "available_codes,expected_status",
    [
        (("101", "102"), "complete"),
        (("101",), "partial"),
        (("102",), "partial"),
        ((), "unavailable"),
        (("103",), "unavailable"),
    ],
)
def test_analysis_coverage_across_multiple_areas(
    available_codes,
    expected_status,
):
    requirements = tuple(
        AnalysisRequirement(
            f"debris-{code}",
            frozenset({"get_debris_by_area"}),
            AnalysisArea("locality", code),
        )
        for code in ("101", "102")
    )

    analyses = tuple(
        make_area_analysis(
            code,
            payload={"debris_tonnes": 5000},
        )
        for code in available_codes
    )

    coverage = evaluate_analysis_coverage(
        analyses,
        requirements,
    )

    assert coverage.status == expected_status


def test_multiple_analyses_and_multiple_areas():
    requirements = tuple(
        AnalysisRequirement(
            f"{analysis_name}-{code}",
            frozenset({tool_name}),
            AnalysisArea("locality", code),
        )
        for code in ("101", "102")
        for analysis_name, tool_name in (
            ("debris", "get_debris_by_area"),
            ("population", "get_locality_population"),
        )
    )

    analyses = (
        make_area_analysis(
            "101",
            payload={"debris_tonnes": 5000},
        ),
        make_area_analysis(
            "102",
            payload={"debris_tonnes": 3000},
        ),
        make_analysis(
            "get_locality_population",
            {"population": 10000},
            {"locality_code": "101"},
        ),
    )

    coverage = evaluate_analysis_coverage(
        analyses,
        requirements,
    )

    assert coverage.status == "partial"

    assert coverage.covered_requirements == (
        "debris-101",
        "population-101",
        "debris-102",
    )

    assert coverage.missing_requirements == (
        "population-102",
    )


def test_global_result_cannot_cover_specific_area():
    requirement = AnalysisRequirement(
        "local-debris",
        frozenset({
            "get_debris_statistics",
            "get_debris_by_area",
        }),
        AnalysisArea("locality", "101"),
    )

    analysis = make_analysis(
        "get_debris_statistics",
        {"debris_tonnes": 5000},
    )

    coverage = evaluate_analysis_coverage(
        (analysis,),
        (requirement,),
    )

    assert coverage.status == "unavailable"


def test_alternative_tool_can_cover_requirement():
    requirement = AnalysisRequirement(
        "debris",
        frozenset({
            "get_debris_statistics",
            "get_debris_by_area",
        }),
    )

    analysis = make_area_analysis(
        "101",
        payload={"debris_tonnes": 5000},
    )

    coverage = evaluate_analysis_coverage(
        (analysis,),
        (requirement,),
    )

    assert coverage.status == "complete"


def test_successful_retry_covers_failed_requirement():
    requirement = AnalysisRequirement(
        "debris",
        frozenset({"get_debris_statistics"}),
    )

    analyses = (
        make_analysis(
            "get_debris_statistics",
            {"error": "Failed"},
            is_error=True,
        ),
        make_analysis(
            "get_debris_statistics",
            {"debris_tonnes": 5000},
        ),
    )

    coverage = evaluate_analysis_coverage(
        analyses,
        (requirement,),
    )

    assert coverage.status == "complete"


def test_zero_value_covers_requirement():
    requirement = AnalysisRequirement(
        "debris",
        frozenset({"get_debris_statistics"}),
    )

    analysis = make_analysis(
        "get_debris_statistics",
        {"debris_tonnes": 0},
    )

    coverage = evaluate_analysis_coverage(
        (analysis,),
        (requirement,),
    )

    assert coverage.status == "complete"

@pytest.mark.parametrize(
    "question,expected_ids",
    [
        (
            "How much debris is there?",
            {"debris"},
        ),
        (
            "Show debris and damaged buildings",
            {"debris", "buildings"},
        ),
        (
            "Compare debris and population",
            {"debris", "population"},
        ),
        (
            "Show damaged buildings and roads",
            {"buildings", "roads"},
        ),
        (
            "Show debris, buildings and population",
            {"debris", "buildings", "population"},
        ),
        (
            "كم كمية الركام؟",
            {"debris"},
        ),
        (
            "اعرض كمية الركام وعدد المباني",
            {"debris", "buildings"},
        ),
        (
            "قارن كمية الركام وعدد السكان",
            {"debris", "population"},
        ),
        (
            "What is debris?",
            set(),
        ),
        (
            "ما معنى الركام؟",
            set(),
        ),
        (
            "Hello",
            set(),
        ),
        (
            "Show population near debris",
            set(),
        ),
        (
            "Which residential areas should be prioritized?",
            {"priority"},
        ),
        (
            "Show priority rankings based on building damage, debris, and population.",
            {"priority"},
        ),
        (
            "Show priority rankings, building damage, and debris quantities.",
            {"buildings", "debris", "priority"},
        ),
        (
            "Show priorities and exposure in residential areas.",
            {"priority", "residential"},
        ),
        (
            "اعرض المناطق التي يجب إعطاؤها الأولوية",
            {"priority"},
        ),
        (
            "اعرض أولويات المناطق السكنية بناء على أضرار المباني والركام.",
            {"priority"},
        ),
        (
            "Show facilities near debris clusters",
            set(),
        ),
        (
            "اعرض السكان بالقرب من الركام",
            set(),
        ),
    ],
)
def test_build_analysis_requirements(
    question,
    expected_ids,
):
    requirements = build_analysis_requirements(question)

    assert {
        requirement.requirement_id
        for requirement in requirements
    } == expected_ids


def test_generated_requirements_have_unique_ids():
    requirements = build_analysis_requirements(
        "Show debris, buildings, roads and population"
    )

    ids = [
        requirement.requirement_id
        for requirement in requirements
    ]

    assert len(ids) == len(set(ids))


def test_generated_requirements_exclude_supporting_tools():
    requirements = build_analysis_requirements(
        "Show debris and buildings"
    )

    supporting_tools = {
        "health_check",
        "resolve_location",
        "get_area_geometry",
        "get_area_relationships",
    }

    for requirement in requirements:
        assert not (
            requirement.tool_names & supporting_tools
        )


def test_generated_requirements_do_not_invent_areas():
    requirements = build_analysis_requirements(
        "Show debris and buildings in Jabalia"
    )

    assert requirements

    assert all(
        requirement.area is None
        for requirement in requirements
    )

@pytest.mark.parametrize(
    "intent,layer_name,expected",
    [
        (
            "buildings",
            "unosat_buildings_gaza",
            True,
        ),
        (
            "buildings",
            "unosat_roads_gaza",
            False,
        ),
        (
            "roads",
            "unosat_roads_gaza",
            True,
        ),
        (
            "roads",
            "unosat_buildings_gaza",
            False,
        ),
        (
            "facilities",
            "critical_facility_points_gaza",
            True,
        ),
        (
            "facilities",
            "critical_facility_polygons_gaza",
            True,
        ),
        (
            "facilities",
            "residential_areas_gaza",
            False,
        ),
        (
            "residential",
            "residential_areas_gaza",
            True,
        ),
        (
            "residential",
            "unosat_buildings_gaza",
            False,
        ),
        (
            "buildings",
            None,
            False,
        ),
        (
            "buildings",
            123,
            False,
        ),
    ],
)
def test_layer_specific_evidence_matching(
    intent,
    layer_name,
    expected,
):
    question = (
        "Show residential areas"
        if intent == "residential"
        else f"Show {intent}"
    )

    requirements = build_analysis_requirements(question)

    requirement = next(
        item
        for item in requirements
        if item.requirement_id == intent
    )

    analysis = make_analysis(
        "get_features_by_area",
        {"matched_features": 100},
        {"layer_name": layer_name},
    )

    assert matches_analysis_requirement(
        analysis,
        requirement,
    ) is expected


def test_dedicated_analysis_does_not_require_layer_name():
    requirements = build_analysis_requirements(
        "Show buildings"
    )

    requirement = requirements[0]

    analysis = make_analysis(
        "get_building_damage",
        {"total_buildings": 100},
    )

    assert matches_analysis_requirement(
        analysis,
        requirement,
    )


def test_generic_tool_cannot_cover_unrelated_requirements():
    requirements = build_analysis_requirements(
        "Show buildings and roads"
    )

    analysis = make_analysis(
        "get_features_by_area",
        {"matched_features": 100},
        {"layer_name": "unosat_roads_gaza"},
    )

    coverage = evaluate_analysis_coverage(
        (analysis,),
        requirements,
    )

    assert coverage.status == "partial"
    assert coverage.covered_requirements == ("roads",)
    assert coverage.missing_requirements == ("buildings",)


def test_multiple_correct_layers_cover_requirements():
    requirements = build_analysis_requirements(
        "Show buildings and roads"
    )

    analyses = (
        make_analysis(
            "get_features_by_area",
            {"matched_features": 100},
            {"layer_name": "unosat_buildings_gaza"},
        ),
        make_analysis(
            "get_features_by_area",
            {"matched_features": 50},
            {"layer_name": "unosat_roads_gaza"},
        ),
    )

    coverage = evaluate_analysis_coverage(
        analyses,
        requirements,
    )

    assert coverage.status == "complete"
    assert coverage.missing_requirements == ()


def test_correct_layer_with_failed_result_is_not_evidence():
    requirements = build_analysis_requirements(
        "Show buildings"
    )

    analysis = make_analysis(
        "get_features_by_area",
        {"error": "Failed"},
        {"layer_name": "unosat_buildings_gaza"},
        is_error=True,
    )

    coverage = evaluate_analysis_coverage(
        (analysis,),
        requirements,
    )

    assert coverage.status == "unavailable"

@pytest.mark.parametrize(
    "question,answer,expected_notice",
    [
        (
            "Show debris and buildings",
            "The available debris is 5000 tonnes.",
            "Not all requested analysis results",
        ),
        (
            "اعرض كمية الركام وعدد المباني",
            "كمية الركام المتاحة 5000 طن.",
            "لم يتم الحصول على جميع نتائج",
        ),
    ],
)
def test_partial_analysis_notice(
    question,
    answer,
    expected_notice,
):
    coverage = AnalysisCoverage(
        status="partial",
        covered_requirements=("debris",),
        missing_requirements=("buildings",),
    )

    result = apply_partial_analysis_notice(
        question,
        answer,
        coverage,
    )

    assert result.startswith(answer)
    assert expected_notice in result


@pytest.mark.parametrize(
    "status",
    ["complete", "unavailable", "undetermined"],
)
def test_non_partial_coverage_preserves_answer(status):
    coverage = AnalysisCoverage(
        status=status,
        covered_requirements=(),
        missing_requirements=(),
    )

    answer = "Original assistant answer."

    assert apply_partial_analysis_notice(
        "Show debris",
        answer,
        coverage,
    ) == answer

def test_scope_requirements_for_multiple_areas():
    requirements = (
        AnalysisRequirement(
            requirement_id="debris",
            tool_names=frozenset({"get_debris_by_area"}),
        ),
    )

    areas = (
        AnalysisArea("locality", "MOCK_001"),
        AnalysisArea("locality", "MOCK_002"),
    )

    scoped = scope_analysis_requirements(
        requirements,
        areas,
    )

    assert len(scoped) == 2

    assert scoped[0].requirement_id == (
        "debris:locality:MOCK_001"
    )

    assert scoped[1].requirement_id == (
        "debris:locality:MOCK_002"
    )

    assert scoped[0].area == areas[0]
    assert scoped[1].area == areas[1]

    assert scoped[0].tool_names == requirements[0].tool_names
    assert scoped[1].tool_names == requirements[0].tool_names

@pytest.mark.parametrize(
    "available_codes,expected_status",
    [
        (["MOCK_001", "MOCK_002"], "complete"),
        (["MOCK_001"], "partial"),
        (["MOCK_002"], "partial"),
        ([], "unavailable"),
        (["MOCK_003"], "unavailable"),
    ],
)
def test_multiple_area_analysis_coverage(
    available_codes,
    expected_status,
):
    requirements = (
        AnalysisRequirement(
            requirement_id="debris",
            tool_names=frozenset({"get_debris_by_area"}),
        ),
    )

    areas = (
        AnalysisArea("locality", "MOCK_001"),
        AnalysisArea("locality", "MOCK_002"),
    )

    scoped = scope_analysis_requirements(
        requirements,
        areas,
    )

    analyses = tuple(
        make_area_analysis(
            code,
            payload={"debris_tonnes": 5000},
        )
        for code in available_codes
    )

    coverage = evaluate_analysis_coverage(
        analyses,
        scoped,
    )

    assert coverage.status == expected_status

    assert coverage.covered_requirements == tuple(
        f"debris:locality:{area.area_code}"
        for area in areas
        if area.area_code in available_codes
    )

    assert coverage.missing_requirements == tuple(
        f"debris:locality:{area.area_code}"
        for area in areas
        if area.area_code not in available_codes
    )

def test_scope_requirements_deduplicates_areas():
    requirements = (
        AnalysisRequirement(
            requirement_id="debris",
            tool_names=frozenset({"get_debris_by_area"}),
        ),
    )

    first = AnalysisArea("locality", "MOCK_001")
    second = AnalysisArea("locality", "MOCK_002")

    scoped = scope_analysis_requirements(
        requirements,
        (first, first, second, second),
    )

    assert len(scoped) == 2
    assert scoped[0].area == first
    assert scoped[1].area == second

@pytest.mark.parametrize(
    "areas",
    [
        (),
        (AnalysisArea("locality", "MOCK_001"),),
    ],
)
def test_scope_preserves_single_area_requirements(areas):
    requirements = (
        AnalysisRequirement(
            requirement_id="debris",
            tool_names=frozenset({"get_debris_by_area"}),
        ),
    )

    assert scope_analysis_requirements(
        requirements,
        areas,
    ) == requirements

def test_scope_preserves_allowed_layers():
    requirements = (
        AnalysisRequirement(
            requirement_id="buildings",
            tool_names=frozenset({"get_features_by_area"}),
            allowed_layers=frozenset({
                "unosat_buildings_gaza",
            }),
        ),
    )

    areas = (
        AnalysisArea("locality", "MOCK_001"),
        AnalysisArea("locality", "MOCK_002"),
    )

    scoped = scope_analysis_requirements(
        requirements,
        areas,
    )

    assert len(scoped) == 2

    assert all(
        requirement.allowed_layers
        == requirements[0].allowed_layers
        for requirement in scoped
    )

def test_scope_does_not_expand_multiple_analysis_types():
    requirements = (
        AnalysisRequirement(
            requirement_id="debris",
            tool_names=frozenset({"get_debris_by_area"}),
        ),
        AnalysisRequirement(
            requirement_id="population",
            tool_names=frozenset({"get_locality_population"}),
        ),
    )

    areas = (
        AnalysisArea("locality", "MOCK_001"),
        AnalysisArea("locality", "MOCK_002"),
    )

    assert scope_analysis_requirements(
        requirements,
        areas,
    ) == requirements




def test_strip_summary_uses_returned_zones_for_both_methods():
    from rubbleloop.llm.multiple_analysis import strip_exposure_summary

    question = "Analyze debris, building damage and population across the Gaza Strip."
    rows = [
        {"estimated_population": 10.125, "all_touched_estimated_population": 20.125},
        {"estimated_population": 50.125, "all_touched_estimated_population": 60.125},
    ]
    results = {
        "get_debris_statistics": {"total_known_debris_tonnes": 1200, "mean_debris_tonnes": 100},
        "get_building_damage": {"selected_feature_count": 43},
        "get_residential_exposure": {"results": [{"exposed_site_count": 17}]},
        "get_population_exposure": {
            "returned_areas": 2, "results": rows,
            "summary": {"all_touched_estimated_population": 999},
        },
    }
    groups = tuple(AnalysisResult(str(i), name, {}, "available", result)
                   for i, (name, result) in enumerate(results.items()))
    answer = strip_exposure_summary(question, groups)
    assert "1,200.00 metric tonnes" in answer and "43 recorded" in answer
    assert "17 assessment sites" in answer
    assert "60.25" in answer and "80.25" in answer and "999" not in answer
    assert strip_exposure_summary("Analyze Gaza City", groups) is None
    assert strip_exposure_summary(question, groups + groups[:1]) is None
    rows[0].pop("all_touched_estimated_population")
    assert strip_exposure_summary(question, groups) is None
