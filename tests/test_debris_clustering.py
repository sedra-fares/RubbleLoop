import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import box

from rubbleloop.analysis.debris_clustering import analyze_debris_clustering


def sample_data():
    geometries = [
        box(0, 0, 10, 10),
        box(10, 0, 20, 10),
        box(20, 0, 30, 10),
        box(30, 0, 40, 10),
        box(40, 0, 50, 10),
        box(1000, 0, 1010, 10),
        box(1010, 0, 1020, 10),
        box(1020, 0, 1030, 10),
        box(1030, 0, 1040, 10),
        box(1040, 0, 1050, 10),
        box(5000, 0, 5010, 10),
    ]

    return gpd.GeoDataFrame(
        {"debris_0725": [1, np.nan, 0, 4, 5, 10, 20, np.nan, 40, 50, 100]},
        geometry=geometries,
        crs="EPSG:32636",
    )


def test_identifies_clusters_and_noise(monkeypatch):
    data = sample_data()

    monkeypatch.setattr(
        "rubbleloop.analysis.debris_clustering.load_vector_layer",
        lambda repository_root, layer_name: data,
    )

    result = analyze_debris_clustering(
        ".", eps=25, min_samples=3
    )

    assert result["cluster_count"] == 2
    assert result["noise_cells"] == 1
    assert result["total_cells"] == 11


def test_cluster_statistics_handle_missing_values(monkeypatch):
    data = sample_data()

    monkeypatch.setattr(
        "rubbleloop.analysis.debris_clustering.load_vector_layer",
        lambda repository_root, layer_name: data,
    )

    result = analyze_debris_clustering(
        ".", eps=25, min_samples=3
    )

    clusters = sorted(result["clusters"], key=lambda item: item["cluster_id"])

    assert clusters[0]["cell_count"] == 5
    assert clusters[0]["known_debris_cells"] == 4
    assert clusters[0]["missing_debris_cells"] == 1
    assert clusters[0]["total_known_debris_tonnes"] == 10
    assert clusters[0]["mean_debris_tonnes"] == 2.5

    assert clusters[1]["cell_count"] == 5
    assert clusters[1]["known_debris_cells"] == 4
    assert clusters[1]["missing_debris_cells"] == 1
    assert clusters[1]["total_known_debris_tonnes"] == 120
    assert clusters[1]["mean_debris_tonnes"] == 30


@pytest.mark.parametrize(
    "eps,min_samples",
    [
        (0, 5),
        (-1, 5),
        (float("inf"), 5),
        (250, 0),
        (250, -1),
        (250, 1.5),
    ],
)
def test_rejects_invalid_parameters(eps, min_samples):
    with pytest.raises(ValueError):
        analyze_debris_clustering(
            ".", eps=eps, min_samples=min_samples
        )
