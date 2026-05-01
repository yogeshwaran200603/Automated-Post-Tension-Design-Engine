"""Test suite for stress_optimizer module."""

from __future__ import annotations

import dataclasses
from unittest.mock import MagicMock

import pytest

from ram_concept_tendon_optimizer.exceptions import ConvergenceError
from ram_concept_tendon_optimizer.geometry_reader import GeometryReader
from ram_concept_tendon_optimizer.tendon_engine import TendonEngine
from ram_concept_tendon_optimizer.stress_optimizer import StressOptimizer
from ram_concept_tendon_optimizer.models import OptimizationStatus


class TestConvergenceLogic:
    """Tests for basic convergence behavior."""

    def test_converges_within_range(self, mock_model: MagicMock) -> None:
        """If initial sigma is within [26.0, 27.0], status must be CONVERGED after 0 iterations."""
        mock_model.get_peak_concrete_service_stress.return_value = 26.5
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01")
        result = optimizer.run()
        assert result.status is OptimizationStatus.CONVERGED
        assert result.iteration_count == 0

    def test_converges_at_min_boundary(self, mock_model: MagicMock) -> None:
        """Stress exactly at minimum boundary (26.0 MPa) must converge."""
        mock_model.get_peak_concrete_service_stress.return_value = 26.0
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01")
        result = optimizer.run()
        assert result.status is OptimizationStatus.CONVERGED

    def test_converges_at_max_boundary(self, mock_model: MagicMock) -> None:
        """Stress exactly at maximum boundary (27.0 MPa) must converge."""
        mock_model.get_peak_concrete_service_stress.return_value = 27.0
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01")
        result = optimizer.run()
        assert result.status is OptimizationStatus.CONVERGED


class TestSpacingAdjustment:
    """Tests for spacing adjustment logic."""

    def test_decreases_spacing_when_overstressed(self, mock_model: MagicMock) -> None:
        """When sigma > 27.0, optimizer must decrease spacing in next iteration."""
        mock_model.get_peak_concrete_service_stress.side_effect = [28.0, 26.5]
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01")
        result = optimizer.run()
        assert result.status is OptimizationStatus.CONVERGED
        assert result.spacing_final_m < 1.5  # spacing was reduced

    def test_increases_spacing_when_understressed(self, mock_model: MagicMock) -> None:
        """When sigma < 26.0, optimizer must increase spacing (cost saving)."""
        mock_model.get_peak_concrete_service_stress.side_effect = [24.0, 26.5]
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01")
        result = optimizer.run()
        assert result.status is OptimizationStatus.CONVERGED
        assert result.spacing_final_m > 1.5  # spacing was increased


class TestConvergenceFailure:
    """Tests for convergence failure and error handling."""

    def test_raises_convergence_error_after_max_iterations(
        self, mock_model: MagicMock
    ) -> None:
        """ConvergenceError must be raised after max_iterations without convergence."""
        mock_model.get_peak_concrete_service_stress.return_value = 35.0
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01", max_iterations=3)
        with pytest.raises(ConvergenceError) as exc_info:
            optimizer.run()
        assert exc_info.value.floor_id == "Floor_01"
        assert exc_info.value.iteration == 3

    def test_result_status_is_failed_on_no_convergence(
        self, mock_model: MagicMock
    ) -> None:
        """After ConvergenceError, the exception must expose FAILED-equivalent fields."""
        mock_model.get_peak_concrete_service_stress.return_value = 35.0
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01", max_iterations=2)
        with pytest.raises(ConvergenceError) as exc_info:
            optimizer.run()
        assert exc_info.value.sigma_MPa == pytest.approx(35.0)


class TestStrandCountIncrease:
    """Tests for strand count adjustment."""

    def test_strand_count_increases_when_spacing_at_minimum(
        self, mock_model: MagicMock
    ) -> None:
        """If spacing is already at MIN and still overstressed, strand count must increase."""
        values = [32.0] * 12 + [26.5]
        mock_model.get_peak_concrete_service_stress.side_effect = values
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01", max_iterations=15)
        result = optimizer.run()
        assert result.status is OptimizationStatus.CONVERGED
        assert result.strand_count > 3  # strands were added


class TestResultProperties:
    """Tests for OptimizationResult properties."""

    def test_result_is_immutable(self, mock_model: MagicMock) -> None:
        """OptimizationResult must be frozen (immutable dataclass)."""
        mock_model.get_peak_concrete_service_stress.return_value = 26.5
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01")
        result = optimizer.run()
        with pytest.raises((AttributeError, dataclasses.FrozenInstanceError)):
            result.floor_id = "mutated"  # type: ignore[misc]

    def test_result_delta_sigma_calculation(self, mock_model: MagicMock) -> None:
        """delta_sigma_MPa property must calculate stress reduction correctly."""
        mock_model.get_peak_concrete_service_stress.side_effect = [28.0, 26.5]
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01")
        result = optimizer.run()
        expected_delta = 28.0 - 26.5
        assert result.delta_sigma_MPa == pytest.approx(expected_delta)


class TestGetSigma:
    """Tests for get_sigma() method."""

    def test_get_sigma_returns_float(self, mock_model: MagicMock) -> None:
        """get_sigma() must return a positive float when the model returns a valid value."""
        mock_model.get_peak_concrete_service_stress.return_value = 26.8
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01")
        sigma = optimizer.get_sigma()
        assert isinstance(sigma, float)
        assert sigma == pytest.approx(26.8)

    def test_get_sigma_invalid_raises_geometry_error(
        self, mock_model: MagicMock
    ) -> None:
        """get_sigma() must raise GeometryError if model returns None or negative."""
        from ram_concept_tendon_optimizer.exceptions import GeometryError
        mock_model.get_peak_concrete_service_stress.return_value = -1.0
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01")
        with pytest.raises(GeometryError):
            optimizer.get_sigma()


class TestConstructor:
    """Tests for StressOptimizer.__init__()."""

    def test_constructor_validation_target_min_max(
        self, mock_model: MagicMock
    ) -> None:
        """If target_min >= target_max, constructor must raise UnitError."""
        from ram_concept_tendon_optimizer.exceptions import UnitError
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        with pytest.raises(UnitError):
            StressOptimizer(
                mock_model, engine, "Floor_01",
                target_min_MPa=27.0, target_max_MPa=26.0
            )

    def test_constructor_validation_max_iterations(
        self, mock_model: MagicMock
    ) -> None:
        """If max_iterations < 1, constructor must raise ValueError."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        with pytest.raises(ValueError):
            StressOptimizer(
                mock_model, engine, "Floor_01",
                max_iterations=0
            )

    def test_constructor_validation_spacing_step(
        self, mock_model: MagicMock
    ) -> None:
        """If spacing_step_m <= 0, constructor must raise ValueError."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        with pytest.raises(ValueError):
            StressOptimizer(
                mock_model, engine, "Floor_01",
                spacing_step_m=0.0
            )

    def test_constructor_initializes_logger(
        self, mock_model: MagicMock
    ) -> None:
        """Constructor must initialize internal logger."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        optimizer = StressOptimizer(mock_model, engine, "Floor_01")
        assert hasattr(optimizer, "_logger")
