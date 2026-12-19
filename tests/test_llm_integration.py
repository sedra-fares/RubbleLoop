"""LLM-010. Synthetic codes/measurements are fixture labels, never official data."""

from contextlib import asynccontextmanager
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from google.genai import types

from rubbleloop.backend import assistant, main
from rubbleloop.llm.assistant_service import AssistantService
from rubbleloop.llm.mcp_client import MCPToolError, RubbleLoopMCPClient
from rubbleloop.llm.orchestrator import RubbleLoopOrchestrator
from rubbleloop.llm.provider import LLMToolResponse, ToolCall, ToolResult
from rubbleloop.llm.response_validation import is_analytical_evidence
from rubbleloop.llm.session_manager import SessionManager
from rubbleloop.llm.spatial_routing import get_candidate_tools
from rubbleloop.mcp_server.server import mcp


class SyntheticClient(RubbleLoopMCPClient):
    """Real MCP registration and argument schemas, scripted analytical results."""

    @asynccontextmanager
    async def connect(self):
        yield mcp

    async def list_tools(self, session):
        tools = await session.list_tools()
        return [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in tools]

    async def call_tool(self, session, tool_name, arguments):
        name, args, value = self.pending.pop(0)
        assert (name, args) == (tool_name, arguments)
        if value is None:
            raise MCPToolError("Synthetic dataset unavailable")
        return value


def response(calls=(), text=""):
    parts = [types.Part(function_call=types.FunctionCall(name=c.name, args=c.arguments))
             for c in calls] or [types.Part.from_text(text=text)]
    return (LLMToolResponse(model="fixture", provider="gemini", text=text, tool_calls=calls),
            types.Content(role="model", parts=parts))


@pytest.fixture
def chat(monkeypatch):
    provider = Mock()
    client = SyntheticClient()
    service = AssistantService(assistant=RubbleLoopOrchestrator(provider, client),
                               session_manager=SessionManager(max_turns=2))
    monkeypatch.setattr(assistant, "get_assistant_service", lambda: service)
    api = TestClient(main.app)

    def ask(question, steps, session=None, answer="Synthetic answer", rejected=(), requested=None):
        client.pending = list(steps)
        calls = tuple(ToolCall(name, args) for name, args, _ in steps) + rejected
        if requested is not None:
            calls = requested
        provider.generate_with_tools.side_effect = (
            ([response(calls)] if calls else []) + [response(text=answer)]
        )
        result = api.post("/assistant/ask", json={"question": question, "session_id": session})
        assert result.status_code == 200, result.text
        assert not client.pending
        return result.json()

    ask.api = api
    ask.provider = provider
    return ask


def resolve(name="Jabalia", code="fixture-A", kind="locality"):
    args = {"name": name}
    if kind == "neighborhood":
        args["area_type"] = kind
    return ("resolve_location", args, {
        "status": "resolved", "matches": [{"area_type": kind, "area_code": code}],
    })


def local(code="fixture-A", kind="locality"):
    return ("get_debris_by_area", {"area_type": kind, "area_code": code},
            {"results": [{kind + "_code": code, "debris_tonnes": 0}]})


TOTAL = ("get_debris_statistics", {}, {"total_known_debris_tonnes": 12})
BUILD = ("get_building_damage", {}, {"selected_feature_count": 3})
POP = ("get_population_exposure", {}, {"results": [{"estimated_population": 7}]})
PRIORITY = ("get_priority_ranking", {}, {"results": [{"final_priority_score": 45}]})
RESIDENTIAL = ("get_residential_exposure", {}, {"results": [{"exposed_site_count": 2}]})
HOT = ("get_debris_clusters", {"eps": 150, "min_samples": 3}, {"cluster_count": 2})


@pytest.mark.parametrize("payload", [
    {"spatial_metadata": {"analysis_type": "DebrisStatistics"}},
    {"source": "fixture", "unit": "tonnes", "results": [], "limitations": ["missing"]},
    {"status": "ok", "mean_debris_tonnes": None},
    {"results": [{"locality_code": "fixture-A", "debris_tonnes": None}]},
])
def test_descriptors_are_not_analysis(payload):
    assert not is_analytical_evidence(ToolResult("get_debris_statistics", payload))


