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


def test_shift_vector_to_raster_reference_writes_shifted_geometry(
    tmp_path, raster_factory
):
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


def test_clip_vector_reprojects_mask(tmp_path):
    masks = tmp_path / "masks"
    masks.mkdir()
    source = tmp_path / "points.geojson"
    gpd.GeoDataFrame(
        {"id": [1, 2]}, geometry=[Point(0.5, 0.5), Point(5, 5)], crs=4326
    ).to_file(source)
    gpd.GeoDataFrame(
        geometry=[Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])], crs=4326
    ).to_crs(3857).to_file(masks / "aoi.geojson")
    result = pysatgeo.clip_vector_with_masks(source, masks, tmp_path / "out")
    assert len(result) == 1
    assert gpd.read_file(result[0]).id.tolist() == [1]


def test_merge_geoparquet_reprojects_and_excludes_previous_output(tmp_path):
    first = gpd.GeoDataFrame({"id": [1]}, geometry=[Point(1, 1)], crs=4326)
    second = gpd.GeoDataFrame({"id": [2]}, geometry=[Point(2, 2)], crs=4326).to_crs(
        3857
    )
    first.to_parquet(tmp_path / "a.parquet")
    second.to_parquet(tmp_path / "b.parquet")
    result = pysatgeo.merge_geoparquet_files(tmp_path)
    assert len(gpd.read_parquet(result)) == 2
    merged = gpd.read_parquet(pysatgeo.merge_geoparquet_files(tmp_path))
    assert merged.geometry.iloc[1].x == pytest.approx(2)
    assert len(merged) == 2


def test_convert_epsg_and_buffer(tmp_path):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    gpd.GeoDataFrame(geometry=[Point(1, 1), Point(1.1, 1.1)], crs=4326).to_file(
        inputs / "sites.geojson"
    )
    reproj = pysatgeo.convert_epsg_vectors(inputs, tmp_path / "out", 3857)
    assert gpd.read_file(reproj[0]).crs.to_epsg() == 3857
    buffered = pysatgeo.convert_and_buffer_vectors(
        inputs, tmp_path / "buffers", 3857, 100
    )
    assert gpd.read_file(buffered[0]).geometry.iloc[0].area > 0
    with pytest.raises(ValueError, match="projected"):
        pysatgeo.convert_and_buffer_vectors(inputs, tmp_path / "bad", 4326, 100)


def test_rasterize_initializes_background(tmp_path):
    import rasterio

    polygons = gpd.GeoDataFrame(
        geometry=[
            Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]),
            Polygon([(2, 0), (3, 0), (3, 1), (2, 1)]),
        ],
        crs=3857,
    )
    polygons.to_file(tmp_path / "areas.geojson")
    pysatgeo.rasterize(1, tmp_path, -9999)
    with rasterio.open(tmp_path / "areas.tif") as src:
        assert src.read(1).tolist() == [[1, -9999, 1]]
        assert src.nodata == -9999


def test_merge_vector_reprojects_and_excludes_previous_output(tmp_path):
    gpd.GeoDataFrame({"id": [1]}, geometry=[Point(1, 1)], crs=4326).to_file(
        tmp_path / "a.geojson"
    )
    gpd.GeoDataFrame({"id": [2]}, geometry=[Point(2, 2)], crs=4326).to_crs(
        3857
    ).to_file(tmp_path / "b.geojson")
    result = pysatgeo.merge_vector_files(tmp_path)
    assert result.endswith("a_merged.geojson")
    result = pysatgeo.merge_vector_files(tmp_path)
    merged = gpd.read_file(result)
    assert len(merged) == 2
    assert merged.geometry.iloc[1].x == pytest.approx(2)
