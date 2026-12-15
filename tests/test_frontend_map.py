"""Tests for frontend spatial map helpers."""

import folium
import pytest

from frontend.map_view import (
    UNKNOWN_COLOR,
    add_spatial_layer,
    area_label,
    damage_category,
    debris_color,
    feature_color,
    feature_query,
    prepare_features,
    BUILDING_DAMAGE,
)


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, UNKNOWN_COLOR),
        (float("nan"), UNKNOWN_COLOR),
        (float("inf"), UNKNOWN_COLOR),
        (-1, UNKNOWN_COLOR),
        ("invalid", UNKNOWN_COLOR),
        (0, "#f1f5f9"),
        (500, "#fde68a"),
        (1000, "#f59e0b"),
        (10000, "#ea580c"),
        (50000, "#991b1b"),
    ],
)
def test_debris_color(value, expected):
    assert debris_color(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        (1, "Destroyed"),
        (2, "Severely Damaged"),
        (3, "Moderately Damaged"),
        (4, "Possible Damage"),
        (6, "No Visible Damage"),
        (11, "Possible Adjacent Impact"),
        (None, "Unknown"),
        (999, "Unknown"),
    ],
)
def test_building_damage_categories(value, expected):
    label, _ = damage_category(value, BUILDING_DAMAGE)

    assert label == expected


def test_building_damage_color():
    assert feature_color(
        "unosat_buildings_gaza",
        {"Main_Damage_Site_Class_13": 1},
    ) == "#991b1b"


def test_road_damage_color():
    assert feature_color(
        "unosat_roads_gaza",
        {"Classification3": 5},
    ) == "#16a34a"


def test_missing_road_class():
    assert feature_color(
        "unosat_roads_gaza",
        {"Classification3": None},
    ) == UNKNOWN_COLOR


def test_bbox_query():
    result = feature_query(
        500,
        [34.2, 31.2, 34.6, 31.6],
    )

    assert result == {
        "limit": 500,
        "bbox": "34.2,31.2,34.6,31.6",
    }


@pytest.mark.parametrize(
    "area_type, area_code",
    [
        ("governorate", "2455"),
        ("locality", "24552681"),
        ("neighborhood", "25501190"),
    ],
)
def test_geographic_query(area_type, area_code):
    result = feature_query(
        1000,
        [34.2, 31.2, 34.6, 31.6],
        area_type,
        area_code,
    )

    assert result == {
        "limit": 1000,
        "area_type": area_type,
        "area_code": area_code,
    }

    assert "bbox" not in result


def test_incomplete_geographic_query():
    with pytest.raises(ValueError):
        feature_query(
            500,
            [34.2, 31.2, 34.6, 31.6],
            "locality",
        )


def test_bilingual_area_label():
    assert area_label(
        {
            "name_en": "North Gaza",
            "name_ar": "شمال غزة",
            "governorate_code": "2455",
        }
    ) == "North Gaza — شمال غزة"


def test_neighborhood_label():
    assert area_label(
        {
            "name": "Test Neighborhood",
            "neighborhood_code": "2001",
        }
    ) == "Test Neighborhood"


@pytest.fixture
def sample_features():
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [34.4, 31.5],
                },
                "properties": {
                    "debris_0725": 1500,
                    "unused_attribute": "unused",
                },
            }
        ],
    }


def test_prepare_features(sample_features):
    result = prepare_features(
        "unep_debris_gaza",
        sample_features,
    )

    properties = result["features"][0]["properties"]

    assert properties["color"] == "#f59e0b"

    assert "1,500.00 tonnes" in properties["description"]

    assert "unused_attribute" not in properties


def test_empty_features():
    result = prepare_features(
        "unep_debris_gaza",
        {"features": []},
    )

    assert result["features"] == []


def test_missing_geometry():
    result = prepare_features(
        "unep_debris_gaza",
        {
            "features": [
                {
                    "geometry": None,
                    "properties": {},
                }
            ]
        },
    )

    assert result["features"] == []


def test_add_spatial_layer(sample_features):
    map_object = folium.Map()

    result = add_spatial_layer(
        map_object,
        "unep_debris_gaza",
        "Debris Estimates",
        sample_features,
    )

    assert result is True

    folium.LayerControl().add_to(map_object)

    html = map_object.get_root().render()

    assert "Debris Estimates" in html
    assert "1,500.00 tonnes" in html


def test_add_empty_spatial_layer():
    assert add_spatial_layer(
        folium.Map(),
        "unep_debris_gaza",
        "Debris Estimates",
        {"features": []},
    ) is False
