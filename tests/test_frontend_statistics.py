"""Tests for the frontend spatial statistics dashboard."""

from unittest.mock import Mock

import pytest

from frontend.api_client import APIError

from frontend.statistics_view import (
    STATISTICS_ENDPOINTS,
    REQUIRED_FIELDS,
    area_label,
    format_number,
    load_statistics,
)


@pytest.mark.parametrize(
    "section,endpoint",
    list(STATISTICS_ENDPOINTS.items()),
)
def test_statistics_endpoints(section, endpoint):
    client = Mock()

    payload = {
        field: None
        for field in REQUIRED_FIELDS[section]
    }

    client.get.return_value = payload

    assert load_statistics(client, section) == payload

    client.get.assert_called_once_with(endpoint)


@pytest.mark.parametrize(
    "section",
    list(STATISTICS_ENDPOINTS),
)
def test_missing_statistics_fields(section):
    client = Mock()
    client.get.return_value = {}

    with pytest.raises(
        ValueError,
        match="Missing statistics fields",
    ):
        load_statistics(client, section)


@pytest.mark.parametrize(
    "payload",
    [None, [], "invalid", 123],
)
def test_invalid_statistics_response(payload):
    client = Mock()
    client.get.return_value = payload

    with pytest.raises(
        ValueError,
        match="Unexpected statistics response format",
    ):
        load_statistics(client, "Debris Statistics")


def test_statistics_api_error():
    client = Mock()

    client.get.side_effect = APIError(
        "Dataset unavailable",
        status_code=503,
    )

    with pytest.raises(APIError) as exc:
        load_statistics(client, "Population Exposure")

    assert exc.value.status_code == 503


@pytest.mark.parametrize(
    "value,decimals,expected",
    [
        (1000, 0, "1,000"),
        (54720544.34, 0, "54,720,544"),
        (1234.567, 2, "1,234.57"),
        (0, 0, "0"),
        (None, 0, "N/A"),
    ],
)
def test_format_number(value, decimals, expected):
    assert format_number(value, decimals) == expected


@pytest.mark.parametrize(
    "name,expected",
    [
        ("Residential Area A", "Residential Area A (123)"),
        ("", "OSM 123"),
        (None, "OSM 123"),
        ("   ", "OSM 123"),
    ],
)
def test_area_label(name, expected):
    assert area_label(
        {
            "name": name,
            "osm_id": "123",
        }
    ) == expected
    


def test_damage_class_label():
    from frontend.statistics_view import damage_class_label

    assert damage_class_label(1) == "Destroyed"
    assert damage_class_label("2") == "Severely Damaged"
    assert damage_class_label("3") == "Moderately Damaged"
    assert damage_class_label("4") == "Possible Damage"
    assert damage_class_label("6") == "No Visible Damage"
    assert damage_class_label("11") == (
        "Possible Damage from Adjacent Impact or Debris"
    )
    assert damage_class_label("99") == "Unclassified (99)"


def test_statistics_chart_fixed_axes(monkeypatch):
    from frontend import statistics_view

    captured = {}

    def capture_chart(data, spec, **kwargs):
        captured["spec"] = spec

    monkeypatch.setattr(
        statistics_view.st,
        "vega_lite_chart",
        capture_chart,
    )

    statistics_view.show_chart(
        [
            {"Category": "A", "Records": 100},
            {"Category": "B", "Records": 50},
        ],
        "Category",
        "Records",
    )

    spec = captured["spec"]

    assert spec["encoding"]["y"]["scale"]["zero"] is True
    assert spec["encoding"]["x"]["sort"] == ["A", "B"]
    assert "params" not in spec
    assert "selection" not in spec


def test_residential_chart_order(monkeypatch):
    from frontend import statistics_view

    captured = {}

    def capture_chart(data, spec, **kwargs):
        captured["spec"] = spec

    monkeypatch.setattr(
        statistics_view.st,
        "vega_lite_chart",
        capture_chart,
    )

    statistics_view.show_chart(
        [
            {"Residential Area": "OSM 200", "Exposed Sites": 80},
            {"Residential Area": "OSM 100", "Exposed Sites": 40},
        ],
        "Residential Area",
        "Exposed Sites",
    )

    encoding = captured["spec"]["encoding"]

    assert encoding["x"]["scale"]["zero"] is True
    assert encoding["y"]["sort"] == ["OSM 200", "OSM 100"]