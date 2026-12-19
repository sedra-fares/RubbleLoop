"""Opt-in, bounded live Gemini checks. Never emit answers, secrets or exceptions."""

import argparse
import logging
import sys


def run():
    from fastapi.testclient import TestClient
    from rubbleloop.backend.assistant import get_assistant_service
    from rubbleloop.backend.main import app
    from rubbleloop.llm.config import load_llm_config
    from rubbleloop.mcp_server.geographic_tools import resolve_location

    try:
        load_llm_config()
    except ValueError:
        print("NOT RUN: missing or invalid Gemini configuration")
        return 2

    jabalia, beit = [
        resolve_location(name, "locality").matches[0].area_code
        for name in ("Jabalia", "Beit Lahiya")
    ]
    expected_areas = {
        "locality": {jabalia}, "follow-up": {jabalia},
        "switch": {beit}, "comparison": {jabalia, beit},
    }
    cases = [
        ("locality", "Show debris tonnes in the locality of Jabalia.", {"get_debris_by_area"}),
        ("follow-up", "What is the projected 2025 population there?", {"get_locality_population"}),
        ("arabic", "اعرض بؤر الركام في قطاع غزة", {"get_debris_clusters"}),
        ("multiple", "Show total debris and building damage across Gaza.",
         {"get_debris_statistics", "get_building_damage"}),
        ("switch", "What about the projected 2025 population in the locality of Beit Lahiya?",
         {"get_locality_population"}),
        ("comparison", "Compare debris tonnes in the two localities Jabalia and Beit Lahiya.",
         {"get_debris_by_area"}),
        ("ambiguous", "Show debris in Rafah.", set()),
    ]
    passed = True
    session = None
    locality = None
    with TestClient(app, raise_server_exceptions=False) as client:
        for label, question, requested in cases:
            body = {"question": question}
            if label in {"follow-up", "switch"}:
                if not locality:
                    print(label, "NOT RUN: no verified locality")
                    passed = False
                    continue
                body["session_id"] = session
            response = client.post("/assistant/ask", json=body)
            if response.status_code != 200:
                print(label, "FAIL HTTP", response.status_code)
                return 1
            data = response.json()
            turn = get_assistant_service().session_manager.get_session(data["session_id"]).context.latest_turn
            calls = [c.name for c in turn.tool_calls]
            validation = data["validation"]
            results = {a["analysis_id"]: a for a in data["analyses"]
                       if a["status"] == "available"}
            names = {a["tool_name"] for a in results.values()}
            ok = (validation["is_valid"] and validation["has_evidence"]
                  and not validation["requires_clarification"] and requested <= names
                  and bool(data["answer"] and data["visualization"] and data["workspace"]))
            coverage = (data.get("analysis_coverage") or {}).get("status")
            print(label, "calls", calls, "coverage", coverage,
                  "evidence", validation["has_evidence"], "clarify", validation["requires_clarification"])
            if label == "ambiguous":
                ok = (validation["is_valid"] and validation["requires_clarification"]
                      and not validation["has_evidence"] and not results
                      and not data["workspace"] and not data["visualization"]
                      and any(r.name == "resolve_location" and r.result.get("status") == "ambiguous"
                              for r in turn.tool_results))
                print(label, "PASS" if ok else "FAIL", flush=True)
                passed = passed and ok
                continue
            if label in {"multiple", "comparison"}:
                ok = ok and coverage == "complete"
            areas = set()
            delivered = 0
            for group in (data.get("workspace") or {}).get("groups", []):
                source = results.get(group["analysis_id"], data["visualization"])
                for kind in ("areas", "layers"):
                    for instruction in group[kind]:
                        if instruction["status"] != "ready":
                            ok = False
                            continue
                        ref = source[kind][instruction["reference_index"]]
                        if kind == "areas":
                            params = {k: ref[k] for k in ("area_type", "area_code")}
                            if params["area_type"] == "locality":
                                areas.add(params["area_code"])
                            if label == "locality" and params["area_type"] == "locality":
                                locality = params
                                session = data["session_id"]
                            if label == "follow-up":
                                ok = ok and params == locality
                            page = client.get("/areas/geometry", params=params)
                            ok = ok and page.is_success and bool(page.json()["geometry"])
                        else:
                            page = client.post("/workspace/features", json={**ref, "limit": 2})
                            ok = (ok and page.is_success and page.json()["feature_count"] > 0
                                  and not page.json()["missing_feature_ids"])
                        delivered += 1
            if label != "multiple":
                ok = ok and delivered > 0 and bool(data["visualization"]["map_profiles"])
            if label in expected_areas:
                print(label, "correct scope", areas == expected_areas[label])
                ok = ok and areas == expected_areas[label]
            print(label, "PASS" if ok else "FAIL", sorted(names), coverage, delivered, flush=True)
            passed = passed and ok
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        sys.exit(run())
    except Exception as error:
        print("FAIL", type(error).__name__)
        sys.exit(1)
