"""Phase 5 read-only geometry delivery for exact, registered references."""

import json
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from shapely.geometry import shape

from rubbleloop.backend import analysis
from rubbleloop.backend.serialization import json_safe, serialize_feature_collection
from rubbleloop.backend.workspace_delivery import (
    RAW_FIELDS, DERIVED_FIELDS, reference_problem,
)
from rubbleloop.backend.workspace_schemas import (
    FeaturePage, FeatureReferenceRequest, OverviewResponse, SourceMetadata,
)
from rubbleloop.backend.workspace_overview import build_overview
from rubbleloop.backend.workspace_sources import SOURCES, LAYER_SOURCES
from rubbleloop.data_access.spatial import (
    get_vector_info, list_available_layers, load_vector_layer,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
router = APIRouter(prefix="/workspace", tags=["AI Spatial Workspace"])
logger = logging.getLogger(__name__)


def _token(value):
    value = json_safe(value)
    if value is None:
        return None
    if isinstance(value, (tuple, list)):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    return str(value)


def _raw_tokens(frame, request, info):
    if request.id_field in ("fid", "source_fid", "source_id"):
        return [_token(value) for value in frame.index]
    if request.id_field == "feature_id":
        fields = info["source_identifier_fields"]
    else:
        fields = [request.id_field]
    columns = []
    for field in fields:
        if field in frame.columns:
            columns.append(frame[field].tolist())
        elif field == info["fid_column"]:
            columns.append(frame.index.tolist())
        else:
            raise ValueError("Registered identifier is absent from the dataset.")
    return [
        _token(values[0] if len(values) == 1 else list(values))
        if all(json_safe(value) is not None for value in values) else None
        for values in zip(*columns)
    ]


def _match(tokens, ids):
    requested = set(ids)
    positions = {}
    for position, token in enumerate(tokens):
        if token in requested:
            if token in positions:
                raise ValueError("Requested identifier is ambiguous in the dataset.")
            positions[token] = position
    # Keep the user's exact reference order, including across pages.
    matched = [positions[id_] for id_ in ids if id_ in positions]
    missing = [id_ for id_ in ids if id_ not in positions]
    return matched, missing


def _raw_features(request):
    availability = list_available_layers(PROJECT_ROOT)
    if request.layer_name not in availability:
        raise HTTPException(404, "Unknown spatial layer.")
    if not availability[request.layer_name]:
        raise HTTPException(503, "Spatial layer is currently unavailable.")
    info = get_vector_info(PROJECT_ROOT, request.layer_name)
    if not info.get("crs"):
        raise ValueError("Missing spatial CRS.")
    if request.id_field == "feature_id":
        columns = list(info["source_identifier_fields"])
    elif request.id_field in ("fid", "source_fid", "source_id"):
        columns = []
    else:
        columns = [request.id_field]
    # Scan only identifiers. Load full attributes and geometry only for this
    # exact page, not for every matching feature in a large vector layer.
    index_frame = load_vector_layer(
        PROJECT_ROOT, request.layer_name, columns=columns, read_geometry=False
    )
    tokens = _raw_tokens(index_frame, request, info)
    matched, missing = _match(tokens, request.feature_ids)
    selected = matched[request.offset:request.offset + request.limit]
    if not selected:
        return [], len(matched), missing
    fids = [int(index_frame.index[pos]) for pos in selected]
    page = load_vector_layer(PROJECT_ROOT, request.layer_name, fids=fids)
    if not page.index.is_unique or set(page.index) != set(fids):
        raise ValueError("Source features changed during reference delivery.")
    page = page.loc[fids]
    if _raw_tokens(page, request, info) != [tokens[pos] for pos in selected]:
        raise ValueError("Source identifiers changed during reference delivery.")
    output = serialize_feature_collection(
        page, layer_name=request.layer_name, id_fields=info["source_identifier_fields"],
        index_field=info["fid_column"],
    )
    return output["features"], len(matched), missing


def _derived_output(request):
    """Reuse the existing analysis geometry producers; never invent parameters."""

    if request.layer_name == "residential_priority":
        return analysis.get_priority_geojson()
    if request.layer_name == "residential_population_exposure":
        return analysis.get_population_exposure_geojson()
    if request.layer_name == "debris_hotspots":
        return analysis.get_hotspots_geojson(
            eps=request.eps, min_samples=request.min_samples
        )
    if request.layer_name == "debris_clusters":
        return analysis.get_debris_geojson(
            eps=request.eps, min_samples=request.min_samples
        )
    if request.layer_name == "road_damage_proximity":
        return analysis.get_roads_geojson(distance_m=request.distance_m)
    if request.layer_name == "population_near_debris_exposure":
        return analysis.get_population_near_debris_geojson(distance_m=request.distance_m)
    raise ValueError("Unsupported derived result.")


def _derived_features(request):
    output = _derived_output(request)
    if output.get("type") != "FeatureCollection" or not isinstance(output.get("features"), list):
        raise ValueError("Invalid derived feature collection.")
    # Legacy analysis endpoints sometimes use transient row indexes as
    # GeoJSON IDs. Select by the actual documented property instead.
    def identifier(feature):
        if request.layer_name in ("debris_clusters", "population_near_debris_exposure"):
            # Existing producers preserve the native FID or composite Feature.id.
            return feature.get("id")
        return feature.get("properties", {}).get(request.id_field)

    features = output["features"]
    values = [identifier(feature) for feature in features]
    matched, missing = _match([_token(value) for value in values], request.feature_ids)
    page = [
        {**features[pos], "id": _token(values[pos])}
        for pos in matched[request.offset:request.offset + request.limit]
    ]
    return page, len(matched), missing


def _bounds(features):
    bounds = []
    for feature in features:
        if feature.get("geometry") is not None:
            geom = shape(feature["geometry"])
            if not geom.is_empty:
                bounds.append(geom.bounds)
    if not bounds:
        return None
    return {
        "west": min(b[0] for b in bounds),
        "south": min(b[1] for b in bounds),
        "east": max(b[2] for b in bounds),
        "north": max(b[3] for b in bounds),
    }


@router.post("/features", response_model=FeaturePage)
def get_referenced_features(request: FeatureReferenceRequest):
    """Resolve an explicit selection, not an arbitrary LLM-generated query."""

    if request.layer_name not in RAW_FIELDS and request.layer_name not in DERIVED_FIELDS:
        raise HTTPException(404, "Unknown spatial result layer.")
    problem = reference_problem(request)
    if problem:
        raise HTTPException(422, problem)
    try:
        if request.layer_name in RAW_FIELDS:
            features, matched_count, missing = _raw_features(request)
        else:
            features, matched_count, missing = _derived_features(request)
        count = len(features)
        more = request.offset + count < matched_count
        return FeaturePage(
            layer_name=request.layer_name, features=json_safe(features),
            feature_count=count, matched_count=matched_count,
            truncated=more, offset=request.offset,
            next_offset=request.offset + count if more else None,
            missing_feature_ids=missing,
            bounds=_bounds(features),
            source_ids=list(LAYER_SOURCES.get(request.layer_name, ())),
        )
    except HTTPException:
        raise
    except FileNotFoundError as exc:
        raise HTTPException(503, "Required spatial dataset is unavailable.") from exc
    except Exception as exc:
        logger.exception("Failed to retrieve referenced spatial features")
        raise HTTPException(500, "Unable to retrieve referenced spatial features.") from exc


@router.get("/overview", response_model=OverviewResponse)
def get_workspace_overview():
    """Return current configured dataset summary, excluding raw geometries."""
    return build_overview()


@router.get("/sources", response_model=list[SourceMetadata])
def get_workspace_sources():
    """Return the documented dataset editions and interpretation limitations."""
    return list(SOURCES)