@pytest.mark.parametrize("question", ["Show debris hotspots", "اعرض بؤر الركام"])
def test_hotspots_are_one_analysis(chat, question):
    data = chat(question, [HOT])
    assert data["analysis_coverage"]["status"] == "complete"


@pytest.mark.parametrize("steps", [
    [resolve(), TOTAL],
    [resolve(), ("get_features_by_area", {
        "area_type": "locality", "area_code": "fixture-A", "layer_name": "osm_roads_gaza",
    }, {"matched_features": 3})],
])
def test_wrong_scope_or_layer_cannot_ground(chat, steps):
    question = "Show debris in Jabalia" if steps[-1] == TOTAL else "Show damaged buildings in Jabalia"
    data = chat(question, steps)
    assert not data["validation"]["has_evidence"]
    assert data["answer"] != "Synthetic answer"
    assert not data["workspace"] and not data["visualization"]



# The scripts supply fixture observations, not expectations about Gemini's choices.
# Each row defines English, Arabic, tool evidence, and expected coverage.
SCENARIOS = [
    ("Show total debris across Gaza", "اعرض إجمالي الركام في قطاع غزة", [TOTAL], "complete"),
    ("How much debris in Jabalia?", "كم كمية الركام في جباليا؟", [resolve(), local()], "complete"),
    ("Show debris hotspots", "اعرض بؤر الركام", [HOT], "complete"),
    ("Show building damage", "اعرض أضرار المباني", [BUILD], "complete"),
    ("Show damaged roads", "اعرض الطرق المتضررة",
     [("get_road_damage", {}, {"total_road_length_m": 30})], "complete"),
    ("Show damage exposure in residential areas", "اعرض التعرض للضرر في المناطق السكنية",
     [RESIDENTIAL], "complete"),
    ("Estimate population exposure", "احسب تقدير تعرض السكان", [POP], "complete"),
    ("Show reconstruction priorities", "اعرض أولويات إعادة الإعمار", [PRIORITY], "complete"),
    ("Estimate population near debris", "احسب عدد السكان قرب الركام",
     [("get_population_near_debris", {"distance_m": 120}, {"estimated_population": 6})], "undetermined"),
    ("Show facilities near debris clusters", "اعرض المرافق قرب تجمعات الركام",
     [("get_cluster_facility_proximity", {}, {"total_cluster_facility_matches": 0})], "undetermined"),
    ("Show Jabalia boundaries", "اعرض حدود جباليا", [resolve(), (
        "get_area_geometry", local()[1], {"type": "Feature", "bbox": [34, 31, 35, 32]},
    )], "undetermined"),
    ("Compare debris in Jabalia and Rafah", "قارن كمية الركام في جباليا ورفح",
     [resolve(), resolve("Rafah", "fixture-B"), local(), local("fixture-B")], "complete"),
    ("Show total debris and building damage", "اعرض إجمالي الركام وأضرار المباني",
     [TOTAL, BUILD], "complete"),
    ("What does reconstruction mean?", "ما معنى إعادة الإعمار؟", [], "undetermined"),
    ("Show road damage", "اعرض أضرار الطرق", [("get_road_damage", {}, None)], "unavailable"),
    ("Show debris and population exposure", "اعرض كمية الركام وتعرض السكان", [TOTAL, POP], "complete"),
    ("Show priorities and exposure in residential areas", "اعرض الأولويات والتعرض في المناطق السكنية",
     [PRIORITY, RESIDENTIAL], "complete"),
    ("Compare locality priorities", "قارن أولويات التجمعات",
     [("get_locality_priority_comparison", {}, {"results": [{"mean_priority_score": 40}]})], "complete"),
    ("Show schools near debris", "اعرض المدارس قرب الركام",
     [("find_nearby_features", {"target_layer": "critical_facility_points_gaza"},
       {"matched_features": 0})], "undetermined"),
    ("Show debris and damaged buildings", "اعرض الركام والمباني المتضررة",
     [TOTAL, ("get_building_damage", {}, None)], "partial"),
]


