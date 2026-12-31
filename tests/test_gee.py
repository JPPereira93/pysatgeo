"""Offline tests for Earth Engine helpers."""


def test_scale_factor_uses_sentinel_reflectance_scale():
    import pysatgeo

    class FakeImage:
        def multiply(self, factor):
            return factor

    assert pysatgeo.apply_scale_factor_ee(FakeImage()) == 0.0001


def test_split_region_uses_correct_bounds_and_validates_n(monkeypatch):
    import sys
    from types import SimpleNamespace
    import pytest
    import pysatgeo

    # Ring starts at upper-right; bounds must not depend on vertex ordering.
    geometry = SimpleNamespace(
        bounds=lambda: SimpleNamespace(
            getInfo=lambda: {"coordinates": [[[4, 4], [0, 4], [0, 0], [4, 0], [4, 4]]]}
        )
    )
    monkeypatch.setitem(
        sys.modules,
        "ee",
        SimpleNamespace(Geometry=SimpleNamespace(Rectangle=lambda coord: coord)),
    )
    assert pysatgeo.split_region(geometry, 2) == [
        [0, 0, 2, 2],
        [0, 2, 2, 4],
        [2, 0, 4, 2],
        [2, 2, 4, 4],
    ]
    with pytest.raises(ValueError, match="positive"):
        pysatgeo.split_region(geometry, 0)


def test_ndvi_and_cloud_mask_dispatch():
    import pysatgeo

    class FakeImage:
        def normalizedDifference(self, bands):
            assert bands == ["B8", "B4"]
            return self

        def rename(self, name):
            assert name == "ndvi"
            return self

        def addBands(self, value):
            return "ndvi-added"

        def select(self, band):
            assert band == "SCL"
            return self

        def eq(self, value):
            return self

        def add(self, value):
            return self

        def updateMask(self, value):
            return "masked"

    assert pysatgeo.addNDVI_ee(FakeImage()) == "ndvi-added"
    assert pysatgeo.apply_cloud_masks_ee(FakeImage()) == "masked"


def test_export_tiled_mosaic_mock_creates_output(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    import pysatgeo

    geometry = SimpleNamespace(
        bounds=lambda: SimpleNamespace(
            getInfo=lambda: {"coordinates": [[[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]]}
        )
    )
    monkeypatch.setitem(
        sys.modules,
        "ee",
        SimpleNamespace(Geometry=SimpleNamespace(Rectangle=lambda coord: coord)),
    )

    def export(image, filename, scale, region, crs, file_per_band):
        x1, y1, x2, y2 = region
        with rasterio.open(
            filename,
            "w",
            driver="GTiff",
            width=1,
            height=1,
            count=1,
            dtype="uint8",
            crs=crs,
            transform=from_origin(x1, y2, 1, 1),
        ) as dst:
            dst.write(np.array([[int(x1 + y1)]], dtype="uint8"), 1)

    monkeypatch.setitem(sys.modules, "geemap", SimpleNamespace(ee_export_image=export))
    output, temp = tmp_path / "mosaic.tif", tmp_path / "tiles"
    pysatgeo.export_tiled_mosaic(None, geometry, output, n=2, tmp_dir=temp)
    with rasterio.open(output) as src:
        assert src.read(1).tolist() == [[1, 2], [0, 1]]
        assert src.nodata is None
    assert not list(temp.iterdir())
