
"""Framework-independent geographic utilities for RubbleLoop."""
from shapely import force_2d
import re
import unicodedata

from pathlib import Path
from typing import Literal

import pandas as pd

from rubbleloop.data_access.supplementary import (
    load_localities,
    load_neighborhoods,
)

AreaType = Literal["governorate", "locality", "neighborhood"]


GOVERNORATE_NAMES = {
    "2455": {
        "name_en": "North Gaza",
        "name_ar": "شمال غزة",
    },
    "2460": {
        "name_en": "Gaza",
        "name_ar": "غزة",
    },
    "2465": {
        "name_en": "Deir al Balah",
        "name_ar": "دير البلح",
    },
    "2470": {
        "name_en": "Khan Yunis",
        "name_ar": "خان يونس",
    },
    "2475": {
        "name_en": "Rafah",
        "name_ar": "رفح",
    },
}


def _optional_text(value):
    """Preserve missing geographic names as None."""
    if pd.isna(value):
        return None

    text = str(value).strip()
    return text or None


def build_geographic_catalog(
    repository_root: str | Path = ".",
) -> list[dict]:
    """Build a unified catalog of Gaza geographic areas."""

    localities = load_localities(repository_root)
    neighborhoods = load_neighborhoods(repository_root)

    catalog = []

    # Governorates
    governorate_codes = sorted(
        localities["governorate_code"]
        .dropna()
        .astype(str)
        .unique()
    )

    for code in governorate_codes:
        names = GOVERNORATE_NAMES.get(code, {})

        catalog.append({
            "area_type": "governorate",
            "area_code": code,
            "name_en": names.get("name_en"),
            "name_ar": names.get("name_ar"),
            "governorate_code": code,
            "governorate_name": names.get("name_en"),
        })

    # Localities
    for _, row in localities.iterrows():
        governorate_code = str(row["governorate_code"])

        catalog.append({
            "area_type": "locality",
            "area_code": str(row["locality_code"]),
            "name_en": _optional_text(row["NAMEEN"]),
            "name_ar": _optional_text(row["NAMEAR"]),
            "governorate_code": governorate_code,
            "governorate_name": GOVERNORATE_NAMES.get(
                governorate_code, {}
            ).get("name_en"),
        })

    # Neighborhoods
    for _, row in neighborhoods.iterrows():
        catalog.append({
            "area_type": "neighborhood",
            "area_code": str(row["neighborhood_code"]),
            "name_en": _optional_text(row["Neighbourh"]),
            "name_ar": None,
            "governorate_code": None,
            "governorate_name": _optional_text(
                row["Governorat"]
            ),
        })

    return catalog

LOCATION_ALIASES = {
    ("locality", "24552790"): [
        "Jabalia",
        "Jabaliya",
        "Jabaliya City",
        "مدينة جباليا",
    ],
    ("locality", "24552755"): [
        "Jabalia Camp",
        "Jabaliya Camp",
        "Jabalia Refugee Camp",
        "مخيم جباليا",
    ],
    ("locality", "24552695"): [
        "Beit Lahia",
        "Beit Lahya",
        "بيت لاهية",
    ],
    ("locality", "24552740"): [
        "Beit Hanoun",
        "Beit Hanoon",
    ],
    ("locality", "24552681"): [
        "Umm Al Nasr",
        "Um Al Naser",
        "أم النصر",
        "القرية البدوية",
    ],
    ("locality", "24602825"): [
        "Gaza City",
        "مدينة غزة",
    ],
    ("locality", "24602775"): [
        "Shati Camp",
        "Al Shati Camp",
        "Beach Camp",
        "مخيم الشاطئ",
    ],
    ("locality", "24703420"): [
        "Khan Younis",
        "Khan Younes",
        "Khan Yunis City",
        "مدينة خان يونس",
    ],
    ("locality", "24653070"): [
        "Nuseirat",
        "Al Nuseirat",
        "Nusairat",
    ],
    ("locality", "24653065"): [
        "Nuseirat Camp",
        "Al Nuseirat Camp",
    ],
    ("locality", "24653240"): [
        "Deir Al Balah City",
        "مدينة دير البلح",
    ],
    ("locality", "24753490"): [
        "Rafah City",
        "مدينة رفح",
    ],
    ("governorate", "2455"): [
        "North Gaza Governorate",
        "محافظة شمال غزة",
    ],
    ("governorate", "2460"): [
        "Gaza Governorate",
        "محافظة غزة",
    ],
    ("governorate", "2465"): [
        "Deir Al Balah Governorate",
        "محافظة دير البلح",
    ],
    ("governorate", "2470"): [
        "Khan Younis",
        "Khan Younes",
        "Khan Yunis Governorate",
        "Khan Younis Governorate",
        "محافظة خان يونس",
    ],
    ("governorate", "2475"): [
        "Rafah Governorate",
        "محافظة رفح",
    ],
    ("neighborhood", "255031"): [
        "حي أبو غزالة",
        "أبو غزالة",
        "Abu Ghazala",
    ],
    ("neighborhood", "2550525"): [
        "جباليا البلد",
        "Jabalia Al Balad",
        "Jabalia El Balad",
    ],
}


