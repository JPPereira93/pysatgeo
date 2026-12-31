"""Terrain and DEM-related utilities."""

import os
import subprocess

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.fill import fillnodata
from rasterio.shutil import copy as copy_raster


def _require_gdal():
    """Import GDAL only when the Python bindings are needed."""
    try:
        from osgeo import gdal
    except ImportError as exc:
        raise ImportError(
            "GDAL Python bindings are required for IDW interpolation. "
            "Install compatible GDAL bindings in the current environment."
        ) from exc
    return gdal


def idw_interpolation(input_geojson, output_raster, zfield, aoi_path):
    """Perform GDAL IDW interpolation over the AOI extent in the point CRS."""
    points = gpd.read_file(input_geojson)
    aoi = gpd.read_file(aoi_path)
    if points.crs is None or aoi.crs is None:
        raise ValueError("Point and AOI data must both have a CRS")
    if points.empty or aoi.empty:
        raise ValueError("Point and AOI data must not be empty")
    if zfield not in points:
        raise ValueError(f"Unknown interpolation field: {zfield}")
    if not points.geometry.geom_type.eq("Point").all():
        raise ValueError("IDW requires point geometries")
    aoi_bounds = aoi.to_crs(points.crs).total_bounds
    gdal = _require_gdal()
    dataset = gdal.Grid(
        os.fspath(output_raster),
        os.fspath(input_geojson),
        zfield=zfield,
        algorithm="invdist",
        outputBounds=aoi_bounds,
        outputSRS=points.crs.to_wkt(),
    )
    if dataset is None:
        raise RuntimeError("GDAL failed to create the interpolated raster")
    dataset = None
    return output_raster


def convert_hgt_to_tiff(hgt_file, tiff_file):
    """Convert an HGT raster into GeoTIFF, retaining grid and NoData metadata."""
    with rasterio.open(hgt_file) as dataset:
        copy_raster(dataset, tiff_file, driver="GTiff")
    return tiff_file


def calculate_slope(input_dem, output_slope):
    """Calculate slope in degrees using gdaldem; use a DEM with suitable CRS units."""
    subprocess.run(
        ["gdaldem", "slope", input_dem, output_slope, "-compute_edges"], check=True
    )
    return {"input_dem": input_dem, "output_slope": output_slope}


def calculate_aspect(input_dem, output_aspect):
    """Calculate aspect in degrees using gdaldem."""
    subprocess.run(
        ["gdaldem", "aspect", input_dem, output_aspect, "-compute_edges"], check=True
    )
    return {"input_dem": input_dem, "output_aspect": output_aspect}


def fill_no_data(input_tiff, output_tiff, max_distance=5, smoothing_iterations=0):
    """Interpolate NoData in all bands within a search distance measured in pixels."""
    if max_distance is None:
        max_distance = 100
    if smoothing_iterations is None:
        smoothing_iterations = 0
    if not np.isfinite(max_distance) or max_distance <= 0:
        raise ValueError("max_distance must be positive")
    if (
        not isinstance(smoothing_iterations, (int, np.integer))
        or smoothing_iterations < 0
    ):
        raise ValueError("smoothing_iterations must be a non-negative integer")
    with rasterio.open(input_tiff) as src:
        profile = src.profile.copy()
        values = src.read(masked=True)
        descriptions, scales, offsets = src.descriptions, src.scales, src.offsets
    profile.update(dtype="float32", nodata=np.nan)
    output = values.data.astype("float32")
    valid = ~np.ma.getmaskarray(values) & np.isfinite(output)
    output[~valid] = np.nan
    for band in range(output.shape[0]):
        if not valid[band].any() or valid[band].all():
            continue
        output[band] = fillnodata(
            output[band],
            mask=valid[band].astype("uint8"),
            max_search_distance=max_distance,
            smoothing_iterations=smoothing_iterations,
        )
    with rasterio.open(output_tiff, "w", **profile) as dst:
        dst.write(output)
        dst.descriptions = descriptions
        dst.scales = scales
        dst.offsets = offsets
    return output_tiff
