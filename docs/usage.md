# Usage

Import functions from the top-level namespace or their individual modules:

```python
import pysatgeo
from pysatgeo.raster import align_rasters, stack_rasters

print(pysatgeo.__version__)
```

## Getting started

The [introductory notebook](examples/intro.ipynb) creates a tiny GeoTIFF and
runs through clipping, sampling and normalization without external data.

## Raster processing

### Reproject and clip

This function needs the standalone `gdalwarp` command. The target resolution is
expressed in the target CRS units; the AOI extent is interpreted in its own CRS.

```python
pysatgeo.reproject_clip_resample_tiff(
    input_tiff="input.tif",
    output_tiff="output.tif",
    aoi_shapefile="aoi.geojson",
    target_srs="EPSG:32629",
    target_res_x=30,
    target_res_y=30,
    resampling_method="bilinear",
    clip=True,
    clip_by_extent=True,
    no_data=-9999,
)
```

### Align and stack

Alignment uses the first raster as the reference CRS, exact transform and
dimensions, with nearest-neighbor resampling. Use another reprojection method
first for continuous raster data if needed. The stack function requires aligned
rasters, applies source scales and offsets to individual bands and ignores
NoData. It returns a float32 raster using NaN for pixels missing in every input.

```python
pysatgeo.align_rasters(
    ["data/reference.tif", "data/input.tif"],
    source_path="data",
    output_suffix="_aligned.tif",
)
pysatgeo.stack_rasters(
    ["Aligned/reference_aligned.tif", "Aligned/input_aligned.tif"],
    "stacked_mean.tif",
    operation="mean",
)
```

### Clip and polygonize

```python
pysatgeo.clip_raster_all_pixels("input.tif", "aoi.geojson", "clipped.tif")
pysatgeo.polygonize_raster(
    "classes.tif", "classes.parquet", output_format="Parquet"
)
```

Raster clipping transforms vectors to the input raster CRS. Polygonization uses
connected regions of valid band-1 values, retaining the class value in `DN`.

## Vector processing

Assigning a CRS changes metadata, not coordinates. Use reprojection methods when
coordinates actually need to change.

```python
pysatgeo.assign_crs_to_vector("input.geojson", "assigned.geojson", 4326)
pysatgeo.dissolve_vector("districts.geojson", "regions.geojson", "region")
pysatgeo.convert_and_buffer_vectors("vectors", "buffers", 32629, 100)
```

Buffering uses CRS units and requires a projected target CRS.

## Raster analysis and sampling

```python
pysatgeo.normalize_raster_fixed_scale("input.tif", "scaled.tif", 0, 100)
pysatgeo.distance_matrix("classes.tif", "distance.tif", target_value=1)
pysatgeo.process_directory("input.tif", "clusters", n_clusters=3,
                           process_single_file=True)
```

Distances are in pixels, not metres. Clustering writes positive integer class
labels ordered by mean value, with 0 reserved for NoData. Normalization excludes
nonfinite and masked values. Point sampling transforms points to the raster CRS
and returns NaN for missing or out-of-bounds samples.

## Earth Engine and NetCDF

Install the optional `gee` or `netcdf` extra as needed. Earth Engine requires a
user-authenticated project. NetCDF extraction accepts a time (or legacy band),
y, x variable and exports a date-indexed table.

## In-place operations

These functions explicitly modify source files:

- `assign_crs`: assign raster CRS metadata without changing pixel values.
- `set_nodata_value`: update raster NoData metadata without replacing values.
- `ssm_nan_fix`: apply its SSM scale/cap transformation to existing .tiff files.
- `clip_raster_to_reference_extent`: replace the ground-truth raster with an exact
  nearest-neighbor resampling to the prediction grid.

Keep a backup before using these functions on original datasets. Consult the API
reference for each function's arguments, output paths and return value.