ARABIC_TRANSLATION = str.maketrans({
    "أ": "ا",
    "إ": "ا",
    "آ": "ا",
    "ٱ": "ا",
    "ى": "ي",
    "ة": "ه",
    "ـ": "",
})

def resolve_location(
    name: str,
    area_type: AreaType | None = None,
    repository_root: str | Path = ".",
) -> dict:
    """Resolve a geographic name or code to matching areas.

    Returns resolved, ambiguous, or not_found status.
    Never automatically selects between ambiguous areas.
    """

    normalized = normalize_location_name(name)

    if not normalized:
        raise ValueError("Location name must not be empty")

    allowed_types = {
        "governorate",
        "locality",
        "neighborhood",
    }

    if area_type is not None and area_type not in allowed_types:
        raise ValueError("Invalid area_type")

    compact = compact_location_name(name)
    catalog = build_geographic_catalog(repository_root)

    matches = []

    for area in catalog:
        if area_type is not None:
            if area["area_type"] != area_type:
                continue

        key = (
            area["area_type"],
            area["area_code"],
        )

        canonical_names = [
            area["name_en"],
            area["name_ar"],
        ]

        aliases = LOCATION_ALIASES.get(key, [])

        match_type = None

        if name.strip() == area["area_code"]:
            match_type = "exact_code"

        elif any(
            normalize_location_name(candidate) == normalized
            for candidate in canonical_names
            if candidate
        ):
            match_type = "exact_name"

        elif any(
            normalize_location_name(alias) == normalized
            for alias in aliases
        ):
            match_type = "alias"

        elif any(
            compact_location_name(candidate) == compact
            for candidate in canonical_names + aliases
            if candidate
        ):
            match_type = "compact_name"

        if match_type is not None:
            matches.append({
                **area,
                "match_type": match_type,
            })

    if not matches:
        status = "not_found"
    elif len(matches) == 1:
        status = "resolved"
    else:
        status = "ambiguous"

    return {
        "query": name,
        "normalized_query": normalized,
        "area_type": area_type,
        "status": status,
        "match_count": len(matches),
        "matches": matches,
    }



def normalize_location_name(name: str) -> str:
    """Normalize Arabic and English geographic names."""

    if not isinstance(name, str):
        raise TypeError("Location name must be a string")

    name = unicodedata.normalize("NFKC", name)
    name = name.casefold().strip()

    # Normalize common Arabic character variations.
    name = name.translate(ARABIC_TRANSLATION)

    # Remove diacritics and combining marks.
    name = "".join(
        char
        for char in unicodedata.normalize("NFKD", name)
        if not unicodedata.combining(char)
    )

    # Remove apostrophes.
    name = re.sub(r"['’‘`]", "", name)

    # Replace punctuation with spaces.
    name = re.sub(r"[^\w\s]", " ", name)

    # Normalize repeated whitespace.
    name = " ".join(name.split())

    return name


def compact_location_name(name: str) -> str:
    """Normalize a name and remove spaces for secondary matching."""

    return normalize_location_name(name).replace(" ", "")


def resolve_area_geometry(
    area_type: AreaType,
    area_code: str,
    repository_root: str | Path = ".",
):
    """Resolve a geographic identifier to WGS84 geometry."""

    if area_type == "governorate":
        data = load_localities(repository_root)
        code_column = "governorate_code"

    elif area_type == "locality":
        data = load_localities(repository_root)
        code_column = "locality_code"

    elif area_type == "neighborhood":
        data = load_neighborhoods(repository_root)
        code_column = "neighborhood_code"

    else:
        raise ValueError("Invalid area_type")

    selected = data[
        data[code_column].astype(str) == area_code
    ].copy()

    if selected.empty:
        raise ValueError(
            f"Unknown {area_type} code: {area_code}"
        )

    if selected.crs is None:
        raise ValueError("Geographic layer has no CRS")

    selected = selected[
        selected.geometry.notna()
        & ~selected.geometry.is_empty
    ]

    if selected.empty:
        raise ValueError("No usable area geometry")

    geometry = (
        selected.to_crs("EPSG:4326")
        .geometry.union_all()
    )

    geometry = force_2d(geometry)

    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("Invalid area geometry")

    return geometry
