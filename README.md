# pysatgeo

[![PyPI version](https://img.shields.io/pypi/v/pysatgeo.svg)](https://pypi.org/project/pysatgeo/)
[![conda-forge version](https://img.shields.io/conda/vn/conda-forge/pysatgeo.svg)](https://anaconda.org/conda-forge/pysatgeo)
[![Linux build](https://github.com/JPPereira93/pysatgeo/actions/workflows/ubuntu.yml/badge.svg)](https://github.com/JPPereira93/pysatgeo/actions/workflows/ubuntu.yml)

A Python toolkit for raster and vector geospatial processing and Earth observation
workflows, built on familiar scientific Python libraries.

## Installation

Install the core package:

```bash
pip install pysatgeo
```

For functions that call GDAL directly (including raster reprojection, alignment
and some terrain processing), install the GDAL command-line tools and Python
bindings in a compatible environment. Conda-forge is recommended:

```bash
conda create -n pysatgeo -c conda-forge python=3.11 gdal pip
conda activate pysatgeo
pip install pysatgeo
```

Optional integrations are available with `pip install "pysatgeo[gee]"` (Google
Earth Engine), `pip install "pysatgeo[netcdf]"` (NetCDF4), and
`pip install "pysatgeo[chunked]"` (Dask-backed raster chunks).

See the [installation guide](https://jppereira93.github.io/pysatgeo/installation/)
for details on these dependencies and installing the development version.

## Quick start

```python
import pysatgeo

# Clip a raster to a vector area of interest.
pysatgeo.clip_raster_all_pixels("image.tif", "aoi.geojson", "clipped.tif")

# Normalize a raster using a fixed range.
pysatgeo.normalize_raster_fixed_scale("clipped.tif", "normalized.tif", 0, 100)
```

Both top-level functions and module-level imports are supported:

```python
from pysatgeo.raster import clip_raster_all_pixels
from pysatgeo.vector import dissolve_vector
```

## Modules

| Module | Operations |
|---|---|
| `raster` | Reproject, clip, align, stack, mosaic, split and polygonize rasters |
| `vector` | Assign or convert CRS, convert formats, buffer, clip and dissolve vectors |
| `raster_analysis` | Normalize, reclassify, calculate distances and cluster raster values |
| `terrain` | DEM slope, aspect, interpolation and nodata filling |
| `sampling` | Generate points and extract raster values |
| `ranking` | AHP-style ranking and weights |
| `styles` | Read QGIS color ramps |
| `netcdf` | Extract NetCDF values and export tables |
| `gee` | Earth Engine image preparation and tiled exports |

Some functions may modify input files in place; consult the function documentation
before running them on original data.

## Documentation and development

- [Documentation](https://jppereira93.github.io/pysatgeo/)
- [Usage examples](https://jppereira93.github.io/pysatgeo/usage/)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)
- [Issues](https://github.com/JPPereira93/pysatgeo/issues)

## License

MIT License.
