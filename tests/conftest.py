"""Shared pytest fixtures for all test modules."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from ram_concept_tendon_optimizer.models import Edge, Zone, ZoneType, TendonLayout, Tendon


@pytest.fixture()
def mock_model() -> MagicMock:
    """Returns a MagicMock stand-in for RamConceptModel."""
    model = MagicMock()
    model.floors = [MagicMock(id="Floor_01"), MagicMock(id="Floor_02")]
    model.column_elements = [
        MagicMock(x_centre=5.0, y_centre=5.0),
        MagicMock(x_centre=10.0, y_centre=5.0),
        MagicMock(x_centre=5.0, y_centre=10.0),
        MagicMock(x_centre=10.0, y_centre=10.0),
    ]
    model.wall_elements = []
    slab_layer = MagicMock()
    slab_layer.boundary_segments = [
        MagicMock(x_start=0.0, y_start=0.0, x_end=15.0, y_end=0.0),
        MagicMock(x_start=15.0, y_start=0.0, x_end=15.0, y_end=15.0),
        MagicMock(x_start=15.0, y_start=15.0, x_end=0.0, y_end=15.0),
        MagicMock(x_start=0.0, y_start=15.0, x_end=0.0, y_end=0.0),
    ]
    model.get_layer.return_value = slab_layer
    model.get_peak_concrete_service_stress.return_value = 26.5
    model.file_path = "test_model.gc"
    return model


@pytest.fixture()
def sample_edges() -> list[Edge]:
    """Return a sample list of slab boundary edges."""
    return [
        Edge(0.0, 0.0, 15.0, 0.0),
        Edge(15.0, 0.0, 15.0, 15.0),
        Edge(15.0, 15.0, 0.0, 15.0),
        Edge(0.0, 15.0, 0.0, 0.0),
    ]


@pytest.fixture()
def sample_support_coords() -> list[tuple[float, float]]:
    """Return sample support point coordinates."""
    return [(5.0, 5.0), (10.0, 5.0), (5.0, 10.0), (10.0, 10.0)]


@pytest.fixture()
def sample_zones(sample_support_coords: list[tuple[float, float]]) -> list[Zone]:
    """Return sample high-stress zones."""
    return [
        Zone(center=coord, radius_m=1.0, zone_type=ZoneType.HIGH_STRESS)
        for coord in sample_support_coords
    ]


@pytest.fixture()
def sample_layout() -> TendonLayout:
    """Return a sample tendon layout."""
    tendons = [
        Tendon(
            tendon_id="T-L-0001",
            x_start=0.0, y_start=5.0,
            x_end=15.0, y_end=5.0,
            strand_count=3,
            zone_type=ZoneType.PRIMARY,
        )
    ]
    return TendonLayout(
        tendons=tendons,
        spacing_m=1.5,
        strand_count=3,
        zone_type=ZoneType.PRIMARY,
    )
