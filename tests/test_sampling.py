"""Tests for sampling."""

import geopandas as gpd
import numpy as np
from shapely.geometry import Point, Polygon

import pysatgeo


def test_generate_points_within_polygon_creates_flagged_points():
    polygon = Polygon([(0, 0), (3, 0), (3, 3), (0, 3)])

    points = pysatgeo.generate_points_within_polygon(polygon, spacing=1, crs="EPSG:4326")

    assert not points.empty
    assert set(points["fire_ocurrence"]) == {1}
    assert all(polygon.contains(point) for point in points.geometry)



def test_generate_points_outside_polygons_respects_boundary_and_count():
    np.random.seed(0)

    fire_polygons = gpd.GeoDataFrame(
        {"id": [1]},
        geometry=[Polygon([(4, 4), (6, 4), (6, 6), (4, 6)])],
        crs="EPSG:3857",
    )
    existing_points = gpd.GeoDataFrame(
        {"id": [1, 2, 3]},
        geometry=[Point(1, 1), Point(2, 2), Point(3, 3)],
        crs="EPSG:3857",
    )
    boundary = gpd.GeoDataFrame(
        {"id": [1]},
        geometry=[Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])],
        crs="EPSG:3857",
    )

    points = pysatgeo.generate_points_outside_polygons(
        fire_polygons,
        existing_points,
        boundary,
        spacing=1,
    )

    buffered = fire_polygons.geometry.buffer(1).union_all()
    boundary_polygon = boundary.geometry.union_all()

    assert len(points) == len(existing_points)
    assert set(points["fire_ocurrence"]) == {0}
    assert all(boundary_polygon.contains(point) for point in points.geometry)
    assert all(not buffered.contains(point) for point in points.geometry)



def test_get_raster_values_samples_expected_cells(tmp_path, raster_factory):
    raster_path = tmp_path / "values.tif"
    data = np.array([[1, 2], [3, 4]], dtype=np.float32)
    raster_factory(raster_path, data)

    points = gpd.GeoDataFrame(
        geometry=[Point(0.5, 1.5), Point(1.5, 0.5)],
        crs="EPSG:4326",
    )

    values = pysatgeo.get_raster_values(str(raster_path), points)
    assert values == [1.0, 4.0]

