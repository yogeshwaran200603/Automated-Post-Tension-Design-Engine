"""Data models for the RAM Concept Tendon Optimizer.

All data models use Python dataclasses with full type annotations.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass  # forward refs only


class OptimizationStatus(Enum):
    """Terminal state of a per-floor optimization run."""
    CONVERGED = auto()   # sigma within [26.0, 27.0] MPa before max_iterations
    FAILED    = auto()   # max_iterations reached without convergence
    SKIPPED   = auto()   # floor excluded (e.g. slab geometry unavailable)


class ZoneType(Enum):
    """Tendon placement zone classification."""
    PRIMARY     = auto()   # standard 1.5 m grid
    HIGH_STRESS = auto()   # dense 0.5 m grid near column faces


@dataclass(frozen=True)
class Edge:
    """A directed line segment on the slab boundary.

    Attributes:
        x0: Start x-coordinate in metres.
        y0: Start y-coordinate in metres.
        x1: End x-coordinate in metres.
        y1: End y-coordinate in metres.
    """
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def length_m(self) -> float:
        """Euclidean length of the edge in metres."""
        return ((self.x1 - self.x0) ** 2 + (self.y1 - self.y0) ** 2) ** 0.5

    @property
    def midpoint(self) -> tuple[float, float]:
        """Geometric midpoint of the edge as (x, y)."""
        return ((self.x0 + self.x1) / 2.0, (self.y0 + self.y1) / 2.0)


@dataclass(frozen=True)
class Zone:
    """A circular region of the slab with an assigned tendon classification.

    Attributes:
        center: (x, y) coordinates of the zone centre in metres.
        radius_m: Radius of the zone in metres.
        zone_type: Whether PRIMARY or HIGH_STRESS rules apply.
    """
    center: tuple[float, float]
    radius_m: float
    zone_type: ZoneType


@dataclass
class Tendon:
    """Single tendon definition as placed in the model.

    Attributes:
        tendon_id: Unique identifier string (e.g. "T-L-001").
        x_start: X-coordinate of tendon start in metres.
        y_start: Y-coordinate of tendon start in metres.
        x_end: X-coordinate of tendon end in metres.
        y_end: Y-coordinate of tendon end in metres.
        strand_count: Number of strands in this tendon.
        zone_type: Zone classification at placement time.
        high_point_coords: List of (x, y) high-point profile coords.
        low_point_coords: List of (x, y) low-point profile coords.
    """
    tendon_id: str
    x_start: float
    y_start: float
    x_end: float
    y_end: float
    strand_count: int
    zone_type: ZoneType
    high_point_coords: list[tuple[float, float]] = field(default_factory=list)
    low_point_coords: list[tuple[float, float]] = field(default_factory=list)


@dataclass
class TendonLayout:
    """Complete tendon arrangement for one floor.

    Attributes:
        tendons: Ordered list of all placed Tendon objects.
        spacing_m: Current centre-to-centre spacing in metres.
        strand_count: Strand count applied to primary zone tendons.
        zone_type: Dominant zone type for this layout.
    """
    tendons: list[Tendon]
    spacing_m: float
    strand_count: int
    zone_type: ZoneType

    @property
    def tendon_count(self) -> int:
        """Total number of tendons in this layout."""
        return len(self.tendons)

    @property
    def high_stress_count(self) -> int:
        """Number of tendons placed in HIGH_STRESS zones."""
        return sum(1 for t in self.tendons if t.zone_type is ZoneType.HIGH_STRESS)


@dataclass(frozen=True)
class OptimizationResult:
    """Immutable result record produced by StressOptimizer.run() for one floor.

    Attributes:
        floor_id: String identifier of the floor (from model.floors).
        source_file: Stem of the originating .gc file.
        iteration_count: Number of optimizer iterations consumed.
        sigma_initial_MPa: Concrete service stress before any optimization (MPa).
        sigma_final_MPa: Concrete service stress at termination (MPa).
        spacing_final_m: Tendon spacing at termination (metres).
        strand_count: Strand count at termination.
        status: CONVERGED, FAILED, or SKIPPED.
    """
    floor_id: str
    source_file: str
    iteration_count: int
    sigma_initial_MPa: float
    sigma_final_MPa: float
    spacing_final_m: float
    strand_count: int
    status: OptimizationStatus

    def as_csv_row(self) -> dict[str, str | int | float]:
        """Return a flat dict suitable for pandas DataFrame construction."""
        return {
            "floor_id":          self.floor_id,
            "source_file":       self.source_file,
            "iteration_count":   self.iteration_count,
            "sigma_initial_MPa": round(self.sigma_initial_MPa, 3),
            "sigma_final_MPa":   round(self.sigma_final_MPa, 3),
            "spacing_final_m":   round(self.spacing_final_m, 3),
            "strand_count":      self.strand_count,
            "status":            self.status.name,
        }

    @property
    def converged(self) -> bool:
        """True if the optimizer reached the target stress band."""
        return self.status is OptimizationStatus.CONVERGED

    @property
    def delta_sigma_MPa(self) -> float:
        """Stress reduction achieved: initial − final (MPa)."""
        return self.sigma_initial_MPa - self.sigma_final_MPa
