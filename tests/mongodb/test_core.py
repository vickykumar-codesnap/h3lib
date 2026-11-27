"""Unit tests for the database-independent MongoDB H3 core (no server needed)."""

from __future__ import annotations

import pytest

from h3lib.integrations.mongodb import core
from h3lib.integrations.mongodb.errors import (
    InvalidCoordinateError,
    InvalidH3IndexError,
    ResolutionError,
)

SF = (37.7749, -122.4194)


@pytest.mark.parametrize("res", list(range(0, 16)))
def test_latlng_to_cell_all_resolutions(res):
    cell = core.latlng_to_cell(*SF, res)
    assert core.is_valid_cell(cell)
    assert core.get_resolution(cell) == res


def test_cell_to_latlng_roundtrip():
    cell = core.latlng_to_cell(*SF, 9)
    lat, lng = core.cell_to_latlng(cell)
    assert abs(lat - SF[0]) < 1e-2
    assert abs(lng - SF[1]) < 1e-2


def test_cell_center_matches_latlng():
    cell = core.latlng_to_cell(*SF, 9)
    assert core.cell_to_center(cell) == core.cell_to_latlng(cell)


def test_boundary_and_area_and_edge():
    cell = core.latlng_to_cell(*SF, 9)
    boundary = core.cell_to_boundary(cell)
    assert len(boundary) in (5, 6)
    assert core.cell_area(cell, "km^2") > 0
    assert core.edge_length(cell, "km") > 0


def test_parent_child_hierarchy():
    cell = core.latlng_to_cell(*SF, 9)
    parent = core.cell_to_parent(cell, 7)
    assert core.get_resolution(parent) == 7
    children = core.cell_to_children(parent, 9)
    assert cell in children
    assert core.cell_to_center_child(parent, 9) in children


def test_grid_ops():
    cell = core.latlng_to_cell(*SF, 9)
    disk = core.grid_disk(cell, 1)
    assert cell in disk and len(disk) == 7
    ring = core.grid_ring(cell, 1)
    assert len(ring) == 6
    assert core.grid_distance(cell, disk[1]) == 1
    assert cell in core.grid_path_cells(cell, disk[1])
    assert core.are_neighbor_cells(cell, disk[1]) is True


def test_compact_uncompact():
    cell = core.latlng_to_cell(*SF, 9)
    children = core.cell_to_children(cell, 10)
    compacted = core.compact_cells(children)
    assert len(compacted) < len(children)
    expanded = core.uncompact_cells(compacted, 10)
    assert set(expanded) == set(children)


def test_great_circle_and_cell_distance():
    cell = core.latlng_to_cell(*SF, 9)
    d = core.great_circle_distance(SF[0], SF[1], SF[0] + 1, SF[1], "km")
    assert d > 100
    assert core.cell_center_distance(cell, cell, "km") == 0.0


def test_invalid_coordinate():
    with pytest.raises(InvalidCoordinateError):
        core.latlng_to_cell(91.0, 0.0, 9)
    with pytest.raises(InvalidCoordinateError):
        core.latlng_to_cell(0.0, 181.0, 9)
    with pytest.raises(InvalidCoordinateError):
        core.latlng_to_cell("x", 0.0, 9)  # type: ignore[arg-type]


def test_invalid_resolution():
    with pytest.raises(ResolutionError):
        core.latlng_to_cell(*SF, 16)
    with pytest.raises(ResolutionError):
        core.latlng_to_cell(*SF, -1)


def test_invalid_cell():
    with pytest.raises(InvalidH3IndexError):
        core.cell_to_latlng("not-a-cell")
    assert core.is_valid_cell("not-a-cell") is False
