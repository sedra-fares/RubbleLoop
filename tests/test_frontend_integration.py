"""Exercise the integration checker through the shared HTTP client with synthetic JSON."""

import io
import json
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

from frontend import api_client, hotspots_view
from frontend.api_client import APIClient
from scripts import check_integration as smoke


POLYGON = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


def feature(identifier, **properties):
    return {"type": "Feature", "id": str(identifier), "geometry": POLYGON,
            "properties": properties}


def collection(features, count=None, truncated=False):
    return {"type": "FeatureCollection", "features": features,
            "feature_count": len(features), "matched_count": len(features) if count is None else count,
            "truncated": truncated}


@pytest.fixture
def synthetic_api(monkeypatch):
    weights = {"building_damage": 40, "debris": 30, "population_exposure": 20,
               "critical_facilities_proximity": 10}
    debris = [feature(10), feature(20)]
    responses = {
        "/health": {"status": "ok"},
        "/": {"name": "RubbleLoop API", "version": "0.1.0"},
        "/layers": dict.fromkeys(smoke.REQUIRED_LAYERS, True),
        "/layers/gaza_boundary/features": collection([feature(1)]),
        "/areas/governorates": [{"governorate_code": "g"}],
        "/areas/localities": [{"locality_code": "l", "governorate_code": "g"}],
        "/areas/neighborhoods": [],
        "/areas/geometry": {"type": "Feature", "geometry": POLYGON, "bbox": [0, 0, 1, 1],
                            "properties": {"area_code": "g"}},
        "/layers/unosat_buildings_gaza/features": collection([feature(2)]),
        "/layers/unosat_roads_gaza/features": collection([feature(3)]),
        "/layers/residential_areas_gaza/features": collection([feature(4, osm_id="5")]),
        "/analysis/debris": {"total_cells": 2, "known_cells": 1, "missing_cells": 1,
                             "positive_cells": 1, "zero_cells": 0, "total_known_debris_tonnes": 123.5},
        "/analysis/building-damage": {"total_buildings": 1, "damage_class_distribution": [{"count": 1}]},
        "/analysis/residential-exposure": {"total_residential_areas": 1, "residential_areas_with_exposure": 1},
        "/analysis/population-exposure": {"total_residential_zones": 1, "total_estimated_population": 10,
                                          "all_touched_total_estimated_population": 12},
        "/analysis/hotspots": {"algorithm": "DBSCAN", "eps": 250, "min_samples": 5, "crs": "EPSG:32636",
                               "total_cells": 2, "cluster_count": 1, "noise_cells": 1,
                               "clusters": [{"cluster_id": 0, "cell_count": 1}],
                               "assignments": [{"source_id": 10, "cluster_id": 0, "debris_tonnes": 123.5},
                                               {"source_id": 20, "cluster_id": -1, "debris_tonnes": None}]},
        "/analysis/priority": {"summary": {"total_residential_areas": 1, "average_priority_score": 50,
                                           "score_scale": {"minimum": 0, "maximum": 100}, "weights": weights},
                               "priority_by_residential_area": [{"osm_id": 5, "priority_rank": 1,
                                   "final_priority_score": 50, "building_damage_score": 50, "debris_score": 50,
                                   "population_exposure_score": 50, "critical_facilities_proximity_score": 50}]},
        "/assistant/health": {"status": "ready", "ready": True},
    }
    calls = []
    monkeypatch.setattr(hotspots_view, "PAGE_SIZE", 1)

    def fake_urlopen(request, timeout):
        assert request.get_method() == "GET"
        parsed = urlsplit(request.full_url)
        query = parse_qs(parsed.query)
        calls.append((parsed.path, query))
        if parsed.path == hotspots_view.DEBRIS_PATH:
            limit = int(query["limit"][0])
            if limit == 0:
                raise HTTPError(request.full_url, 422, "Invalid limit", {}, io.BytesIO(b'{}'))
            offset = int(query.get("offset", [0])[0])
            payload = collection(debris[offset:offset + limit], len(debris), offset + limit < len(debris))
        else:
            payload = responses[parsed.path]
        return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(api_client, "urlopen", fake_urlopen)
    return responses, calls


def test_integration_all_modules(synthetic_api):
    _, calls = synthetic_api
    messages = []
    assert smoke.run_checks(APIClient("http://localhost:8000"), messages.append) == 0
    assert len([message for message in messages if message.startswith("PASS")]) == 6
    assert (hotspots_view.DEBRIS_PATH, {"limit": ["1"], "offset": ["1"]}) in calls
    assert ("/areas/localities", {"governorate_code": ["g"]}) in calls
    assert not any(path == "/assistant/ask" for path, _ in calls)


def test_integration_detects_inconsistent_statistics(synthetic_api):
    responses, _ = synthetic_api
    responses["/analysis/debris"]["missing_cells"] = 2
    with pytest.raises(ValueError, match="Inconsistent debris statistics"):
        smoke.run_checks(APIClient("http://localhost:8000"), lambda _: None)


def test_integration_detects_geometry_mismatch(synthetic_api):
    responses, _ = synthetic_api
    responses["/analysis/hotspots"]["assignments"][0]["source_id"] = 999
    with pytest.raises(ValueError, match="do not match"):
        smoke.run_checks(APIClient("http://localhost:8000"), lambda _: None)


def test_integration_assistant_unavailable(synthetic_api):
    responses, _ = synthetic_api
    responses["/assistant/health"] = {"ready": False, "status": "unavailable"}
    messages = []
    assert smoke.run_checks(APIClient("http://localhost:8000"), messages.append) == 2
    assert any(message.startswith("WARN AI Assistant") for message in messages)


def test_integration_missing_layer(synthetic_api):
    responses, _ = synthetic_api
    responses["/layers"]["unep_debris_gaza"] = False
    with pytest.raises(ValueError, match="Unavailable vector layers"):
        smoke.run_checks(APIClient("http://localhost:8000"), lambda _: None)
