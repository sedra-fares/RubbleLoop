"""Statistical summary of the Gaza debris distribution layer."""

from pathlib import Path

import numpy as np

from rubbleloop.data_access.spatial import load_vector_layer


DEBRIS_LAYER = "unep_debris_gaza"
DEBRIS_FIELD = "debris_0725"
BOUNDARY_LAYER = "gaza_boundary"


def analyze_debris_distribution(repository_root: str | Path) -> dict:
    """Calculate descriptive statistics for the debris estimates."""

    debris = load_vector_layer(repository_root, DEBRIS_LAYER)
    boundary = load_vector_layer(repository_root, BOUNDARY_LAYER)

    values = debris[DEBRIS_FIELD]
    known_values = values.dropna()

    boundary = boundary.to_crs(debris.crs)
    gaza_boundary = boundary.geometry.union_all()

    partially_outside = ~debris.geometry.within(gaza_boundary)

    return {
        "layer": DEBRIS_LAYER,
        "crs": str(debris.crs),
        "total_cells": int(len(debris)),
        "known_cells": int(known_values.count()),
        "missing_cells": int(values.isna().sum()),
        "zero_cells": int((known_values == 0).sum()),
        "positive_cells": int((known_values > 0).sum()),
        "partially_outside_boundary_cells": int(partially_outside.sum()),
        "total_known_debris_tonnes": float(known_values.sum()),
        "mean_debris_tonnes": float(known_values.mean()),
        "median_debris_tonnes": float(known_values.median()),
        "std_debris_tonnes": float(known_values.std()),
        "min_debris_tonnes": float(known_values.min()),
        "max_debris_tonnes": float(known_values.max()),
        "percentiles": {
            "25": float(np.percentile(known_values, 25)),
            "50": float(np.percentile(known_values, 50)),
            "75": float(np.percentile(known_values, 75)),
        },
    }
