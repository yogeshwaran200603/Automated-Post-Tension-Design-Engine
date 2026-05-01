"""Iteratively optimizes tendon layout to achieve target stress convergence.

Iteratively adjusts tendon spacing and strand count until the peak concrete
service stress computed by RAM Concept converges within [26.0, 27.0] MPa.

Algorithm summary:
  While iteration < max_iterations:
    1. Run model analysis (model.calculate_all())
    2. Read peak sigma (MPa)
    3. If 26.0 <= sigma <= 27.0: CONVERGED → break
    4. If sigma > 27.0: tighten spacing (-0.1 m); if at minimum, add strand
    5. If sigma < 26.0: relax spacing (+0.1 m)
    6. Rebuild tendon layout via TendonEngine
  Else: raise ConvergenceError
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from ram_concept_tendon_optimizer.exceptions import (
    ConvergenceError,
    GeometryError,
)
from ram_concept_tendon_optimizer.models import OptimizationResult, OptimizationStatus
from ram_concept_tendon_optimizer.tendon_engine import (
    TendonEngine,
    DEFAULT_PRIMARY_SPACING_M,
    MIN_SPACING_M,
    MAX_STRAND_COUNT,
)

if TYPE_CHECKING:
    from ram_concept_tendon_optimizer.geometry_reader import GeometryReader

_logger: logging.Logger = logging.getLogger(__name__)

TARGET_MIN_STRESS_MPA: float = 26.0
"""Lower bound of acceptable peak concrete service stress (MPa)."""

TARGET_MAX_STRESS_MPA: float = 27.0
"""Upper bound of acceptable peak concrete service stress (MPa)."""

DEFAULT_MAX_ITERATIONS: int = 10
"""Maximum number of optimizer iterations before raising ConvergenceError."""

DEFAULT_SPACING_STEP_M: float = 0.1
"""Increment/decrement applied to tendon spacing per iteration (metres)."""


class StressOptimizer:
    """Iteratively optimizes tendon spacing and strand count for stress convergence.

    This class implements the core optimization loop that adjusts tendon parameters
    until the peak concrete service stress falls within the target range.
    """

    def __init__(
        self,
        model: object,
        tendon_engine: TendonEngine,
        floor_id: str,
        *,
        target_min_MPa: float = TARGET_MIN_STRESS_MPA,
        target_max_MPa: float = TARGET_MAX_STRESS_MPA,
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
        spacing_step_m: float = DEFAULT_SPACING_STEP_M,
    ) -> None:
        """Initialize StressOptimizer for a specific floor.

        Args:
            model: An open RamConceptModel instance.
            tendon_engine: An initialized TendonEngine instance.
            floor_id: String identifier of the floor being optimized.
            target_min_MPa: Minimum target stress in MPa.
            target_max_MPa: Maximum target stress in MPa.
            max_iterations: Maximum iterations before raising ConvergenceError.
            spacing_step_m: Spacing increment/decrement per iteration in metres.

        Raises:
            UnitError: If target_min_MPa >= target_max_MPa.
            ValueError: If max_iterations < 1 or spacing_step_m <= 0.
        """
        if target_min_MPa >= target_max_MPa:
            from ram_concept_tendon_optimizer.exceptions import UnitError
            raise UnitError(
                "MPa",
                target_min_MPa,
                "target_min_MPa must be < target_max_MPa"
            )
        if max_iterations < 1:
            raise ValueError("max_iterations must be >= 1")
        if spacing_step_m <= 0:
            raise ValueError("spacing_step_m must be > 0")

        self._model: object = model
        self._tendon_engine: TendonEngine = tendon_engine
        self._floor_id: str = floor_id
        self._target_min_MPa: float = target_min_MPa
        self._target_max_MPa: float = target_max_MPa
        self._max_iterations: int = max_iterations
        self._spacing_step_m: float = spacing_step_m
        self._logger: logging.Logger = logging.getLogger(__name__)

    def _is_converged(self, sigma_MPa: float) -> bool:
        """Check if stress is within target band.

        Args:
            sigma_MPa: Peak concrete service stress in MPa.

        Returns:
            True if stress is within [target_min, target_max].
        """
        return self._target_min_MPa <= sigma_MPa <= self._target_max_MPa

    def _adjust_params(
        self,
        sigma_MPa: float,
        current_spacing_m: float,
        current_strand_count: int,
    ) -> tuple[float, int]:
        """Compute next spacing and strand count based on stress deviation.

        Args:
            sigma_MPa: Current peak stress in MPa.
            current_spacing_m: Current tendon spacing in metres.
            current_strand_count: Current strand count per tendon.

        Returns:
            Tuple of (new_spacing_m, new_strand_count).
        """
        if sigma_MPa > self._target_max_MPa:
            # Overstressed: need more PT force → decrease spacing
            new_spacing = current_spacing_m - self._spacing_step_m
            if new_spacing < MIN_SPACING_M:
                # Cannot go tighter — add a strand instead
                new_spacing = MIN_SPACING_M
                new_strand_count = min(current_strand_count + 1, MAX_STRAND_COUNT)
                self._logger.debug(
                    "Floor '%s': spacing at minimum (%.2f m); increasing strand count %d → %d",
                    self._floor_id, MIN_SPACING_M, current_strand_count, new_strand_count,
                )
                return new_spacing, new_strand_count
            self._logger.debug(
                "Floor '%s': sigma=%.2f > %.2f MPa; spacing %.3f → %.3f m",
                self._floor_id, sigma_MPa, self._target_max_MPa,
                current_spacing_m, new_spacing,
            )
            return new_spacing, current_strand_count
        else:
            # Understressed: can reduce PT force → increase spacing (cost saving)
            from ram_concept_tendon_optimizer.tendon_engine import MAX_SPACING_M
            new_spacing = min(current_spacing_m + self._spacing_step_m, MAX_SPACING_M)
            self._logger.debug(
                "Floor '%s': sigma=%.2f < %.2f MPa; spacing %.3f → %.3f m (cost saving)",
                self._floor_id, sigma_MPa, self._target_min_MPa,
                current_spacing_m, new_spacing,
            )
            return new_spacing, current_strand_count

    def get_sigma(self) -> float:
        """Read peak concrete service stress from the model.

        Returns:
            Peak stress in MPa as a float.

        Raises:
            GeometryError: If model returns invalid stress value.
        """
        sigma = self._model.get_peak_concrete_service_stress()
        if sigma is None or sigma < 0.0:
            raise GeometryError(
                "stress_layer",
                f"Invalid peak stress value returned by model: {sigma!r}"
            )
        self._logger.debug("Floor '%s': sigma = %.3f MPa", self._floor_id, sigma)
        return float(sigma)

    def _build_result(
        self,
        iteration: int,
        sigma_initial: float,
        sigma_final: float,
        spacing_m: float,
        strand_count: int,
        status: OptimizationStatus,
    ) -> OptimizationResult:
        """Construct an OptimizationResult from parameters.

        Args:
            iteration: Number of iterations completed.
            sigma_initial: Initial stress before optimization (MPa).
            sigma_final: Final stress at termination (MPa).
            spacing_m: Final tendon spacing (metres).
            strand_count: Final strand count per tendon.
            status: OptimizationStatus (CONVERGED, FAILED, or SKIPPED).

        Returns:
            An OptimizationResult instance.
        """
        return OptimizationResult(
            floor_id=self._floor_id,
            source_file=self._model.file_path,
            iteration_count=iteration,
            sigma_initial_MPa=sigma_initial,
            sigma_final_MPa=sigma_final,
            spacing_final_m=spacing_m,
            strand_count=strand_count,
            status=status,
        )

    def run(self) -> OptimizationResult:
        """Execute the full convergence optimization loop for this floor.

        Returns:
            OptimizationResult with final parameters and status.

        Raises:
            ConvergenceError: If max_iterations is exhausted without convergence.
        """
        layout = self._tendon_engine.place_tendons()
        self._tendon_engine.apply_vertical_profile(layout)

        self._model.calculate_all()
        sigma_initial = self.get_sigma()

        self._logger.info(
            "Floor '%s': optimization start — sigma_initial=%.3f MPa",
            self._floor_id, sigma_initial,
        )

        current_spacing = layout.spacing_m
        current_strands = layout.strand_count
        sigma = sigma_initial
        iteration = 0

        while iteration < self._max_iterations:
            if self._is_converged(sigma):
                return self._build_result(
                    iteration, sigma_initial, sigma,
                    current_spacing, current_strands,
                    OptimizationStatus.CONVERGED,
                )

            current_spacing, current_strands = self._adjust_params(
                sigma, current_spacing, current_strands
            )
            layout = self._tendon_engine.update_spacing(layout, current_spacing)
            from ram_concept_tendon_optimizer.models import TendonLayout, ZoneType
            layout = TendonLayout(
                tendons=layout.tendons,
                spacing_m=current_spacing,
                strand_count=current_strands,
                zone_type=layout.zone_type,
            )
            self._tendon_engine.apply_vertical_profile(layout)
            self._model.calculate_all()
            sigma = self.get_sigma()
            iteration += 1

            self._logger.info(
                "Floor '%s': iter %d — sigma=%.3f MPa, spacing=%.3f m, strands=%d",
                self._floor_id, iteration, sigma, current_spacing, current_strands,
            )

        # Max iterations exhausted
        self._logger.error(
            "Floor '%s': FAILED — %d iterations, final sigma=%.3f MPa",
            self._floor_id, iteration, sigma,
        )
        raise ConvergenceError(
            floor_id=self._floor_id,
            sigma_MPa=sigma,
            iteration=iteration,
        )
