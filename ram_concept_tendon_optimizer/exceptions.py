"""Custom exception hierarchy for the RAM Concept Tendon Optimizer.

All exceptions raised within the package must be instances of one of these
classes. Never raise bare Exception inside this project.
"""

from __future__ import annotations


class TendonOptimizerError(Exception):
    """Base class for all package-level exceptions.

    Attributes:
        message: Human-readable description.
    """
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message: str = message


class ConvergenceError(TendonOptimizerError):
    """Raised when StressOptimizer exhausts max_iterations without convergence.

    Attributes:
        floor_id: Identifier of the floor that failed to converge.
        sigma_MPa: Final peak concrete service stress (MPa).
        iteration: Number of iterations completed before giving up.
    """
    def __init__(self, floor_id: str, sigma_MPa: float, iteration: int) -> None:
        self.floor_id: str = floor_id
        self.sigma_MPa: float = sigma_MPa
        self.iteration: int = iteration
        super().__init__(
            f"Floor '{floor_id}' did not converge after {iteration} iterations. "
            f"Final sigma={sigma_MPa:.2f} MPa."
        )


class GeometryError(TendonOptimizerError):
    """Raised when the slab or support geometry cannot be read from the model.

    Attributes:
        layer_name: Name of the RAM Concept layer that caused the error.
    """
    def __init__(self, layer_name: str, detail: str) -> None:
        self.layer_name: str = layer_name
        super().__init__(f"Geometry error in layer '{layer_name}': {detail}")


class UnitError(ValueError):
    """Raised when unit inconsistency is detected at class initialisation.

    Attributes:
        expected_unit: The unit system expected by this module.
        received_value: The raw value that caused the mismatch.
    """
    def __init__(self, expected_unit: str, received_value: object, context: str = "") -> None:
        self.expected_unit: str = expected_unit
        self.received_value: object = received_value
        msg = (
            f"Unit mismatch — expected {expected_unit}, "
            f"got '{received_value}'"
        )
        if context:
            msg += f" in context: {context}"
        super().__init__(msg)


class ModelLoadError(IOError):
    """Raised when a .gc file cannot be opened or is corrupted.

    Attributes:
        file_path: String representation of the file path that failed.
        reason: Description of why the load failed.
    """
    def __init__(self, file_path: str, reason: str) -> None:
        self.file_path: str = file_path
        self.reason: str = reason
        super().__init__(f"Cannot open model '{file_path}': {reason}")


class SpacingBoundsError(TendonOptimizerError):
    """Raised when a requested tendon spacing falls outside [MIN_SPACING_M, MAX_SPACING_M].

    Attributes:
        requested_m: The spacing value that was requested (metres).
        bound_min_m: Minimum allowed spacing (metres).
        bound_max_m: Maximum allowed spacing (metres).
    """
    def __init__(self, requested_m: float, bound_min_m: float, bound_max_m: float) -> None:
        self.requested_m: float = requested_m
        self.bound_min_m: float = bound_min_m
        self.bound_max_m: float = bound_max_m
        super().__init__(
            f"Spacing {requested_m:.3f} m is outside allowed range "
            f"[{bound_min_m:.3f}, {bound_max_m:.3f}] m."
        )


class StrandCountBoundsError(TendonOptimizerError):
    """Raised when requested strand count falls outside [MIN_STRAND_COUNT, MAX_STRAND_COUNT].

    Attributes:
        requested: The strand count value that was requested.
        bound_min: Minimum allowed strand count.
        bound_max: Maximum allowed strand count.
    """
    def __init__(self, requested: int, bound_min: int, bound_max: int) -> None:
        self.requested: int = requested
        self.bound_min: int = bound_min
        self.bound_max: int = bound_max
        super().__init__(
            f"Strand count {requested} is outside allowed range "
            f"[{bound_min}, {bound_max}]."
        )
