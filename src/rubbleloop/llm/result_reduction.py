
"""Reduce MCP tool results for LLM consumption."""

from copy import deepcopy
from typing import Any

from rubbleloop.llm.provider import ToolResult


DEFAULT_MAX_RECORDS = 20

GEOMETRY_FIELDS = frozenset({
    "geometry",
    "coordinates",
    "geometry_wkt",
    "geometry_wkb",
})

FEATURE_ATTRIBUTE_FIELDS = frozenset({
    # General identifiers
    "name",
    "name_en",
    "name_ar",
    "name:en",
    "name:ar",
    "osm_id",
    "source_fid",
    "locality_code",
    "governorate_code",
    "area_code",

    # OSM feature classifications
    "amenity",
    "building",
    "highway",

    # General damage attributes
    "damage",
    "damage_class",
    "damage_code",

    # UNOSAT identifiers
    "OBJECTID",
    "SiteID",

    # Latest observation in the supplied building dataset
    "SensorDate_13",
    "ConfidenceID_13",
    "Main_Damage_Site_Class_13",
    "Damage_Status_13",
    "Grouped_Damage_Classes",

    # Geographic attributes
    "Territory",
    "Governorate",
    "Municipality",
    "Neighborhood",

    # Validation metadata
    "FieldValidation",
    "EventCode",
})

def _remove_geometry(value: Any) -> Any:
    """Recursively remove spatial geometry payloads."""

    if isinstance(value, dict):
        return {
            key: _remove_geometry(item)
            for key, item in value.items()
            if key not in GEOMETRY_FIELDS
        }

    if isinstance(value, list):
        return [
            _remove_geometry(item)
            for item in value
        ]

    return value


def _reduce_feature_record(
    record: dict[str, Any],
) -> dict[str, Any]:
    """Keep selected attributes from feature records."""

    reduced = {}

    for key, value in record.items():
        if key == "attributes" and isinstance(value, dict):
            reduced[key] = {
                attribute: item
                for attribute, item in value.items()
                if attribute in FEATURE_ATTRIBUTE_FIELDS
            }

            if len(reduced[key]) < len(value):
                reduced["attributes_reduced"] = True

        else:
            reduced[key] = value

    return reduced


def reduce_tool_result(
    tool_result: ToolResult,
    max_records: int = DEFAULT_MAX_RECORDS,
) -> ToolResult:
    """Create a reduced copy for language-model consumption."""

    if type(max_records) is not int or max_records < 1:
        raise ValueError(
            "max_records must be a positive integer."
        )

    payload = deepcopy(tool_result.result)
    # Display hints are consumed from the original result by the assistant service.
    if isinstance(payload, dict) and isinstance(payload.get("spatial_metadata"), dict):
        metadata = payload["spatial_metadata"]
        metadata.pop("map_profiles", None)

    if tool_result.is_error:
        return ToolResult(
            name=tool_result.name,
            result=payload,
            call_id=tool_result.call_id,
            is_error=True,
        )

    reduction_notes = []

    if isinstance(payload, dict):
        metadata = payload.get("spatial_metadata")
        references = metadata.get("feature_refs") if isinstance(metadata, dict) else None
        if isinstance(references, list):
            for reference in references:
                ids = reference.get("feature_ids") if isinstance(reference, dict) else None
                if isinstance(ids, list) and len(ids) > max_records:
                    reference["feature_ids"] = ids[:max_records]
                    reduction_notes.append(
                        f"Only {max_records} of {len(ids)} spatial feature "
                        "identifiers are included in the LLM view."
                    )

    without_geometry = _remove_geometry(payload)

    if without_geometry != payload:
        reduction_notes.append(
            "Geometry payloads were omitted from the LLM view."
        )

    payload = without_geometry

    if tool_result.name == "get_features_by_area":
        records = payload.get("results")

        if isinstance(records, list):
            payload["results"] = [
                _reduce_feature_record(record)
                if isinstance(record, dict)
                else record
                for record in records
            ]

            reduction_notes.append(
                "Feature attributes were reduced for LLM consumption."
            )

    records = payload.get("results")

    if isinstance(records, list):
        original_count = len(records)

        if original_count > max_records:
            payload["results"] = records[:max_records]

            reduction_notes.append(
                f"Only {max_records} of {original_count} "
                "returned records are included in the LLM view."
            )

            payload["llm_record_count"] = max_records
            payload["llm_original_record_count"] = original_count
            payload["llm_records_truncated"] = True

    if reduction_notes:
        payload["llm_reduction_notes"] = reduction_notes

    return ToolResult(
        name=tool_result.name,
        result=payload,
        call_id=tool_result.call_id,
        is_error=tool_result.is_error,
    )
