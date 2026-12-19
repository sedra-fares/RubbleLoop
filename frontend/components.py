"""Shared line icons and metric cards."""

from base64 import b64encode
from html import escape
from math import isfinite

ICONS = {
    "debris": '<path d="m2 20 2-5 4-2 3 2 3-2 4 2 4 5H2Zm5-7 1-5 4-3 4 3 2 6M8 20l3-5m5 5-2-7"/>',
    "buildings": '<path d="M3 21V10h5m0 11V3h9v18m0-12h4v12M2 21h20M11 7h.1m3 0h.1M11 11h.1m3 0h.1M11 15h.1m3 0h.1"/>',
    "roads": '<path d="m2 21 7-18m6 0 7 18M12 3v3m0 4v3m0 4v4"/>',
    "population": '<circle cx="12" cy="8" r="3"/><path d="M6 21v-2a6 6 0 0 1 12 0v2M5 11a3 3 0 1 1 1-5m13 5a3 3 0 1 0-1-5M2 19v-2a4 4 0 0 1 4-4m16 6v-2a4 4 0 0 0-4-4"/>',
    "assistant": '<path d="M21 11a8 8 0 0 1-8 8H9l-5 3v-5a8 8 0 0 1 5-14h4a8 8 0 0 1 8 8Z"/><path d="M8 11h.1m4 0h.1m4 0h.1"/>',
    "chart": '<path d="M3 20h18M6 16v-4m6 4V8m6 8V4"/>',
    "layers": '<path d="m12 3 10 5-10 5L2 8l10-5ZM2 12l10 5 10-5M2 16l10 5 10-5"/>',
}


def icon(name):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" viewBox="0 0 24 24" fill="none" '
        'stroke="#285640" stroke-width="1.5" stroke-linecap="round" '
        f'stroke-linejoin="round">{ICONS[name]}</svg>'
    )
    return f'<img alt="" src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">'


def metric_value(value, compact=False):
    if type(value) not in (int, float) or not isfinite(value):
        return "Unavailable"
    if compact and value >= 1_000_000:
        return f"≈ {value / 1_000_000:.1f}M"
    if compact:
        return f"{value:,.0f}"
    return f"{value:,.2f}".rstrip("0").rstrip(".") if value % 1 else f"{value:,.0f}"


def metric_cards(cards, compact=False):
    return '<div class="rl-metric-grid">' + "".join(
        f'<article class="rl-metric"><div class="rl-metric-icon">{icon(glyph)}</div>'
        f'<div><h3>{escape(label)}</h3><strong>{metric_value(value, compact)}</strong>'
        f'<p>{escape(unit)}</p></div></article>'
        for glyph, label, value, unit in cards
    ) + "</div>"


def results_table(rows, label):
    """Render every row in the page flow, with overflow only for wide tables."""
    columns = list(dict.fromkeys(column for row in rows for column in row))
    headers = "".join(f'<th scope="col">{escape(str(column))}</th>' for column in columns)
    body = []
    for row in rows:
        values = (row.get(column) for column in columns)
        cells = "".join(
            f'<td dir="auto">{escape(str(value)) if value is not None else "Unavailable"}</td>'
            for value in values
        )
        body.append(f"<tr>{cells}</tr>")
    return (
        f'<div class="rl-results-table" role="region" aria-label="{escape(label)}" tabindex="0">'
        f'<table aria-label="{escape(label)}"><thead><tr>{headers}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table></div>'
    )