@pytest.mark.parametrize("language", ["en", "ar"])
@pytest.mark.parametrize("english,arabic,steps,coverage", SCENARIOS, ids=[r[0] for r in SCENARIOS])
def test_bilingual_flow(chat, language, english, arabic, steps, coverage):
    question = english if language == "en" else arabic
    if language == "ar":
        steps = [resolve("جباليا" if args["name"] == "Jabalia" else "رفح",
                         value["matches"][0]["area_code"])
                 if name == "resolve_location" else (name, args, value)
                 for name, args, value in steps]
    candidates = get_candidate_tools(question)
    expected = [s for s in steps if s[0] not in {"resolve_location", "get_area_geometry"}]
    assert all(name in candidates for name, _, _ in expected)
    data = chat(question, steps)
    assert (data["analysis_coverage"] or {"status": "undetermined"})["status"] == coverage
    if steps:
        contents = chat.provider.generate_with_tools.call_args.args[0]
        parts = [p for turn in contents for p in turn.parts if p.function_response]
        for part, (name, _, payload) in zip(parts, steps, strict=True):
            assert part.function_response.name == name
            body = part.function_response.response
            assert body["is_error"] == (payload is None)
            if payload is not None:
                assert body["result"] == payload
    assert [a["tool_name"] for a in data["analyses"]] == [s[0] for s in expected]
    assert [a["status"] for a in data["analyses"]] == [
        "available" if s[2] is not None else "failed" for s in expected
    ]
    assert data["validation"]["has_evidence"] == (bool(steps) and coverage != "unavailable")
    if coverage in {"unavailable", "partial"}:
        markers = {"unavailable": {"ar": "تعذر", "en": "could not"},
                   "partial": {"ar": "ملاحظة", "en": "only part"}}
        assert markers[coverage][language] in data["answer"]
        assert not data["analyses"][-1]["layers"]
    if not steps or coverage == "unavailable":
        assert data["visualization"] is None and data["workspace"] is None


@pytest.mark.parametrize("arabic", [False, True])
def test_geographic_switch_and_reset(chat, arabic):
    first, same, switch = (("كم كمية الركام في جباليا؟", "وكم عدد السكان هناك؟", "وكمية الركام في رفح؟")
                           if arabic else ("How much debris in Jabalia?", "What is the population there?",
                                           "How much debris in Rafah?"))
    initial = chat(first, [resolve("جباليا" if arabic else "Jabalia"), local()])
    session = initial["session_id"]
    pop = ("get_locality_population", {"locality_code": "fixture-A", "year": 2025},
           {"population": 0, "year": 2025, "data_type": "projection"})
    follow = chat(same, [pop], session)
    assert follow["analyses"][0]["areas"][0]["area_code"] == "fixture-A"
    stale = (ToolCall(local()[0], local()[1]),)
    changed = chat(switch, [resolve("رفح" if arabic else "Rafah", "fixture-B"), local("fixture-B")],
                   session, rejected=stale)
    assert [a["status"] for a in changed["analyses"]] == ["available", "failed"]
    assert changed["analyses"][0]["areas"][0]["area_code"] == "fixture-B"
    assert chat.api.post(f"/assistant/sessions/{session}/reset").is_success
    for sid in (session, None):
        rejected = chat(first, [], sid, rejected=stale)
        assert not rejected["validation"]["has_evidence"]


@pytest.mark.parametrize("resolution", [None, {"status": "ambiguous"}, {"status": "not_found"}])
def test_clarification_blocks_multi_analysis(chat, resolution):
    result = chat("Show debris and population in Gaza", [
        ("resolve_location", {"name": "Gaza"}, resolution)
    ], rejected=(ToolCall(TOTAL[0], {}), ToolCall(POP[0], {})))
    assert result["validation"]["requires_clarification"]
    assert not result["workspace"] and not result["visualization"]


