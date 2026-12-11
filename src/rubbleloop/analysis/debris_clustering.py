"""Spatial clustering analysis of the Gaza debris distribution layer."""

from pathlib import Path
from math import isfinite

import numpy as np
from sklearn.cluster import DBSCAN

from rubbleloop.data_access.spatial import load_vector_layer


DEBRIS_LAYER = "unep_debris_gaza"
DEBRIS_FIELD = "debris_0725"


def analyze_debris_clustering(
    repository_root: str | Path,
    *,
    eps: float = 250.0,
    min_samples: int = 5,
) -> dict:
    """Identify spatial debris clusters using DBSCAN on polygon centroids."""

    if isinstance(eps, bool) or not isinstance(eps, (int, float)) or not isfinite(eps) or eps <= 0:
        raise ValueError("eps must be a positive finite distance in CRS units")

    if isinstance(min_samples, bool) or not isinstance(min_samples, int) or min_samples < 1:
        raise ValueError("min_samples must be a positive integer")

    debris = load_vector_layer(repository_root, DEBRIS_LAYER)

    if debris.crs is None or not debris.crs.is_projected:
        raise ValueError("Debris layer must use a projected CRS for distance-based clustering")

    if DEBRIS_FIELD not in debris.columns:
        raise ValueError(f"Debris layer is missing required field {DEBRIS_FIELD!r}")

    if debris.empty:
        raise ValueError("Debris layer contains no features")

    centroids = debris.geometry.centroid
    coordinates = np.column_stack((centroids.x.to_numpy(), centroids.y.to_numpy()))

    if not np.isfinite(coordinates).all():
        raise ValueError("Debris centroids contain non-finite coordinates")

    model = DBSCAN(eps=float(eps), min_samples=min_samples)
    labels = model.fit_predict(coordinates)

    values = debris[DEBRIS_FIELD].to_numpy()
    cluster_ids = sorted(set(labels) - {-1})

    clusters = []
    for cluster_id in cluster_ids:
        mask = labels == cluster_id
        cluster_values = values[mask]
        known_values = cluster_values[~np.isnan(cluster_values)]

        clusters.append(
            {
                "cluster_id": int(cluster_id),
                "cell_count": int(mask.sum()),
                "known_debris_cells": int(len(known_values)),
                "missing_debris_cells": int(np.isnan(cluster_values).sum()),
                "total_known_debris_tonnes": float(known_values.sum()),
                "mean_debris_tonnes": (
                    float(known_values.mean()) if len(known_values) else None
                ),
            }
        )

    noise_mask = labels == -1

    assignments = [
        {
            "source_id": int(source_id),
            "cluster_id": int(cluster_id),
            "debris_tonnes": (
                None if np.isnan(value) else float(value)
            ),
        }
        for source_id, cluster_id, value in zip(debris.index, labels, values)
    ]

    return {
        "layer": DEBRIS_LAYER,
        "crs": str(debris.crs),
        "algorithm": "DBSCAN",
        "eps": float(eps),
        "min_samples": min_samples,
        "total_cells": int(len(debris)),
        "cluster_count": int(len(cluster_ids)),
        "noise_cells": int(noise_mask.sum()),
        "clusters": clusters,
        "assignments": assignments,
    }
