"""Constrain neighborhood debris rankings to a verified locality."""

from pydantic import ValidationError

from rubbleloop.llm.geographic_guard import detect_explicit_area_types, explicitly_strip_wide
from rubbleloop.llm.mcp_client import MCPToolError
from rubbleloop.llm.tool_validation import ToolValidationError
from rubbleloop.mcp_server.schemas import AreaRelationshipsOutput, DebrisByAreaOutput
from rubbleloop.mcp_server.spatial_output import spatial_result


# This is the existing MCP tool limit and currently covers all neighborhoods.
FULL_RANKING_LIMIT = 193


def ranking_locality(question, call, context):
    if (call.name != "get_debris_by_area" or call.arguments.get("area_type") != "neighborhood"
            or call.arguments.get("area_code") is not None or explicitly_strip_wide(question)):
        return None
    area = context.active_area
    if area and area.area_type == "locality":
        return area.area_code
    if context.status != "none" or "locality" in detect_explicit_area_types(question):
        raise ToolValidationError(
            "Resolve one locality or explicitly request a Gaza-wide neighborhood ranking."
        )
    return None


async def rank_in_locality(client, session, code, limit, previous_results):
    """Reuse the approved intersections and tool-calculated neighborhood estimates."""
    relation_args = {"area_type": "locality", "area_code": code}
    relationship = next((
        r.result for r in reversed(previous_results)
        if r.name == "get_area_relationships" and not r.is_error
        and r.result.get("selected_area", {}).get("area_type") == "locality"
        and r.result["selected_area"].get("area_code") == code
    ), None)
    try:
        relations = AreaRelationshipsOutput.model_validate(
            relationship if relationship is not None else
            await client.call_tool(session, "get_area_relationships", relation_args)
        )
        if (relations.selected_area.area_type != "locality" or relations.selected_area.area_code != code
                or relations.related_area_type != "neighborhood"
                or relations.total_relationships != len(relations.results)
                or any(r.locality_code != code or r.related_area.area_type != "neighborhood"
                       or r.neighborhood_code != r.related_area.area_code for r in relations.results)):
            raise MCPToolError("Locality relationships do not match the requested ranking scope.")
        membership = {r.neighborhood_code for r in relations.results}
        if not membership:
            raise MCPToolError("No intersecting neighborhoods were found for this locality.")
        full = DebrisByAreaOutput.model_validate(await client.call_tool(session, "get_debris_by_area", {
            "area_type": "neighborhood", "limit": FULL_RANKING_LIMIT,
        }))
        codes = {getattr(row, "neighborhood_code", None) for row in full.results}
        if (full.area_type != "neighborhood" or full.area_code is not None or None in codes
                or full.returned_areas != full.total_available_areas
                or full.returned_areas != len(full.results) or len(codes) != len(full.results)
                or not membership <= codes):
            raise MCPToolError("Complete neighborhood estimates are unavailable for this locality.")
        # The MCP producer already sorts this complete result by descending tonnes.
        rows = [row for row in full.results if row.neighborhood_code in membership]
        selected = rows[:limit]
        return spatial_result(DebrisByAreaOutput, {
            **full.model_dump(exclude={"spatial_metadata"}),
            "total_available_areas": len(rows),
            "returned_areas": len(selected),
            "results": [row.model_dump() for row in selected],
            "limitations": [
                *full.limitations,
                "Neighborhoods are selected by spatial intersection with the resolved locality. "
                "Values and boundaries cover whole neighborhoods.",
            ],
        }).model_dump(mode="json")
    except ValidationError as error:
        raise MCPToolError("Invalid evidence for a locality neighborhood ranking.") from error
