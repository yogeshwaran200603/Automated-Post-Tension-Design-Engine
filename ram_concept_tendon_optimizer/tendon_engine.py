"""Places and profiles post-tensioned tendons in RAM Concept models.

Places longitudinal and transverse post-tensioned tendons into a RAM Concept
model according to primary-grid and high-stress zonal rules, then profiles
their vertical drape geometry using the IncrementalDeflection profile method.

Unit contract: all spacing and coordinate values are in metres.
This module mutates the RAM Concept model in-place when apply_vertical_profile()
is called. All other methods are side-effect-free with respect to the model.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from ram_concept_tendon_optimizer.exceptions import (
    SpacingBoundsError,
    StrandCountBoundsError,
)
from ram_concept_tendon_optimizer.geometry_reader import GeometryReader
from ram_concept_tendon_optimizer.models import Tendon, TendonLayout, ZoneType

if TYPE_CHECKING:
    pass

_logger: logging.Logger = logging.getLogger(__name__)

DEFAULT_PRIMARY_SPACING_M: float = 1.5
"""Default centre-to-centre tendon spacing for primary grid (metres)."""

DEFAULT_PRIMARY_STRAND_COUNT: int = 3
"""Default number of strands per tendon in the primary grid."""

HIGH_STRESS_SPACING_M: float = 0.5
"""Centre-to-centre spacing in high-stress zones near column faces (metres)."""

HIGH_STRESS_STRAND_COUNT: int = 5
"""Number of strands per tendon in high-stress zones."""

HIGH_STRESS_PROXIMITY_M: float = 1.0
"""Column-face proximity threshold for high-stress zone classification (metres)."""

MIN_SPACING_M: float = 0.3
"""Absolute minimum allowable tendon spacing (metres)."""

MAX_SPACING_M: float = 3.0
"""Absolute maximum allowable tendon spacing (metres)."""

MIN_STRAND_COUNT: int = 1
"""Absolute minimum strand count per tendon."""

MAX_STRAND_COUNT: int = 12
"""Absolute maximum strand count per tendon."""


class TendonEngine:
    """Places and profiles post-tensioned tendons in RAM Concept models.

    This engine implements the grid-based tendon placement algorithm with
    high-stress zone augmentation and vertical profiling.
    """

    def __init__(
        self,
        model: object,
        geometry: GeometryReader,
    ) -> None:
        """Initialize TendonEngine with model and geometry reader.

        Args:
            model: An open RamConceptModel instance.
            geometry: An initialized GeometryReader instance.

        Raises:
            TypeError: If model is None or geometry is not a GeometryReader.
        """
        if model is None:
            raise TypeError("model cannot be None")
        if not isinstance(geometry, GeometryReader):
            raise TypeError("geometry must be a GeometryReader instance")
        
        self._model: object = model
        self._geometry: GeometryReader = geometry
        self._support_coords: list[tuple[float, float]] = geometry.get_support_coords()
        self._midspan_coords: list[tuple[float, float]] = geometry.get_midspan_coords()
        self._high_stress_zones = geometry.get_high_stress_zones()
        self._slab_edges = geometry.get_slab_edges()
        self._tendon_counter: int = 0
        self._logger: logging.Logger = logging.getLogger(__name__)

    def _next_tendon_id(self, direction: str) -> str:
        """Generate next unique tendon ID.

        Args:
            direction: Either "L" (longitudinal) or "T" (transverse).

        Returns:
            Unique tendon ID string (e.g., "T-L-0001").
        """
        self._tendon_counter += 1
        return f"T-{direction}-{self._tendon_counter:04d}"

    def _is_in_high_stress_zone(
        self,
        x: float,
        y: float,
    ) -> bool:
        """Check if a point lies within any high-stress zone.

        Args:
            x: X-coordinate in metres.
            y: Y-coordinate in metres.

        Returns:
            True if point is within a high-stress zone, False otherwise.
        """
        for zone in self._high_stress_zones:
            dx = x - zone.center[0]
            dy = y - zone.center[1]
            distance_m = (dx ** 2 + dy ** 2) ** 0.5
            if distance_m <= zone.radius_m:
                return True
        return False

    def _classify_zone_type(
        self,
        x_start: float,
        y_start: float,
        x_end: float,
        y_end: float,
        n_samples: int = 5,
    ) -> ZoneType:
        """Classify tendon path as PRIMARY or HIGH_STRESS based on sample points.

        Args:
            x_start: Start x-coordinate in metres.
            y_start: Start y-coordinate in metres.
            x_end: End x-coordinate in metres.
            y_end: End y-coordinate in metres.
            n_samples: Number of points to sample along the path.

        Returns:
            ZoneType.HIGH_STRESS if any sample is in a high-stress zone,
            otherwise ZoneType.PRIMARY.
        """
        for i in range(n_samples):
            t = i / max(n_samples - 1, 1)
            x = x_start + t * (x_end - x_start)
            y = y_start + t * (y_end - y_start)
            if self._is_in_high_stress_zone(x, y):
                return ZoneType.HIGH_STRESS
        return ZoneType.PRIMARY

    def _get_slab_bbox(self) -> tuple[float, float, float, float]:
        """Get the bounding box of the slab geometry.

        Returns:
            Tuple (x_min, y_min, x_max, y_max) in metres.
        """
        xs = [e.x0 for e in self._slab_edges] + [e.x1 for e in self._slab_edges]
        ys = [e.y0 for e in self._slab_edges] + [e.y1 for e in self._slab_edges]
        return (min(xs), min(ys), max(xs), max(ys))

    def _build_grid_lines(
        self,
        spacing_m: float,
        direction: str,
    ) -> list[tuple[float, float, float, float]]:
        """Generate grid lines for tendon placement.

        Args:
            spacing_m: Centre-to-centre spacing in metres.
            direction: Either "longitudinal" or "transverse".

        Returns:
            List of line segments as (x0, y0, x1, y1) tuples.
        """
        x_min, y_min, x_max, y_max = self._get_slab_bbox()
        lines: list[tuple[float, float, float, float]] = []

        if direction == "longitudinal":
            # Lines parallel to x-axis, stepped in y
            y = y_min + spacing_m / 2.0
            while y <= y_max:
                lines.append((x_min, y, x_max, y))
                y += spacing_m
        elif direction == "transverse":
            # Lines parallel to y-axis, stepped in x
            x = x_min + spacing_m / 2.0
            while x <= x_max:
                lines.append((x, y_min, x, y_max))
                x += spacing_m

        return lines

    def _create_tendon(
        self,
        x_start: float,
        y_start: float,
        x_end: float,
        y_end: float,
        strand_count: int,
        direction: str,
    ) -> Tendon:
        """Create a single tendon object.

        Args:
            x_start: Start x-coordinate in metres.
            y_start: Start y-coordinate in metres.
            x_end: End x-coordinate in metres.
            y_end: End y-coordinate in metres.
            strand_count: Requested strand count.
            direction: "longitudinal" or "transverse".

        Returns:
            A new Tendon instance with zone type and effective strand count.
        """
        zone_type = self._classify_zone_type(x_start, y_start, x_end, y_end)
        effective_strand_count = (
            HIGH_STRESS_STRAND_COUNT
            if zone_type is ZoneType.HIGH_STRESS
            else strand_count
        )
        tendon_id = self._next_tendon_id(direction[0].upper())
        return Tendon(
            tendon_id=tendon_id,
            x_start=x_start,
            y_start=y_start,
            x_end=x_end,
            y_end=y_end,
            strand_count=effective_strand_count,
            zone_type=zone_type,
        )

    def place_tendons(
        self,
        spacing_m: float = DEFAULT_PRIMARY_SPACING_M,
        strand_count: int = DEFAULT_PRIMARY_STRAND_COUNT,
    ) -> TendonLayout:
        """Place primary and high-stress zone tendons.

        Args:
            spacing_m: Centre-to-centre spacing for primary grid in metres.
            strand_count: Strand count for primary zone tendons.

        Returns:
            TendonLayout with all placed tendons.

        Raises:
            SpacingBoundsError: If spacing is outside valid range.
            StrandCountBoundsError: If strand count is outside valid range.
        """
        if not (MIN_SPACING_M <= spacing_m <= MAX_SPACING_M):
            raise SpacingBoundsError(spacing_m, MIN_SPACING_M, MAX_SPACING_M)
        if not (MIN_STRAND_COUNT <= strand_count <= MAX_STRAND_COUNT):
            raise StrandCountBoundsError(strand_count, MIN_STRAND_COUNT, MAX_STRAND_COUNT)

        self._tendon_counter = 0
        tendons: list[Tendon] = []

        # Place longitudinal tendons
        long_lines = self._build_grid_lines(spacing_m, "longitudinal")
        for (x0, y0, x1, y1) in long_lines:
            tendon = self._create_tendon(x0, y0, x1, y1, strand_count, "longitudinal")
            tendons.append(tendon)

        # Add supplementary transverse tendons in high-stress zones
        x_bbox_min, y_bbox_min, x_bbox_max, y_bbox_max = self._get_slab_bbox()
        for zone in self._high_stress_zones:
            cx, cy = zone.center
            x_min_z = cx - zone.radius_m
            x_max_z = cx + zone.radius_m
            y_min_z = cy - zone.radius_m
            y_max_z = cy + zone.radius_m

            y = y_min_z + HIGH_STRESS_SPACING_M / 2.0
            while y <= y_max_z:
                x0_t = max(x_min_z, x_bbox_min)
                x1_t = min(x_max_z, x_bbox_max)
                if x1_t > x0_t:
                    tendon = self._create_tendon(
                        x0_t, y, x1_t, y, HIGH_STRESS_STRAND_COUNT, "transverse"
                    )
                    tendons.append(tendon)
                y += HIGH_STRESS_SPACING_M

        # Place transverse primary tendons
        trans_lines = self._build_grid_lines(spacing_m, "transverse")
        for (x0, y0, x1, y1) in trans_lines:
            tendon = self._create_tendon(x0, y0, x1, y1, strand_count, "transverse")
            tendons.append(tendon)

        layout = TendonLayout(
            tendons=tendons,
            spacing_m=spacing_m,
            strand_count=strand_count,
            zone_type=ZoneType.PRIMARY,
        )

        self._logger.info(
            "Placed %d tendons (%d high-stress) with spacing=%.2f m, strands=%d",
            layout.tendon_count,
            layout.high_stress_count,
            spacing_m,
            strand_count,
        )
        return layout

    def _point_to_segment_distance(
        self,
        px: float,
        py: float,
        tendon: Tendon,
    ) -> float:
        """Compute shortest distance from point to line segment.

        Args:
            px: Point x-coordinate in metres.
            py: Point y-coordinate in metres.
            tendon: Tendon segment to measure distance to.

        Returns:
            Distance in metres.
        """
        dx = tendon.x_end - tendon.x_start
        dy = tendon.y_end - tendon.y_start
        length_sq = dx * dx + dy * dy
        
        if length_sq == 0.0:
            return ((px - tendon.x_start) ** 2 + (py - tendon.y_start) ** 2) ** 0.5
        
        t = max(0.0, min(1.0, (
            (px - tendon.x_start) * dx + (py - tendon.y_start) * dy
        ) / length_sq))
        
        proj_x = tendon.x_start + t * dx
        proj_y = tendon.y_start + t * dy
        return ((px - proj_x) ** 2 + (py - proj_y) ** 2) ** 0.5

    def _find_high_points_for_tendon(self, tendon: Tendon) -> list[tuple[float, float]]:
        """Find support coordinates near a tendon for high-point profiling.

        Args:
            tendon: The tendon to find high points for.

        Returns:
            List of (x, y) high-point coordinates.
        """
        default_radius = self._high_stress_zones[0].radius_m if self._high_stress_zones else 2.0
        high_points: list[tuple[float, float]] = []
        
        for (sx, sy) in self._support_coords:
            dist = self._point_to_segment_distance(sx, sy, tendon)
            if dist <= default_radius:
                high_points.append((sx, sy))
        
        return high_points if high_points else [(tendon.x_start, tendon.y_start)]

    def _find_low_points_for_tendon(self, tendon: Tendon) -> list[tuple[float, float]]:
        """Find midspan coordinates near a tendon for low-point profiling.

        Args:
            tendon: The tendon to find low points for.

        Returns:
            List of (x, y) low-point coordinates.
        """
        default_radius = self._high_stress_zones[0].radius_m if self._high_stress_zones else 2.0
        low_points: list[tuple[float, float]] = []
        
        for (mx, my) in self._midspan_coords:
            dist = self._point_to_segment_distance(mx, my, tendon)
            if dist <= default_radius:
                low_points.append((mx, my))
        
        if not low_points:
            # Return geometric midpoint if no midspan is close
            mid_x = (tendon.x_start + tendon.x_end) / 2.0
            mid_y = (tendon.y_start + tendon.y_end) / 2.0
            return [(mid_x, mid_y)]
        
        return low_points

    def apply_vertical_profile(self, layout: TendonLayout) -> None:
        """Assign vertical profiles (drape) to all tendons in the layout.

        Args:
            layout: TendonLayout containing all tendons to profile.

        Returns:
            None (mutates model in-place via API calls).
        """
        for tendon in layout.tendons:
            high_points = self._find_high_points_for_tendon(tendon)
            low_points = self._find_low_points_for_tendon(tendon)
            
            tendon.high_point_coords.extend(high_points)
            tendon.low_point_coords.extend(low_points)
            
            api_tendon_ref = self._model.get_tendon(tendon.tendon_id)
            if api_tendon_ref is not None:
                for (hx, hy) in high_points:
                    api_tendon_ref.add_high_point(hx, hy)
                for (lx, ly) in low_points:
                    api_tendon_ref.add_low_point(lx, ly)
                api_tendon_ref.set_profile_method("IncrementalDeflection")

        self._logger.info(
            "Applied vertical profiles to %d tendons",
            layout.tendon_count,
        )

    def update_spacing(
        self,
        layout: TendonLayout,
        new_spacing_m: float,
    ) -> TendonLayout:
        """Rebuild tendon layout with updated spacing.

        Args:
            layout: Current TendonLayout.
            new_spacing_m: New centre-to-centre spacing in metres.

        Returns:
            New TendonLayout with updated spacing.

        Raises:
            SpacingBoundsError: If new spacing is outside valid range.
        """
        if not (MIN_SPACING_M <= new_spacing_m <= MAX_SPACING_M):
            raise SpacingBoundsError(new_spacing_m, MIN_SPACING_M, MAX_SPACING_M)

        self._logger.info(
            "Updating spacing from %.3f m → %.3f m",
            layout.spacing_m, new_spacing_m,
        )

        new_layout = self.place_tendons(
            spacing_m=new_spacing_m,
            strand_count=layout.strand_count,
        )
        return new_layout
