"""Tests for raster."""

import geopandas as gpd
import pytest
from shapely.geometry import Polygon

import pysatgeo


def test_reproject_clip_resample_tiff_requires_input():
    with pytest.raises(ValueError, match="input_tiff must be provided"):
        pysatgeo.reproject_clip_resample_tiff()



def test_reproject_clip_resample_tiff_requires_aoi_when_clip_enabled():
    with pytest.raises(ValueError, match="AOI shapefile must be provided if clip is True"):
        pysatgeo.reproject_clip_resample_tiff(
            input_tiff="input.tif",
            output_tiff="output.tif",
            clip=True,
        )



def test_reproject_clip_resample_tiff_builds_extent_command(monkeypatch):
    captured = {}
    aoi = gpd.GeoDataFrame(
        {"id": [1]},
        geometry=[Polygon([(0, 0), (2, 0), (2, 2), (0, 2)])],
        crs="EPSG:4326",
    )

    def fake_run(command):
        captured["command"] = command

    monkeypatch.setattr("pysatgeo.raster._run_command", fake_run)

    result = pysatgeo.reproject_clip_resample_tiff(
        input_tiff="input.tif",
        output_tiff="output.tif",
        aoi_shapefile=aoi,
        clip=True,
        clip_by_extent=True,
        target_srs="EPSG:4326",
        target_res_x=10,
        target_res_y=20,
        resampling_method="bilinear",
        no_data=-9999,
    )

    assert result == "output.tif"
    assert captured["command"][0] == "gdalwarp"
    assert "-te" in captured["command"]
    assert "-t_srs" in captured["command"]
    assert "-tr" in captured["command"]
    assert "-dstnodata" in captured["command"]



def test_stack_rasters_requires_files(tmp_path):
    output_path = tmp_path / "out.tif"

    with pytest.raises(ValueError, match="tiff_files must contain at least one raster path"):
        pysatgeo.stack_rasters([], str(output_path), operation="sum")



def test_stack_rasters_rejects_invalid_operation(tmp_path):
    output_path = tmp_path / "out.tif"

    with pytest.raises(ValueError, match="Invalid operation"):
        pysatgeo.stack_rasters(["a.tif"], str(output_path), operation="median")



def test_clip_raster_writes_values(tmp_path, raster_factory):
    import numpy as np
    import rasterio

    source = tmp_path / "source.tif"
    output = tmp_path / "clipped.tif"
    aoi = tmp_path / "aoi.geojson"
    raster_factory(source, np.array([[1, 2], [3, 4]], dtype=np.uint8))
    gpd.GeoDataFrame(
        geometry=[Polygon([(0, 1), (1, 1), (1, 2), (0, 2)])],
        crs="EPSG:4326",
    ).to_file(aoi, driver="GeoJSON")

    result = pysatgeo.clip_raster_all_pixels(str(source), str(aoi), str(output))
    with rasterio.open(output) as dst:
        assert dst.read(1).tolist() == [[1]]
        assert dst.crs.to_epsg() == 4326
    assert result == str(output)


def test_reproject_raster_with_gdalwarp(tmp_path, raster_factory):
    import shutil

    import numpy as np
    import rasterio

    if not shutil.which("gdalwarp"):
        pytest.skip("Standalone GDAL tools are not installed")

    source = tmp_path / "source.tif"
    output = tmp_path / "warped.tif"
    raster_factory(source, np.array([[1, 2], [3, 4]], dtype=np.uint8))
    result = pysatgeo.reproject_clip_resample_tiff(
        input_tiff=str(source), output_tiff=str(output), target_srs="EPSG:3857",
        resampling_method="near",
    )
    with rasterio.open(output) as dst:
        assert dst.crs.to_epsg() == 3857
        assert dst.read(1).shape == (2, 2)
    assert result == str(output)
