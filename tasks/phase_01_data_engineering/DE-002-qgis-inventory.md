# DE-002 — Initial QGIS Inventory and Exploration

**Status:** Initial QGIS inventory and exploration completed. A reproducible Python inventory is pending.

This work predates Git initialization and used the [core datasets](DE-001-dataset-collection.md) in the legacy workspace. The saved QGIS project, `data/raw/checking.qgz`, retains the layer selections used for exploration. It references OSM buildings and roads, UNOSAT building and road damage, UNEP debris, the WorldPop raster, and the administrative layer `pse_admin1` filtered to `adm1_pcode = 'PS02'`. It currently points to the [QGIS reference outputs](DE-003-qgis-reference-preprocessing.md) for the prepared layers.

The saved project provides evidence of prior QGIS exploration and layer selection, including the Gaza boundary filter. A reproducible Python inventory remains future work. It should record source paths, layer and field schemas, geometry types, coordinate systems, extents, and record counts or raster dimensions as applicable.
