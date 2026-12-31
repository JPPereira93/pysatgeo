# Installation

## Core package

Python 3.10 or later is required. Install the latest release from PyPI:

```bash
pip install pysatgeo
python -c "import pysatgeo; print(pysatgeo.__version__)"
```

The core installation includes the Python libraries needed for the Rasterio,
GeoPandas, NumPy, Xarray and other local processing helpers. It does not install
the standalone GDAL command-line tools or GDAL Python bindings.

## GDAL-dependent functions

The core installation covers raster alignment, stacking, clipping, rasterizing,
polygonizing, raster analysis and other local methods. Four functions need the
standalone GDAL installation: `reproject_clip_resample_tiff` (gdalwarp),
`calculate_slope` and `calculate_aspect` (gdaldem), and
`idw_interpolation` (Python bindings). Use Conda for these functions, especially on Windows:

```bash
conda create -n pysatgeo -c conda-forge python=3.11 gdal pip
conda activate pysatgeo
pip install pysatgeo
gdalinfo --version
python -c "from osgeo import gdal; print(gdal.VersionInfo())"
```

If you already manage GDAL natively, its Python bindings must match that
installation. The `gdal` extra is available for that setup, but it does not
install the required native library or system commands:

```bash
pip install "pysatgeo[gdal]"
```

## Optional integrations

| Extra | Purpose |
|---|---|
| `gee` | Earth Engine and geemap for `pysatgeo.gee`; authenticate and initialize Earth Engine separately |
| `netcdf` | NetCDF4 file support through Xarray |
| `chunked` | Dask arrays for raster functions accepting a chunk size |
| `test` | Pytest for development |

```bash
pip install "pysatgeo[gee,netcdf,chunked]"
```

## Development version

Install directly from GitHub without cloning:

```bash
pip install git+https://github.com/JPPereira93/pysatgeo.git
```

For local development:

```bash
git clone https://github.com/JPPereira93/pysatgeo.git
cd pysatgeo
pip install -e ".[test]"
python -m pytest -q
```

Use `conda env create -f environment.yml` for the fuller geospatial
development environment.
