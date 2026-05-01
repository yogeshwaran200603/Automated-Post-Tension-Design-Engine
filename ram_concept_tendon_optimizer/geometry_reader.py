"""Reads slab geometry, structural support coordinates, and high-stress zone boundaries.

Reads slab geometry, structural support coordinates, and high-stress zone
boundaries from an open RAM Concept model instance via the ram_concept_api.

All coordinates returned are in metres. This module has no side effects
on the model — it is strictly read-only.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from ram_concept_tendon_optimizer.exceptions import GeometryError, ModelLoadError
from ram_concept_tendon_optimizer.models import Edge, Zone, ZoneType

if TYPE_CHECKING:
    from ram_concept_tendon_optimizer.tendon_engine import RamConceptModel

_logger: logging.Logger = logging.getLogger(__name__)

DEFAULT_HIGH_STRESS_THRESHOLD_M: float = 1.0
"""Distance from column face to classify a zone as high-stress (metres)."""

SLAB_LAYER_NAME: str = "Slab Area"
"""Expected name of the slab layer in the RAM Concept model."""

SUPPORT_LAYER_NAME: str = "Column"
"""Expected name of the column/support layer in the RAM Concept model."""

WALL_LAYER_NAME: str = "Wall"
"""Expected name of the wall layer in the RAM Concept model."""


class GeometryReader:
    """Reads geometry from RAM Concept model instances.

    This class extracts slab boundaries, support coordinates (columns and walls),
    and high-stress zones from an open RAM Concept model without modifying it.
    """

    def __init__(self, model: object) -> None:
        """Initialize GeometryReader with an open RAM Concept model.

        Args:
            model: An open RamConceptModel instance from ram_concept_api.

        Raises:
            ModelLoadError: If model is None or invalid.
            GeometryError: If slab layer is not found or empty.
        """
        if model is None:
            raise ModelLoadError("None", "model instance is None")
        self._model: object = model
        self._logger: logging.Logger = logging.getLogger(__name__)
        self._slab_layer: object = self._get_slab_layer()
        self._support_coords_cache: list[tuple[float, float]] | None = None
        self._high_stress_zones_cache: list[Zone] | None = None

    def _get_slab_layer(self) -> object:
        """Retrieve the slab layer from the model.

        Returns:
            The slab layer object.

        Raises:
            GeometryError: If layer is not found or has no boundary_segments attribute.
        """
        slab_layer = self._model.get_layer(SLAB_LAYER_NAME)
        if slab_layer is None or not hasattr(slab_layer, 'boundary_segments'):
            raise GeometryError(SLAB_LAYER_NAME, "layer not found in model")
        return slab_layer

    def _get_support_layer(self, layer_name: str) -> object | None:
        """Retrieve a support layer (column or wall) from the model.

        Args:
            layer_name: Name of the layer to retrieve.

        Returns:
            The layer object if found, None otherwise.
        """
        return self._model.get_layer(layer_name)

    def get_slab_edges(self) -> list[Edge]:
        """Extract all boundary edges from the slab geometry.

        Args:
            None

        Returns:
            list[Edge] — all boundary edges in arbitrary order

        Raises:
            GeometryError: If slab layer is empty or boundary is undefined
        """
        edges: list[Edge] = []
        for segment in self._slab_layer.boundary_segments:
            x_start = float(segment.x_start)
            y_start = float(segment.y_start)
            x_end = float(segment.x_end)
            y_end = float(segment.y_end)
            edge = Edge(x0=x_start, y0=y_start, x1=x_end, y1=y_end)
            edges.append(edge)
        
        if not edges:
            raise GeometryError(SLAB_LAYER_NAME, "no boundary edges found after parsing")
        
        self._logger.info("Extracted %d slab edges", len(edges))
        return edges

    def get_support_coords(self) -> list[tuple[float, float]]:
        """Extract centroid coordinates of all structural supports.

        Returns columns and wall centroids as (x, y) tuples in metres.

        Args:
            None

        Returns:
            list[tuple[float, float]] — (x, y) coordinates of all supports

        Raises:
            GeometryError: If no columns or walls are found
        """
        if self._support_coords_cache is not None:
            return self._support_coords_cache
        
        coords: list[tuple[float, float]] = []
        
        for column in self._model.column_elements:
            x = float(column.x_centre)
            y = float(column.y_centre)
            coords.append((x, y))
        
        for wall in self._model.wall_elements:
            x_centre = (float(wall.x0) + float(wall.x1)) / 2.0
            y_centre = (float(wall.y0) + float(wall.y1)) / 2.0
            coords.append((x_centre, y_centre))
        
        if not coords:
            raise GeometryError(SUPPORT_LAYER_NAME, "no columns or walls found in model")
        
        self._logger.info("Found %d support points (columns + walls)", len(coords))
        self._support_coords_cache = coords
        return coords

    def get_high_stress_zones(
        self,
        threshold_m: float = DEFAULT_HIGH_STRESS_THRESHOLD_M,
    ) -> list[Zone]:
        """Define high-stress zones around structural supports.

        Creates circular zones of specified radius around each support point
        to mark regions requiring denser tendon spacing.

        Args:
            threshold_m: Radius of each high-stress zone in metres.

        Returns:
            list[Zone] — circular zones around each support

        Raises:
            UnitError: If threshold_m is not positive
        """
        if threshold_m <= 0.0:
            from ram_concept_tendon_optimizer.exceptions import UnitError
            raise UnitError("metres > 0", threshold_m, "threshold_m")
        
        support_coords = self.get_support_coords()
        zones: list[Zone] = []
        
        for (cx, cy) in support_coords:
            zone = Zone(
                center=(cx, cy),
                radius_m=threshold_m,
                zone_type=ZoneType.HIGH_STRESS
            )
            zones.append(zone)
        
        self._logger.debug(
            "Defined %d high-stress zones with radius=%.2f m",
            len(zones), threshold_m
        )
        self._high_stress_zones_cache = zones
        return zones

    def get_midspan_coords(self) -> list[tuple[float, float]]:
        """Compute midpoint coordinates between support pairs.

        For tendon vertical profiling, low points are placed at mid-span
        locations to maximize the downward sag and hence the balancing moment.

        Args:
            None

        Returns:
            list[tuple[float, float]] — midpoint coordinates between support pairs

        Raises:
            None (logs warning if fewer than 2 supports)
        """
        support_coords = self.get_support_coords()
        midspans: list[tuple[float, float]] = []
        
        for i in range(len(support_coords)):
            for j in range(i + 1, len(support_coords)):
                (x0, y0) = support_coords[i]
                (x1, y1) = support_coords[j]
                midspan = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
                midspans.append(midspan)
        
        if not midspans and len(support_coords) < 2:
            self._logger.warning(
                "Fewer than 2 supports found — midspan profiling will be skipped"
            )
        
        self._logger.debug(
            "Computed %d midspan coordinates from %d supports",
            len(midspans), len(support_coords)
        )
        return midspans
