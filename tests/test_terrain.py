"""Tests for terrain command wrappers."""

import pysatgeo


def test_calculate_slope_dispatches_gdaldem(monkeypatch):
    commands = []

    def fake_run(command, **kwargs):
        commands.append((command, kwargs))

    monkeypatch.setattr("pysatgeo.terrain.subprocess.run", fake_run)
    result = pysatgeo.calculate_slope("dem.tif", "slope.tif")
    assert result == {"input_dem": "dem.tif", "output_slope": "slope.tif"}
    assert commands == [
        (
            ["gdaldem", "slope", "dem.tif", "slope.tif", "-compute_edges"],
            {"check": True},
        )
    ]


def test_fill_no_data_interpolates_valid_neighbors(tmp_path, raster_factory):
    import numpy as np
    import rasterio

    source, output = tmp_path / "dem.tif", tmp_path / "filled.tif"
    data = np.full((3, 3), 10, dtype="float32")
    data[1, 1] = -9999
    raster_factory(source, data, nodata=-9999)
    pysatgeo.fill_no_data(source, output, max_distance=2)
    with rasterio.open(output) as src:
        assert np.allclose(src.read(1), 10)


def test_hgt_conversion_preserves_data(tmp_path):
    import numpy as np
    import rasterio

    source, output = tmp_path / "N00E000.hgt", tmp_path / "dem.tif"
    np.full((1201, 1201), 123, dtype=">i2").tofile(source)
    pysatgeo.convert_hgt_to_tiff(source, output)
    with rasterio.open(output) as src:
        assert src.crs.to_epsg() == 4326
        assert src.shape == (1201, 1201)
        assert src.read(1)[0, 0] == 123


def test_aspect_and_slope_on_real_dem(tmp_path):
    import shutil
    import numpy as np
    import pytest
    import rasterio

    if not shutil.which("gdaldem"):
        pytest.skip("Standalone GDAL tools are not installed")
    from rasterio.transform import from_origin

    source = tmp_path / "dem.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=5,
        height=5,
        count=1,
        dtype="float32",
        crs=3857,
        transform=from_origin(0, 5, 1, 1),
    ) as dst:
        dst.write(np.tile(np.arange(5, dtype="float32"), (5, 1)), 1)
    slope, aspect = tmp_path / "slope.tif", tmp_path / "aspect.tif"
    pysatgeo.calculate_slope(source, slope)
    pysatgeo.calculate_aspect(source, aspect)
    with rasterio.open(slope) as src:
        assert src.read(1)[2, 2] == pytest.approx(45.0)
    with rasterio.open(aspect) as src:
        assert src.read(1)[2, 2] == pytest.approx(270.0)


def test_idw_real_bindings(tmp_path):
    import geopandas as gpd
    import pytest
    import rasterio
    from shapely.geometry import Point, box

    pytest.importorskip("osgeo")
    points, aoi, output = (
        tmp_path / "points.geojson",
        tmp_path / "aoi.geojson",
        tmp_path / "idw.tif",
    )
    gpd.GeoDataFrame(
        {"z": [10, 10]}, geometry=[Point(0, 0), Point(1, 1)], crs=4326
    ).to_file(points)
    gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1)], crs=4326).to_crs(3857).to_file(aoi)
    assert pysatgeo.idw_interpolation(points, output, "z", aoi) == output
    with rasterio.open(output) as src:
        assert src.crs.to_epsg() == 4326
        assert src.bounds.right == pytest.approx(1)
        assert src.read(1)[0, 0] == pytest.approx(10)
