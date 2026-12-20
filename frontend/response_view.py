"""Read only public assistant response fields. Never extract spatial data from prose."""

from math import isfinite


def texts(values):
    return [v for v in values if isinstance(v, str) and v.strip()] if isinstance(values, list) else []


def fields(raw):
    def records(field):
        values = raw.get(field)
        return [v for v in values if isinstance(v, dict)] if isinstance(values, list) else []

    def named(item, *keys):
        return all(isinstance(item.get(k), str) and item[k].strip() for k in keys)

    areas = [
        {**area, "name": area.get("name") if isinstance(area.get("name"), str) else None}
        for area in records("areas")
        if area.get("area_type") in ("governorate", "locality", "neighborhood")
        and named(area, "area_code")
    ]
    layers = [
        layer for layer in records("layers")
        if named(layer, "layer_name", "id_field") and texts(layer.get("feature_ids"))
        and texts(layer["feature_ids"]) == layer["feature_ids"]
    ]
    metrics = [
        metric for metric in records("metrics")
        if named(metric, "label", "unit") and "value" in metric
        and (metric["value"] is None or
             (type(metric["value"]) in (int, float) and isfinite(metric["value"])))
    ]
    result_rows = [
        {
            key: value
            for key, value in row.items()
            if value is None or type(value) in (str, int, float, bool)
            and (type(value) is not float or isfinite(value))
        }
        for row in records("records")
    ]
    result_rows = [row for row in result_rows if row]
    result = dict(
        areas=areas,
        layers=layers,
        metrics=metrics,
        limitations=texts(raw.get("limitations")),
    )
    if result_rows:
        result["records"] = result_rows
    return result


def analysis_groups(reply):
    if not isinstance(reply, dict) or not reply.get("success"):
        return []
    validation = reply.get("validation")
    if not isinstance(validation, dict) or validation.get("requires_clarification") or validation.get("is_valid") is False:
        return []
    items = reply.get("analyses")
    if not isinstance(items, list):
        return []
    groups = []
    for item in items:
        if not isinstance(item, dict) or len(texts([item.get("analysis_id"), item.get("tool_name")])) != 2:
            continue
        status = item.get("status")
        if status not in ("available", "failed", "unavailable"):
            continue
        if status == "available" and validation.get("has_evidence") is not True:
            continue
        data = fields(item)
        data.setdefault("records", [])
        scope_label = item.get("scope_label")
        if status != "available":
            # Scope and limitations explain the failure in Details, never on the map.
            data.update(metrics=[], records=[], layers=[])
        groups.append(dict(
            id=item["analysis_id"],
            tool=item["tool_name"],
            status=status,
            scope_label=scope_label if isinstance(scope_label, str) else None,
            **data,
        ))
    return groups


def group_label(group):
    title = group["tool"].removeprefix("get_").replace("_", " ").capitalize()
    return f"{group['id']} · {title} · {group['status']}"


def coverage_note(reply):
    coverage = (reply or {}).get("analysis_coverage")
    if not isinstance(coverage, dict) or coverage.get("status") not in (
        "partial", "complete", "unavailable", "undetermined"
    ):
        return ""
    parts = ["Coverage · " + coverage["status"].capitalize()]
    for key, label in (("covered_requirements", "Covered"), ("missing_requirements", "Missing")):
        names = texts(coverage.get(key))
        if names:
            parts.append(label + " · " + ", ".join(names))
    return "   |   ".join(parts)


def visualization_for(reply, selected=None):
    """Prefer individual evidence. Never mix flat totals into a failed or selected group."""
    if not isinstance(reply, dict) or not reply.get("success"):
        return {}
    validation = reply.get("validation")
    if (not isinstance(validation, dict) or validation.get("has_evidence") is not True
            or validation.get("requires_clarification") or validation.get("is_valid") is False):
        return {}
    groups = analysis_groups(reply)
    if not reply.get("analyses") and selected is None:
        raw = reply.get("visualization")
        return fields(raw) if isinstance(raw, dict) else {}
    chosen = [g for g in groups if g["status"] == "available" and (selected is None or selected == g["id"])]
    if not chosen:
        return {}
    out = fields({})
    analysis_records = []
    for group in chosen:
        for key in ("areas", "layers", "limitations"):
            for record in group[key]:
                if record not in out[key]:
                    out[key].append(record)
        for metric in group["metrics"]:
            out["metrics"].append({
                **metric,
                "label": metric["label"],
                **(
                    {"_analysis_id": group["id"]}
                    if len(chosen) > 1
                    else {}
                ),
            })
        for row in group["records"]:
            analysis_records.append({
                **row,
                **({"_analysis_id": group["id"]} if len(chosen) > 1 else {}),
            })
    if analysis_records:
        out["records"] = analysis_records
    return out
