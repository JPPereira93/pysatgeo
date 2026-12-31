"""Tests for raster analysis."""

import numpy as np
import pytest
import rasterio

import pysatgeo


def test_distance_matrix_writes_output(tmp_path, raster_factory):
    input_raster = tmp_path / "input.tif"
    output_raster = tmp_path / "distance.tif"
    raster_factory(input_raster, np.array([[0, 1], [0, 0]], dtype=np.uint8))

    result = pysatgeo.distance_matrix(str(input_raster), str(output_raster), target_value=1)

    with rasterio.open(output_raster) as src:
        distance = src.read(1)

    assert result == str(output_raster)
    assert output_raster.exists()
    assert distance[0, 1] == pytest.approx(0.0)

