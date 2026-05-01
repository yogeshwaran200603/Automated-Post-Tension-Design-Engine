"""Test suite for geometry_reader module."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from ram_concept_tendon_optimizer.exceptions import GeometryError, ModelLoadError
from ram_concept_tendon_optimizer.geometry_reader import GeometryReader
from ram_concept_tendon_optimizer.models import Edge, ZoneType


class TestGetSlabEdges:
    """Tests for GeometryReader.get_slab_edges()."""

    def test_get_slab_edges_returns_list(self, mock_model: MagicMock) -> None:
        """get_slab_edges() must return a non-empty list of Edge objects."""
        reader = GeometryReader(mock_model)
        edges = reader.get_slab_edges()
        assert isinstance(edges, list)
        assert len(edges) > 0
        assert all(isinstance(e, Edge) for e in edges)

    def test_get_slab_edges_edge_properties(self, mock_model: MagicMock) -> None:
        """Each Edge must have finite float coordinates and positive length."""
        reader = GeometryReader(mock_model)
        edges = reader.get_slab_edges()
        for edge in edges:
            assert isinstance(edge.x0, float)
            assert isinstance(edge.y0, float)
            assert isinstance(edge.x1, float)
            assert isinstance(edge.y1, float)
            assert edge.length_m > 0.0

    def test_get_slab_edges_empty_slab_raises_geometry_error(
        self, mock_model: MagicMock
    ) -> None:
        """Empty boundary_segments must raise GeometryError, not return empty list."""
        slab_layer = MagicMock()
        slab_layer.boundary_segments = []
        mock_model.get_layer.return_value = slab_layer
        reader = GeometryReader(mock_model)
        with pytest.raises(GeometryError):
            reader.get_slab_edges()


class TestGetSupportCoords:
    """Tests for GeometryReader.get_support_coords()."""

    def test_get_support_coords_returns_column_centroids(
        self, mock_model: MagicMock
    ) -> None:
        """get_support_coords() must return (x_centre, y_centre) for each column."""
        reader = GeometryReader(mock_model)
        coords = reader.get_support_coords()
        expected = [(5.0, 5.0), (10.0, 5.0), (5.0, 10.0), (10.0, 10.0)]
        assert coords == expected

    def test_get_support_coords_empty_raises_geometry_error(
        self, mock_model: MagicMock
    ) -> None:
        """If there are no columns or walls, GeometryError must be raised."""
        mock_model.column_elements = []
        mock_model.wall_elements = []
        reader = GeometryReader(mock_model)
        with pytest.raises(GeometryError):
            reader.get_support_coords()


class TestGetHighStressZones:
    """Tests for GeometryReader.get_high_stress_zones()."""

    def test_get_high_stress_zones_within_threshold(
        self, mock_model: MagicMock
    ) -> None:
        """Each zone must have zone_type=HIGH_STRESS and radius equal to threshold."""
        reader = GeometryReader(mock_model)
        threshold = 1.5
        zones = reader.get_high_stress_zones(threshold_m=threshold)
        assert all(z.zone_type is ZoneType.HIGH_STRESS for z in zones)
        assert all(z.radius_m == pytest.approx(threshold) for z in zones)

    def test_get_high_stress_zones_count_matches_supports(
        self, mock_model: MagicMock
    ) -> None:
        """Number of high-stress zones must equal number of support points."""
        reader = GeometryReader(mock_model)
        zones = reader.get_high_stress_zones()
        support_count = len(reader.get_support_coords())
        assert len(zones) == support_count


class TestGetMidspanCoords:
    """Tests for GeometryReader.get_midspan_coords()."""

    def test_get_midspan_coords_count(self, mock_model: MagicMock) -> None:
        """With n supports, midspan count should be n*(n-1)/2."""
        reader = GeometryReader(mock_model)
        supports = reader.get_support_coords()
        midspans = reader.get_midspan_coords()
        n = len(supports)
        expected = n * (n - 1) // 2
        assert len(midspans) == expected

    def test_get_midspan_coords_are_geometric_midpoints(
        self, mock_model: MagicMock
    ) -> None:
        """A known midspan should be the average of two support coordinates."""
        mock_model.column_elements = [
            MagicMock(x_centre=0.0, y_centre=0.0),
            MagicMock(x_centre=10.0, y_centre=0.0),
        ]
        mock_model.wall_elements = []
        reader = GeometryReader(mock_model)
        midspans = reader.get_midspan_coords()
        assert len(midspans) == 1
        assert midspans[0] == pytest.approx((5.0, 0.0))


class TestConstructor:
    """Tests for GeometryReader.__init__()."""

    def test_constructor_with_none_model_raises_model_load_error(self) -> None:
        """Passing None as model must raise ModelLoadError."""
        with pytest.raises(ModelLoadError):
            GeometryReader(None)  # type: ignore[arg-type]

    def test_constructor_initializes_logger(self, mock_model: MagicMock) -> None:
        """Constructor must initialize internal logger."""
        reader = GeometryReader(mock_model)
        assert hasattr(reader, "_logger")