def test_neighborhood_switch_and_invalid_calls(chat):
    sid = chat("Show debris in Jabalia", [resolve(), local()])["session_id"]
    data = chat("Show debris in the neighborhood of Rimal",
                [resolve("Rimal", "fixture-N", "neighborhood"), local("fixture-N", "neighborhood")],
                sid, rejected=(ToolCall("invented", {}), ToolCall(HOT[0], {"eps": -1})))
    assert data["analyses"][0]["areas"][0]["area_type"] == "neighborhood"
    assert [a["status"] for a in data["analyses"]] == ["available", "failed", "failed"]



@pytest.mark.parametrize("first,next_question", [
    ("Show debris in Jabalia", "What about Rafah?"),
    ("كم كمية الركام في جباليا؟", "وماذا عن رفح؟"),
])
def test_new_follow_up_cannot_restate_old_numbers(chat, first, next_question):
    sid = chat(first, [resolve(), local()])["session_id"]
    answer = chat(next_question, [], sid, answer="0 tonnes")
    assert not answer["validation"]["has_evidence"]
    assert answer["answer"] != "0 tonnes"


def test_unrelated_resolution_cannot_substitute_for_analysis(chat):
    result = chat("Show debris in Jabalia", [resolve()])
    assert result["analysis_coverage"]["status"] == "unavailable"
    assert not result["validation"]["has_evidence"]


def test_wide_statistics_and_hotspots_are_independent(chat):
    data = chat("Show total debris and hotspots", [HOT])
    assert data["analysis_coverage"]["missing_requirements"] == ["debris"]


def test_missing_export_is_not_an_empty_page(tmp_path, monkeypatch):
    from rubbleloop.backend import analysis

    monkeypatch.setattr(analysis, "PROJECT_ROOT", tmp_path)
    page = TestClient(main.app).post("/workspace/features", json={
        "layer_name": "residential_population_exposure", "id_field": "osm_id",
        "feature_ids": ["fixture-zone"],
    })
    assert page.status_code == 503


