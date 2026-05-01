"""Test suite for tendon_engine module."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from ram_concept_tendon_optimizer.exceptions import (
    SpacingBoundsError,
    StrandCountBoundsError,
)
from ram_concept_tendon_optimizer.geometry_reader import GeometryReader
from ram_concept_tendon_optimizer.tendon_engine import (
    TendonEngine,
    DEFAULT_PRIMARY_SPACING_M,
    DEFAULT_PRIMARY_STRAND_COUNT,
    HIGH_STRESS_STRAND_COUNT,
)
from ram_concept_tendon_optimizer.models import TendonLayout, ZoneType


class TestPlaceTendons:
    """Tests for TendonEngine.place_tendons()."""

    def test_place_tendons_returns_tendon_layout(
        self, mock_model: MagicMock
    ) -> None:
        """place_tendons() must return a TendonLayout instance."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        layout = engine.place_tendons()
        assert isinstance(layout, TendonLayout)

    def test_place_tendons_primary_spacing(self, mock_model: MagicMock) -> None:
        """Default spacing on returned TendonLayout must match DEFAULT_PRIMARY_SPACING_M."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        layout = engine.place_tendons()
        assert layout.spacing_m == pytest.approx(DEFAULT_PRIMARY_SPACING_M)

    def test_place_tendons_primary_strand_count(
        self, mock_model: MagicMock
    ) -> None:
        """Default strand count must match DEFAULT_PRIMARY_STRAND_COUNT."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        layout = engine.place_tendons()
        assert layout.strand_count == DEFAULT_PRIMARY_STRAND_COUNT

    def test_place_tendons_switches_to_high_stress_zone(
        self, mock_model: MagicMock
    ) -> None:
        """Tendons near column faces must be classified as HIGH_STRESS."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        layout = engine.place_tendons()
        # Must have at least some HIGH_STRESS tendons since model has 4 columns
        assert layout.high_stress_count > 0

    def test_place_tendons_high_stress_strand_count(
        self, mock_model: MagicMock
    ) -> None:
        """High-stress zone tendons must use HIGH_STRESS_STRAND_COUNT strands."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        layout = engine.place_tendons()
        hs_tendons = [t for t in layout.tendons if t.zone_type is ZoneType.HIGH_STRESS]
        assert all(t.strand_count == HIGH_STRESS_STRAND_COUNT for t in hs_tendons)

    def test_place_tendons_below_minimum_raises(self, mock_model: MagicMock) -> None:
        """Spacing below MIN_SPACING_M must raise SpacingBoundsError."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        with pytest.raises(SpacingBoundsError):
            engine.place_tendons(spacing_m=0.1)

    def test_place_tendons_above_maximum_raises(self, mock_model: MagicMock) -> None:
        """Spacing above MAX_SPACING_M must raise SpacingBoundsError."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        with pytest.raises(SpacingBoundsError):
            engine.place_tendons(spacing_m=5.0)

    def test_place_tendons_strand_count_below_minimum_raises(
        self, mock_model: MagicMock
    ) -> None:
        """Strand count below MIN must raise StrandCountBoundsError."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        with pytest.raises(StrandCountBoundsError):
            engine.place_tendons(strand_count=0)

    def test_place_tendons_strand_count_above_maximum_raises(
        self, mock_model: MagicMock
    ) -> None:
        """Strand count above MAX must raise StrandCountBoundsError."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        with pytest.raises(StrandCountBoundsError):
            engine.place_tendons(strand_count=13)

    def test_tendon_ids_are_unique(self, mock_model: MagicMock) -> None:
        """All placed tendons must have unique tendon_id values."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        layout = engine.place_tendons()
        ids = [t.tendon_id for t in layout.tendons]
        assert len(ids) == len(set(ids))


class TestUpdateSpacing:
    """Tests for TendonEngine.update_spacing()."""

    def test_update_spacing_rebuilds_layout(self, mock_model: MagicMock) -> None:
        """update_spacing() must return a new TendonLayout with the updated spacing."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        original_layout = engine.place_tendons(spacing_m=1.5)
        new_layout = engine.update_spacing(original_layout, new_spacing_m=1.0)
        assert new_layout.spacing_m == pytest.approx(1.0)
        assert new_layout is not original_layout  # new object

    def test_update_spacing_below_minimum_raises(
        self, mock_model: MagicMock
    ) -> None:
        """Spacing below MIN_SPACING_M must raise SpacingBoundsError."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        layout = engine.place_tendons()
        with pytest.raises(SpacingBoundsError):
            engine.update_spacing(layout, new_spacing_m=0.1)

    def test_update_spacing_above_maximum_raises(
        self, mock_model: MagicMock
    ) -> None:
        """Spacing above MAX_SPACING_M must raise SpacingBoundsError."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        layout = engine.place_tendons()
        with pytest.raises(SpacingBoundsError):
            engine.update_spacing(layout, new_spacing_m=5.0)


class TestApplyVerticalProfile:
    """Tests for TendonEngine.apply_vertical_profile()."""

    def test_apply_vertical_profile_calls_api(
        self, mock_model: MagicMock, sample_layout: TendonLayout
    ) -> None:
        """apply_vertical_profile() must call model.get_tendon() for each tendon."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        engine.apply_vertical_profile(sample_layout)
        assert mock_model.get_tendon.called

    def test_apply_vertical_profile_assigns_high_points(
        self, mock_model: MagicMock
    ) -> None:
        """High-point coordinates must be populated on tendon objects."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        layout = engine.place_tendons()
        engine.apply_vertical_profile(layout)
        assert all(t.high_point_coords for t in layout.tendons)

    def test_apply_vertical_profile_assigns_low_points(
        self, mock_model: MagicMock
    ) -> None:
        """Low-point coordinates must be populated on tendon objects."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        layout = engine.place_tendons()
        engine.apply_vertical_profile(layout)
        assert all(t.low_point_coords for t in layout.tendons)


class TestConstructor:
    """Tests for TendonEngine.__init__()."""

    def test_constructor_with_none_model_raises_type_error(
        self, mock_model: MagicMock
    ) -> None:
        """Passing None as model must raise TypeError."""
        geometry = GeometryReader(mock_model)
        with pytest.raises(TypeError):
            TendonEngine(None, geometry)  # type: ignore[arg-type]

    def test_constructor_with_invalid_geometry_raises_type_error(
        self, mock_model: MagicMock
    ) -> None:
        """Passing invalid geometry must raise TypeError."""
        with pytest.raises(TypeError):
            TendonEngine(mock_model, "not a geometry reader")  # type: ignore[arg-type]

    def test_constructor_caches_geometry(self, mock_model: MagicMock) -> None:
        """Constructor must cache geometry data."""
        geometry = GeometryReader(mock_model)
        engine = TendonEngine(mock_model, geometry)
        assert hasattr(engine, "_support_coords")
        assert hasattr(engine, "_midspan_coords")
        assert hasattr(engine, "_high_stress_zones")
        assert hasattr(engine, "_slab_edges")
