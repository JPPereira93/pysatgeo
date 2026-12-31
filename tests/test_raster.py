"""Tests for raster."""

import geopandas as gpd
import pytest
from shapely.geometry import Polygon

import pysatgeo


def test_reproject_clip_resample_tiff_requires_input():
    with pytest.raises(ValueError, match="input_tiff must be provided"):
        pysatgeo.reproject_clip_resample_tiff()


def test_reproject_clip_resample_tiff_requires_aoi_when_clip_enabled():
    with pytest.raises(
        ValueError, match="AOI shapefile must be provided if clip is True"
    ):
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

    with pytest.raises(
        ValueError, match="tiff_files must contain at least one raster path"
    ):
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
        input_tiff=str(source),
        output_tiff=str(output),
        target_srs="EPSG:3857",
        resampling_method="near",
    )
    with rasterio.open(output) as dst:
        assert dst.crs.to_epsg() == 3857
        assert dst.read(1).shape == (2, 2)
    assert result == str(output)


def test_reference_alignment_resamples_geographically(tmp_path, raster_factory):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    truth = tmp_path / "truth.tif"
    prediction = tmp_path / "prediction.tif"
    raster_factory(truth, np.array([[1, 2], [3, 4]], dtype=np.uint8))
    # Reference covering right column of truth, at double resolution.
    with rasterio.open(
        prediction,
        "w",
        driver="GTiff",
        width=2,
        height=4,
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=from_origin(1, 2, 0.5, 0.5),
    ) as dst:
        dst.write(np.zeros((4, 2), dtype="uint8"), 1)
    array, profile = pysatgeo.clip_raster_to_reference_extent(truth, prediction)
    assert array[0].tolist() == [[2, 2], [2, 2], [4, 4], [4, 4]]
    with rasterio.open(truth) as src, rasterio.open(prediction) as ref:
        assert src.transform == ref.transform
        assert src.crs == ref.crs
        assert src.read(1).tolist() == array[0].tolist()
        assert profile["width"] == ref.width


def test_align_rasters_exact_grid_and_crs(tmp_path, raster_factory):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    folder = tmp_path / "rasters"
    folder.mkdir()
    reference, other = folder / "a.tif", folder / "b.tif"
    raster_factory(reference, np.array([[1, 2], [3, 4]], dtype="uint8"))
    with rasterio.open(
        other,
        "w",
        driver="GTiff",
        width=4,
        height=4,
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=from_origin(0, 2, 0.5, 0.5),
    ) as dst:
        dst.write(np.full((4, 4), 7, dtype="uint8"), 1)
    assert pysatgeo.align_rasters([str(reference), str(other)], folder, "_aligned.tif")
    with (
        rasterio.open(tmp_path / "Aligned" / "b_aligned.tif") as dst,
        rasterio.open(reference) as ref,
    ):
        assert (dst.crs, dst.transform, dst.shape) == (
            ref.crs,
            ref.transform,
            ref.shape,
        )
        assert np.all(dst.read(1) == 7)
    assert pysatgeo.align_rasters_in_place(folder, "_aligned.tif")
    with rasterio.open(folder / "b_aligned.tif") as dst:
        assert dst.shape == (2, 2)


def test_stack_uses_per_band_scale_and_mask(tmp_path, raster_factory):
    import numpy as np
    import rasterio

    a, b, out = (tmp_path / name for name in ("a.tif", "b.tif", "sum.tif"))
    raster_factory(a, np.array([[2, -9999], [4, -9999]], dtype="int16"), nodata=-9999)
    raster_factory(b, np.array([[3, 6], [-9999, -9999]], dtype="int16"), nodata=-9999)
    with rasterio.open(a, "r+") as src:
        src.scales = (2.0,)
        src.offsets = (1.0,)
    with rasterio.open(b, "r+") as src:
        src.scales = (3.0,)
    pysatgeo.stack_rasters([a, b], out, operation="sum")
    with rasterio.open(out) as src:
        values = src.read(1)
        assert values[0, 0] == pytest.approx(14)
        assert values[0, 1] == pytest.approx(18)
        assert values[1, 0] == pytest.approx(9)
        assert np.isnan(values[1, 1])
        assert src.scales == (1.0,)
    mean = tmp_path / "mean.tif"
    pysatgeo.stack_rasters([a, b], mean, operation="mean")
    with rasterio.open(mean) as src:
        assert src.read(1)[0, 0] == pytest.approx(7)


def test_stack_mismatched_crs_fails(tmp_path, raster_factory):
    import numpy as np

    a, b = tmp_path / "a.tif", tmp_path / "b.tif"
    raster_factory(a, np.ones((2, 2), dtype="uint8"))
    raster_factory(b, np.ones((2, 2), dtype="uint8"), crs="EPSG:3857")
    with pytest.raises(ValueError, match="same CRS"):
        pysatgeo.stack_rasters([a, b], tmp_path / "out.tif", operation="mean")


def test_assign_crs_and_split_preserve_bands(tmp_path):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    path = tmp_path / "multi.tif"
    data = np.array([[[0, 1]], [[2, 3]]], dtype="uint16")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=2,
        height=1,
        count=2,
        dtype="uint16",
        nodata=65535,
        transform=from_origin(0, 1, 1, 1),
    ) as dst:
        dst.write(data)
    pysatgeo.assign_crs(path, 4326)
    outputs = pysatgeo.split_raster_bands(path, tmp_path / "bands")
    with rasterio.open(path) as src:
        assert src.count == 2 and src.nodata == 65535
        assert np.array_equal(src.read(), data)
        assert src.crs.to_epsg() == 4326
    with rasterio.open(outputs[0]) as src:
        assert src.dtypes == ("uint16",)
        assert src.read(1).tolist() == [[0, 1]]


