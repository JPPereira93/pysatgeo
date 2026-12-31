"""Tests for raster analysis."""

import numpy as np
import pytest
import rasterio

import pysatgeo


def test_distance_matrix_writes_output(tmp_path, raster_factory):
    input_raster = tmp_path / "input.tif"
    output_raster = tmp_path / "distance.tif"
    raster_factory(input_raster, np.array([[0, 1], [0, 0]], dtype=np.uint8))

    result = pysatgeo.distance_matrix(
        str(input_raster), str(output_raster), target_value=1
    )

    with rasterio.open(output_raster) as src:
        distance = src.read(1)

    assert result == str(output_raster)
    assert output_raster.exists()
    assert distance[0, 1] == pytest.approx(0.0)


def test_normalization_and_invert_preserve_invalid_pixels(tmp_path, raster_factory):
    source = tmp_path / "source.tif"
    raster_factory(source, np.array([[0, 10], [20, 255]], dtype="uint8"), nodata=255)
    output = pysatgeo.normalize_raster([source])[0]
    with rasterio.open(output) as src:
        assert np.allclose(src.read(1), [[0, 0.5], [1, np.nan]], equal_nan=True)
    fixed = tmp_path / "fixed.tif"
    pysatgeo.normalize_raster_fixed_scale(source, fixed, 0, 20)
    with rasterio.open(fixed) as src:
        assert np.allclose(src.read(1), [[0, 0.5], [1, np.nan]], equal_nan=True)
    invert = tmp_path / "inverted.tif"
    pysatgeo.invert_raster_values(source, invert)
    with rasterio.open(invert) as src:
        assert np.allclose(src.read(1), [[20, 10], [0, np.nan]], equal_nan=True)


def test_distance_excludes_nodata_and_missing_target(tmp_path, raster_factory):
    source, output = tmp_path / "source.tif", tmp_path / "distance.tif"
    raster_factory(source, np.array([[0, 1], [255, 0]], dtype="uint8"), nodata=255)
    pysatgeo.distance_matrix(source, output, 1)
    with rasterio.open(output) as src:
        assert np.allclose(src.read(1), [[1, 0], [np.nan, 1]], equal_nan=True)
    with pytest.raises(ValueError, match="No valid target"):
        pysatgeo.distance_matrix(source, output, 255)


def test_reclassify_five_classes_and_finite_values(tmp_path, raster_factory):
    source = tmp_path / "source.tif"
    raster_factory(
        source, np.array([[1, 2, 3], [4, 5, np.nan]], dtype="float32"), nodata=np.nan
    )
    output = pysatgeo.reclassify_raster(source)
    with rasterio.open(output) as src:
        assert np.allclose(src.read(1), [[1, 2, 3], [4, 5, np.nan]], equal_nan=True)
    output = pysatgeo.reclassify_raster_nbreaks(source)
    with rasterio.open(output) as src:
        classes = src.read(1)
        assert np.isnan(classes[1, 2])
        assert set(classes[np.isfinite(classes)]) == {1, 2, 3, 4, 5}


def test_constant_and_all_invalid_normalization(tmp_path, raster_factory):
    source = tmp_path / "source.tif"
    raster_factory(source, np.full((2, 2), 5, dtype="float32"))
    with rasterio.open(pysatgeo.normalize_raster([source])[0]) as src:
        assert np.all(src.read(1) == 0)
    raster_factory(source, np.full((2, 2), -9999, dtype="float32"), nodata=-9999)
    with rasterio.open(pysatgeo.normalize_raster([source])[0]) as src:
        assert np.isnan(src.read(1)).all()


def test_kmeans_ignores_nan_and_preserves_nodata_labels(tmp_path, raster_factory):
    source = tmp_path / "source.tif"
    raster_factory(
        source,
        np.array([[1, 2, np.nan], [100, 101, -9999]], dtype="float32"),
        nodata=-9999,
    )
    labels, profile, ranges = pysatgeo.process_kmeans(source, 2, verbose=False)
    assert profile["nodata"] == 0
    assert labels[0, 2] == labels[1, 2] == 0
    assert sorted(item[2] for item in ranges) == [2, 2]
    result = pysatgeo.process_directory(
        source, tmp_path / "out", 2, process_single_file=True
    )
    with rasterio.open(result[0]) as src:
        assert src.read(1).tolist() == [[1, 1, 0], [2, 2, 0]]
        assert src.nodata == 0 and src.dtypes == ("int32",)


def test_int_conversion_and_nodata_setting(tmp_path, raster_factory):
    source, dest = tmp_path / "source.tif", tmp_path / "out.tif"
    raster_factory(
        source, np.array([[1.2, 3.8], [np.nan, -2.6]], dtype="float32"), nodata=np.nan
    )
    pysatgeo.convert_raster_to_integers(source, dest)
    with rasterio.open(dest) as src:
        assert src.dtypes == ("int32",)
        assert src.read(1).tolist() == [[1, 4], [np.iinfo(np.int32).min, -3]]
    pysatgeo.set_nodata_value(dest, -99)
    with rasterio.open(dest) as src:
        assert src.nodata == -99
        assert src.read(1)[0, 0] == 1


def test_remove_outliers_excludes_existing_nodata(tmp_path, raster_factory):
    source, dest = tmp_path / "source.tif", tmp_path / "out.tif"
    raster_factory(
        source, np.array([[1, 2, 2], [3, 1000, -32768]], dtype="int16"), nodata=-32768
    )
    pysatgeo.remove_outliers(source, dest)
    with rasterio.open(dest) as src:
        assert src.nodata == -9999
        assert src.read(1).tolist() == [[1, 2, 2], [3, -9999, -9999]]


def test_silhouette_data_filters_masks(tmp_path, raster_factory, monkeypatch):
    captured = []
    source = tmp_path / "source.tif"
    raster_factory(
        source, np.array([[1, 2], [np.nan, -9999]], dtype="float32"), nodata=-9999
    )
    monkeypatch.setattr(
        "pysatgeo.raster_analysis.plot_silhouette_scores",
        lambda data, k_range: captured.append(data),
    )
    pysatgeo.process_raster_for_silhouette(source, k_range=[2])
    assert captured[0].ravel().tolist() == [1, 2]


def test_silhouette_plot_default(monkeypatch):
    monkeypatch.setattr("pysatgeo.raster_analysis.plt.show", lambda: None)
    pysatgeo.plot_silhouette_scores(np.array([[0], [1], [8], [9]]), k_range=[2])
