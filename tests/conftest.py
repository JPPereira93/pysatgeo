"""Shared test data factories."""

import pytest
import rasterio
from rasterio.transform import from_origin


@pytest.fixture
def raster_factory():
    """Create tiny GeoTIFFs without external datasets."""

    def write_test_raster(path, data, crs="EPSG:4326", nodata=None):
        """Write a small single-band raster for tests."""
        height, width = data.shape
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            height=height,
            width=width,
            count=1,
            dtype=data.dtype,
            crs=crs,
            transform=from_origin(0, float(height), 1, 1),
            nodata=nodata,
        ) as dst:
            dst.write(data, 1)

    return write_test_raster
