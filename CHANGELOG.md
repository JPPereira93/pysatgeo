# Changelog

## 1.0.1

### Installation and documentation

- Declare dependencies in pyproject.toml. Make native GDAL bindings and Earth
  Engine, NetCDF4 and Dask integrations optional. The core package installs
  without compiling GDAL.
- Require Python 3.10 or newer and check installation on Linux, Windows and macOS.
- Update the documentation toolchain and add a runnable introductory notebook.
- Organize regression tests by domain.

### Processing corrections

- Align and resample to exact raster grids using nearest-neighbor resampling;
  preserve source bands when assigning CRS or splitting a raster.
- Transform vector masks to the raster CRS, reject mismatched stack grids, use
  per-band scale/offset values, and retain NoData for all-missing stack pixels.
- Handle masked and nonfinite values consistently in raster statistics, distance,
  classification, normalization, clustering and outlier removal.
- Generate actual int32 raster outputs from integer conversion and reserve 0 for
  missing cluster labels.
- Reproject input points before sampling; reject impossible random sampling
  requests instead of looping indefinitely.
- Rasterize, polygonize, mosaic, merge and manipulate local data using Rasterio
  and GeoPandas rather than requiring GDAL Python bindings for those operations.
- Correct NetCDF dimension order and avoid silent overwrite of duplicate CSV
  outputs; validate ranks and preserve QML color alpha.
- Protect Earth Engine export retries from stale temporary tiles; retain valid
  zero values and close raster handles.
- Preserve the 61 existing public functions and their import paths.

## 1.0.0 (2026-06-20)

- Cleaned up the package structure and exposed public functions through lazy
  top-level imports.
- See the [GitHub release](https://github.com/JPPereira93/pysatgeo/releases/tag/v1.0.0).
