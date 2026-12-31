"""Tests for vector."""

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import Point, Polygon

import pysatgeo


def test_assign_crs_to_vector_writes_output(tmp_path):
    input_path = tmp_path / "input.geojson"
    output_path = tmp_path / "output.geojson"

    gdf = gpd.GeoDataFrame(
        {"id": [1]},
        geometry=[Point(0, 0)],
        crs="EPSG:4326",
    )
    gdf.to_file(input_path, driver="GeoJSON")

    result = pysatgeo.assign_crs_to_vector(str(input_path), str(output_path), 4326)

    saved = gpd.read_file(output_path)

    assert result == str(output_path)
    assert output_path.exists()
    assert saved.crs.to_epsg() == 4326



def test_convert_geojson_to_geoparquet_creates_output(tmp_path):
    input_dir = tmp_path / "geojson"
    output_dir = tmp_path / "parquet"
    input_dir.mkdir()

    input_path = input_dir / "sample.geojson"
    gdf = gpd.GeoDataFrame(
        {"id": [1, 2]},
        geometry=[Point(0, 0), Point(1, 1)],
        crs="EPSG:4326",
    )
    gdf.to_file(input_path, driver="GeoJSON")

    pysatgeo.convert_geojson_to_geoparquet(str(input_dir), str(output_dir))

    output_path = output_dir / "sample.parquet"
    saved = gpd.read_parquet(output_path)
    assert output_path.exists()
    assert len(saved) == 2



def test_shift_vector_to_raster_reference_writes_shifted_geometry(tmp_path, raster_factory):
    vector_path = tmp_path / "input.geojson"
    output_path = tmp_path / "shifted.geojson"
    raster_path = tmp_path / "reference.tif"

    gdf = gpd.GeoDataFrame(
        {"id": [1]},
        geometry=[Point(0, 0)],
        crs="EPSG:4326",
    )
    gdf.to_file(vector_path, driver="GeoJSON")

    raster_factory(raster_path, np.array([[1]], dtype=np.uint8))

    result = pysatgeo.shift_vector_to_raster_reference(
        str(vector_path), str(raster_path), str(output_path)
    )
    shifted = gpd.read_file(output_path)

    assert result == str(output_path)
    assert shifted.geometry.iloc[0].x == pytest.approx(0.0)
    assert shifted.geometry.iloc[0].y == pytest.approx(0.0)



def test_dissolve_vector_writes_single_feature(tmp_path):
    input_path = tmp_path / "input.geojson"
    output_path = tmp_path / "dissolved.geojson"

    gdf = gpd.GeoDataFrame(
        {"group": ["a", "a"]},
        geometry=[
            Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]),
            Polygon([(1, 0), (2, 0), (2, 1), (1, 1)]),
        ],
        crs="EPSG:4326",
    )
    gdf.to_file(input_path, driver="GeoJSON")

    result = pysatgeo.dissolve_vector(str(input_path), str(output_path))
    dissolved = gpd.read_file(output_path)

    assert result == str(output_path)
    assert len(dissolved) == 1



def test_convert_pk_to_string_formats_values():
    assert pysatgeo.convert_pk_to_string("12+3") == "0123"
    assert pysatgeo.convert_pk_to_string("45") == "0045"