def test_clip_vector_reprojects_mask_and_keeps_zero(tmp_path, raster_factory):
    import numpy as np
    import rasterio

    source = tmp_path / "source.tif"
    output = tmp_path / "output.tif"
    aoi = tmp_path / "aoi.geojson"
    raster_factory(source, np.array([[0, 2], [3, 4]], dtype="uint8"))
    gpd.GeoDataFrame(
        geometry=[Polygon([(0, 1), (1, 1), (1, 2), (0, 2)])], crs=4326
    ).to_crs(3857).to_file(aoi)
    pysatgeo.clip_raster_all_pixels(source, aoi, output, all_touched=False)
    with rasterio.open(output) as dst:
        assert dst.read(1)[0, 0] == 0
        assert dst.read_masks(1)[0, 0] == 255


def test_extent_and_batch_clips(tmp_path, raster_factory):
    import numpy as np
    import rasterio

    sources, masks = tmp_path / "sources", tmp_path / "masks"
    sources.mkdir()
    masks.mkdir()
    source = sources / "source.tif"
    raster_factory(source, np.arange(16, dtype="uint8").reshape(4, 4))
    aoi = masks / "aoi.geojson"
    gpd.GeoDataFrame(
        geometry=[Polygon([(0, 2), (2, 2), (2, 4), (0, 4)])], crs=4326
    ).to_file(aoi)
    groups = [
        pysatgeo.clip_rasters_by_extent(sources, tmp_path / "extent", aoi),
        pysatgeo.clip_raster_with_vector(source, masks, tmp_path / "vector"),
        pysatgeo.clip_raster_by_masks(source, aoi, tmp_path / "mask"),
    ]
    for outputs in groups:
        assert len(outputs) == 1
        with rasterio.open(outputs[0]) as src:
            assert src.read(1).tolist() == [[0, 1], [4, 5]]


def test_subset_and_merge_round_trip(tmp_path, raster_factory):
    import numpy as np
    import rasterio

    source = tmp_path / "source.tif"
    data = np.arange(12, dtype="uint8").reshape(3, 4)
    raster_factory(source, data, nodata=255)
    parts = pysatgeo.subset_raster_into_parts(source, 2)
    with rasterio.open(parts[1]) as src:
        assert src.read(1).tolist() == data[1:].tolist()
        assert src.height == 2
    source.unlink()
    merged = tmp_path / "merged.tif"
    assert pysatgeo.merge_tiffs(tmp_path, merged) == merged
    with rasterio.open(merged) as src:
        assert np.array_equal(src.read(1), data)
    with pytest.raises(ValueError, match="num_parts"):
        pysatgeo.subset_raster_into_parts(parts[0], 5)


def test_polygonize_uses_mask_and_preserves_values(tmp_path, raster_factory):
    import numpy as np

    path = tmp_path / "classes.tif"
    raster_factory(path, np.array([[1, 1], [2, 255]], dtype="uint8"), nodata=255)
    result = pysatgeo.polygonize_raster(path)
    polygons = gpd.read_parquet(result)
    assert sorted(polygons.DN.tolist()) == [1, 2]
    assert polygons.crs.to_epsg() == 4326


def test_ssm_capping_keeps_nodata(tmp_path, raster_factory):
    import numpy as np
    import rasterio

    path = tmp_path / "ssm.tiff"
    raster_factory(path, np.array([[100, 220], [255, 253]], dtype="uint8"), nodata=253)
    assert pysatgeo.ssm_nan_fix(tmp_path)
    with rasterio.open(path) as src:
        assert src.read(1).tolist() == [[50, 255], [255, 253]]


def test_mosaic_keeps_valid_zeros_and_masks_gaps(tmp_path):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    for name, origin, value in [("a.tif", 0, 0), ("b.tif", 2, 5)]:
        with rasterio.open(
            tmp_path / name,
            "w",
            driver="GTiff",
            width=1,
            height=1,
            count=1,
            dtype="uint8",
            crs=4326,
            transform=from_origin(origin, 1, 1, 1),
        ) as dst:
            dst.write(np.array([[value]], dtype="uint8"), 1)
    output = tmp_path / "mosaic.tif"
    pysatgeo.merge_tiffs(tmp_path, output)
    with rasterio.open(output) as src:
        assert src.read(1).tolist() == [[0, 0, 5]]
        assert src.read_masks(1).tolist() == [[255, 0, 255]]


def test_reproject_clip_transform_aoi_bounds(tmp_path, raster_factory):
    import shutil
    import numpy as np
    import rasterio

    if not shutil.which("gdalwarp"):
        pytest.skip("Standalone GDAL tools are not installed")
    source, output = tmp_path / "source.tif", tmp_path / "out.tif"
    raster_factory(source, np.array([[1, 2], [3, 4]], dtype="uint8"))
    aoi = gpd.GeoDataFrame(
        geometry=[Polygon([(0, 1), (1, 1), (1, 2), (0, 2)])], crs=4326
    ).to_crs(3857)
    pysatgeo.reproject_clip_resample_tiff(
        source,
        output,
        aoi_shapefile=aoi,
        target_srs="EPSG:4326",
        clip=True,
        clip_by_extent=True,
    )
    with rasterio.open(output) as src:
        assert src.bounds.left == pytest.approx(0)
        assert src.bounds.right == pytest.approx(1)
        assert src.read(1).tolist() == [[1]]
