"""Compact overview statistics from existing analyses and layer metadata."""

import logging
from pathlib import Path

from fastapi import HTTPException
from rubbleloop.backend import analysis
from rubbleloop.backend.workspace_schemas import (
    OverviewMetric, OverviewResponse, OverviewSection,
)
from rubbleloop.data_access.spatial import get_vector_info
from rubbleloop.backend.workspace_sources import OVERVIEW_SOURCES

PROJECT_ROOT = Path(__file__).resolve().parents[3]
logger = logging.getLogger(__name__)


def _metric(key, label, value, unit):
    return OverviewMetric(key=key, label=label, value=value, unit=unit)


def _debris():
    result = analysis.get_debris_statistics()
    return [
        _metric("total_cells", "Debris grid cells", result["total_cells"], "cells"),
        _metric("known_cells", "Cells with known estimates", result["known_cells"], "cells"),
        _metric("missing_cells", "Cells with unknown estimates", result["missing_cells"], "cells"),
        _metric("total_known_debris_tonnes", "Estimated known debris",
                result["total_known_debris_tonnes"] if result["known_cells"] else None,
                "metric tonnes"),
    ]


def _buildings():
    result = analysis.get_building_damage_statistics()
    return [
        _metric("total_buildings", "Assessed UNOSAT building sites", result["total_buildings"], "sites"),
        *[
            _metric(
                "damage_class_" + str(item["damage_class"]),
                item["damage_label"],
                item["building_count"],
                "sites",
            )
            for item in result["damage_class_distribution"]
        ],
    ]


def _population():
    result = analysis.get_population_exposure()
    return [
        _metric("total_residential_zones", "Analyzed residential zones",
                result["total_residential_zones"], "zones"),
        _metric("total_estimated_population", "Estimated population within mapped residential zones",
                result["total_estimated_population"], "estimated people"),
    ]


def _count(layer_name, key, label, unit):
    # Read native metadata, not the complete geometry layer for a count.
    result = get_vector_info(PROJECT_ROOT, layer_name)
    count = result["feature_count"]
    if type(count) is not int or count < 0:
        raise ValueError("Feature count is unavailable.")
    return [_metric(key, label, count, unit)]


def _section(key, producer):
    try:
        return OverviewSection(key=key, status="available", metrics=producer())
    except FileNotFoundError:
        return OverviewSection(
            key=key, status="unavailable", message="Required dataset is unavailable."
        )
    except HTTPException as exc:
        if exc.status_code == 503:
            return OverviewSection(
                key=key, status="unavailable", message="Required dataset is unavailable."
            )
        logger.warning("Overview analysis %s returned HTTP %s", key, exc.status_code)
    except Exception:
        logger.exception("Overview section failed: %s", key)
    return OverviewSection(
        key=key, status="failed", message="Unable to compute this overview section."
    )


def build_overview():
    """Isolate missing or failed sections; never report unknown data as zero."""

    producers = {
        "debris": _debris,
        "building_damage": _buildings,
        "road_damage": lambda: _count(
            "unosat_roads_gaza", "assessed_road_segments", "Assessed road segments", "segments"
        ),
        "residential": lambda: _count(
            "residential_areas_gaza", "mapped_residential_areas", "Mapped residential areas", "areas"
        ),
        "population_exposure": _population,
        "facility_points": lambda: _count(
            "critical_facility_points_gaza", "facility_point_features", "Mapped facility point representations", "features"
        ),
        "facility_polygons": lambda: _count(
            "critical_facility_polygons_gaza", "facility_polygon_features", "Mapped facility polygon representations", "features"
        ),
    }
    sections = []
    for key, producer in producers.items():
        section = _section(key, producer)
        sections.append(section.model_copy(update={"source_ids": list(OVERVIEW_SOURCES[key])}))
    return OverviewResponse(sections=sections)