def test_stdio_to_workspace(monkeypatch):
    """Optional processed snapshot. Mock only the model and resolve codes over stdio."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "data"
    files = ["processed/rubble_loop.gpkg", "outputs/supplementary/gaza_localities.gpkg",
             "outputs/supplementary/gaza_neighborhoods.gpkg"]
    if not all((root / name).exists() for name in files):
        pytest.skip("Requires processed vectors and geographic lookup layers")

    provider = Mock()
    resolved = {}
    observed = []

    def generate(contents, tools, **kwargs):
        names = {tool.name for tool in tools}
        assert "get_features_by_area" in names and "health_check" not in names
        parts = [p.function_response for p in contents[-1].parts if p.function_response]
        if not parts:
            return response((ToolCall("resolve_location", {"name": "جباليا"}),))
        if parts[0].name == "resolve_location":
            location = parts[0].response["result"]["matches"][0]
            resolved.update(area_type=location["area_type"], area_code=location["area_code"])
            return response((
                ToolCall("get_features_by_area", {**resolved,
                         "layer_name": "critical_facility_points_gaza", "limit": 2}),
                ToolCall("get_area_geometry", dict(resolved)),
                ToolCall("get_debris_clusters", {"eps": 250.0, "min_samples": 5, "limit": 2}),
            ))
        observed.extend(parts)
        return response(text="Synthetic final response")

    provider.generate_with_tools.side_effect = generate
    service = AssistantService(assistant=RubbleLoopOrchestrator(provider))
    monkeypatch.setattr(assistant, "get_assistant_service", lambda: service)
    api = TestClient(main.app)
    result = api.post("/assistant/ask", json={"question": "Show facilities in Jabalia and debris hotspots"})
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["validation"]["has_evidence"] and len(observed) == 3
    for part in observed:
        assert not part.response["is_error"]
        reduced = part.response["result"]
        assert "geometry" not in reduced
        assert "map_profiles" not in reduced.get("spatial_metadata", {})
    groups = data["workspace"]["groups"]
    assert len(groups) == 2
    for item, group in zip(data["analyses"], groups, strict=True):
        assert item["analysis_id"] == group["analysis_id"]
        instruction, = group["layers"]
        index = instruction["reference_index"]
        profile, = [p for p in item["map_profiles"] if p.get("layer_index") == index]
        ref = item["layers"][index]
        assert ref in data["visualization"]["layers"]
        if ref["layer_name"] == "debris_hotspots":
            assert (ref["eps"], ref["min_samples"]) == (250, 5)
        else:
            assert ref["id_field"] == "fid" and group["areas"]
            area = api.get(group["areas"][0]["endpoint"], params=resolved).json()
            assert area["geometry"]["coordinates"] and len(area["bbox"]) == 4
        page = api.post(instruction["endpoint"], json={**ref, "limit": 1}).json()
        assert page["matched_count"] == len(ref["feature_ids"]) and not page["missing_feature_ids"]
        assert page["crs"] == profile["crs"] == "EPSG:4326"
        assert profile["extent_source"] == "feature_page_bounds"
        feature, = page["features"]
        assert feature["geometry"]["type"] in profile["geometry_types"]
        assert all(a["field"] in feature["properties"] for a in profile["attributes"])
        if page["truncated"]:
            more = api.post(instruction["endpoint"], json={**ref, "offset": page["next_offset"]}).json()
            assert more["features"][0]["id"] != feature["id"]



@pytest.mark.parametrize("payload", [
    {"results": "unavailable"}, {"results": [{"debris_tonnes": "unknown"}]},
    {"total_known_debris_tonnes": "not measured"}, {"results": 42},
])
def test_malformed_measurements_do_not_ground(payload):
    assert not is_analytical_evidence(ToolResult("get_debris_statistics", payload))


def test_foreign_area_row_is_not_local_evidence(chat):
    name, args, _ = local()
    data = chat("Show debris in Jabalia", [resolve(), (name, args, local("fixture-B")[2])])
    assert not data["validation"]["has_evidence"]
    assert not data["workspace"]


def test_single_resolution_cannot_supply_a_new_measurement(chat):
    sid = chat("Show debris in Jabalia", [resolve(), local()])["session_id"]
    data = chat("What about Rafah?", [resolve("Rafah", "fixture-B")], sid, answer="0 tonnes")
    assert not data["validation"]["has_evidence"]
    assert data["answer"] != "0 tonnes"



@pytest.mark.parametrize("question", [
    "Compare debris and population in both Jabalia and Rafah",
    "قارن كمية الركام وعدد السكان في كل من جباليا ورفح",
])
def test_both_areas_need_both_measurements(chat, question):
    projections = [("get_locality_population", {"locality_code": code}, {"population": 0})
                   for code in ("fixture-A", "fixture-B")]
    steps = [resolve(), resolve("Rafah", "fixture-B"), local(), local("fixture-B"), projections[0]]
    partial = chat(question, steps)
    assert partial["analysis_coverage"]["status"] == "partial"
    assert partial["analysis_coverage"]["missing_requirements"] == ["population:locality:fixture-B"]
    complete = chat(question, steps + [projections[1]])
    assert complete["analysis_coverage"]["status"] == "complete"


def test_stdio_client_propagates_server_validation_error():
    import asyncio

    async def exercise():
        client = RubbleLoopMCPClient()
        async with client.connect() as session:
            assert len(await client.list_tools(session)) == 19
            with pytest.raises(MCPToolError):
                await client.call_tool(session, "get_debris_clusters", {"eps": -1})
            assert (await client.call_tool(session, "health_check"))["status"] == "ok"

    asyncio.run(exercise())


def test_same_cluster_id_distinct_parameters_through_orchestration(chat):
    from rubbleloop.mcp_server.schemas import DebrisClustersOutput
    from rubbleloop.mcp_server.spatial_output import spatial_result

    steps = []
    for eps, samples in [(175.5, 3), (240.0, 4)]:
        params = dict(eps=eps, min_samples=samples)
        result = spatial_result(DebrisClustersOutput, dict(
            **params, source="synthetic", algorithm="DBSCAN", crs="EPSG:32636",
            total_cells=5, cluster_count=1, noise_cells=0, returned_clusters=1,
            unit="metric tonnes", limitations=["Synthetic snapshot"],
            clusters=[dict(cluster_id=0, cell_count=5, known_debris_cells=5,
                           missing_debris_cells=0, total_known_debris_tonnes=0,
                           mean_debris_tonnes=0)],
        ))
        steps.append(("get_debris_clusters", params, result.model_dump(mode="json")))
    data = chat("Compare debris hotspots at two distances", steps)
    assert len(data["analyses"]) == len(data["workspace"]["groups"]) == 2
    for i, (item, group) in enumerate(zip(data["analyses"], data["workspace"]["groups"], strict=True)):
        assert item["analysis_id"] == group["analysis_id"]
        instruction, = group["layers"]
        assert instruction["status"] == "ready"
        ref = item["layers"][instruction["reference_index"]]
        assert ref["feature_ids"] == ["0"]
        assert {k: ref[k] for k in ("eps", "min_samples")} == steps[i][1]
        assert data["visualization"]["layers"][i] == ref
        assert data["visualization"]["map_profiles"][i]["layer_index"] == i
        assert item["map_profiles"][0]["layer_index"] == 0



def test_history_eviction_retains_scope_but_not_old_evidence(chat):
    sid = chat("Show debris in Jabalia", [resolve(), local()])["session_id"]
    repeat = chat("Repeat the previous result", [], sid)
    assert repeat["validation"]["has_evidence"] and not repeat["analyses"]
    chat("Thank you", [], sid)
    expired = chat("Repeat the previous result", [], sid)
    assert not expired["validation"]["has_evidence"]
    fresh = chat("Show debris there", [local()], sid)
    assert fresh["analyses"][0]["areas"][0]["area_code"] == "fixture-A"


def test_missing_measurement_leaves_other_analysis_available(chat):
    missing = ("get_debris_statistics", {}, {
        "mean_debris_tonnes": None, "source": "UNEP July 2025", "unit": "metric tonnes",
        "spatial_metadata": {"analysis_type": "DebrisStatistics"},
    })
    data = chat("Show debris and building damage", [missing, BUILD])
    assert data["analysis_coverage"]["status"] == "partial"
    failed, available = data["analyses"]
    assert failed["status"] == "unavailable" and not failed.get("map_profiles")
    assert available["status"] == "available"


@pytest.mark.parametrize("question", ["Show total debris across Gaza", "اعرض إجمالي الركام في قطاع غزة"])
def test_explicit_strip_scope_survives_supporting_resolution(chat, question):
    result = chat(question, [resolve("Gaza", "fixture-support", "governorate"), TOTAL])
    assert result["validation"]["has_evidence"]
    assert result["analysis_coverage"]["status"] == "complete"


def test_numeric_metadata_is_not_a_measurement():
    payload = {"metadata": {"version": 1}, "results": [], "truncated": False}
    assert not is_analytical_evidence(ToolResult("get_debris_statistics", payload))


def test_new_locality_follow_up_cannot_use_global_total(chat):
    sid = chat("Show debris in Jabalia", [resolve(), local()])["session_id"]
    result = chat("What about Rafah?", [resolve("Rafah", "fixture-B"), TOTAL], sid)
    assert not result["validation"]["has_evidence"]
    assert not result["workspace"]


def ranking_area(kind, code):
    return dict(area_type=kind, area_code=code, name_en=code, name_ar=None,
                governorate_code=None, governorate_name=None)


def ranking_inputs():
    parent = ranking_area("locality", "city-1")
    member = ranking_area("neighborhood", "inside-1")
    relationship = {
        "selected_area": parent, "related_area_type": "neighborhood",
        "relationship_type": "spatial_intersection", "total_relationships": 1,
        "dominant_relationships": 1,
        "results": [{
            "related_area": member, "locality_code": "city-1", "neighborhood_code": "inside-1",
            "intersection_m2": 1.0, "neighborhood_area_m2": 2.0,
            "neighborhood_share_pct": 50.0, "is_dominant": True,
        }],
        "limitations": [],
    }
    full = {
        "area_type": "neighborhood", "area_code": None, "unit": "metric tonnes",
        "source": "Synthetic", "method": "Synthetic", "total_available_areas": 2,
        "returned_areas": 2, "limitations": [],
        "results": [
            dict(neighborhood_code=code, Neighbourh=code, area_km2=1.0, debris_tonnes=tonnes,
                 intersecting_debris_cells=1, debris_intersection_area_m2=1.0,
                 debris_tonnes_per_km2=tonnes)
            for code, tonnes in [("outside-1", 900.0), ("inside-1", 10.0)]
        ],
    }
    return relationship, full


@pytest.mark.parametrize("question", [
    "Which neighborhood has the most debris in Gaza City?",
    "وين اكتر منطقة فيها ركام بمدينة غزة؟",
])
def test_city_ranking_scopes_results_before_limit_and_matches_delivery(chat, question):
    rel, full = ranking_inputs()
    from rubbleloop.llm.geographic_guard import enforce_resolution_scope
    args = enforce_resolution_scope(question, ToolCall("resolve_location", {"name": "Gaza"})).arguments
    lookup = ("resolve_location", args, {
        "status": "resolved", "matches": [ranking_area("locality", "city-1")],
    })
    relation = ("get_area_relationships", {"area_type": "locality", "area_code": "city-1"}, rel)
    requested = (*[ToolCall(name, args) for name, args, _ in (lookup, relation)],
                 ToolCall("get_debris_by_area", {"area_type": "neighborhood", "limit": 1}))
    result = chat(question, [lookup, relation, (
        "get_debris_by_area", {"area_type": "neighborhood", "limit": 193}, full,
    )], requested=requested, answer="The neighborhood estimate is 10 metric tonnes.")
    assert result["validation"]["has_evidence"], result
    if result["analysis_coverage"]:
        assert result["analysis_coverage"]["status"] == "complete"
    areas = result["analyses"][0]["areas"]
    assert [(area["area_type"], area["area_code"]) for area in areas] == [
        ("locality", "city-1"), ("neighborhood", "inside-1"),
    ]
    assert [i["reference_index"] for i in result["workspace"]["groups"][0]["areas"]] == [0, 1]
    assert "outside-1" not in str(chat.provider.generate_with_tools.call_args.args[0])

    # Follow-up needs no new resolve or prompted relationship lookup.
    follow = chat("What about the top two?", [
        relation, ("get_debris_by_area", {"area_type": "neighborhood", "limit": 193}, full),
    ], session=result["session_id"], requested=(
        ToolCall("get_debris_by_area", {"area_type": "neighborhood", "limit": 2}),
    ), answer="The neighborhood estimate is 10 metric tonnes.")
    assert follow["analyses"][0]["areas"] == areas


@pytest.mark.parametrize("question", ["Rank debris neighborhoods across Gaza",
                                      "رتّب أحياء الركام على مستوى قطاع غزة"])
def test_strip_ranking_keeps_global_scope_with_prior_locality(chat, question):
    sid = chat("Show debris in Jabalia", [resolve(), local()])["session_id"]
    _, full = ranking_inputs()
    result = chat(question, [("get_debris_by_area", {"area_type": "neighborhood"}, full)], sid)
    assert result["validation"]["has_evidence"]


def test_locality_ranking_with_failed_relationships_never_calls_global_tool(chat):
    relation_args = {"area_type": "locality", "area_code": "fixture-A"}
    result = chat("Which neighborhood in this locality has the most debris?", [
        resolve(), ("get_area_relationships", relation_args, None),
    ], requested=(
        ToolCall("resolve_location", {"name": "Jabalia", "area_type": "locality"}),
        ToolCall("get_debris_by_area", {"area_type": "neighborhood", "limit": 1}),
    ))
    assert result["analyses"][0]["status"] == "failed"
    assert not result["workspace"]
