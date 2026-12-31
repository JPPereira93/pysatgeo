"""Raster processing utilities for pysatgeo."""

import os
import glob
import subprocess
import tempfile
from contextlib import ExitStack

import geopandas as gpd
import numpy as np
import rasterio
import rioxarray
import xarray as xr
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.features import shapes
from rasterio.mask import mask
from rasterio.merge import merge
from rasterio.warp import reproject
from rasterio.windows import Window
from shapely.geometry import shape, box


def _output_path_with_suffix(input_path, suffix):
    """Return a new raster path using the original stem and the provided suffix."""
    stem = os.path.splitext(os.path.basename(input_path))[0]
    return f"{stem}{suffix}"


def _run_command(command):
    """Run a GDAL command and fail loudly when it does not succeed."""
    subprocess.run(command, check=True)


def _require_crs(crs, name):
    if crs is None:
        raise ValueError(f"{name} must have a CRS")


def _same_path(first, second):
    return os.path.realpath(first) == os.path.realpath(second)


def reproject_clip_resample_tiff(
    input_tiff=None,
    output_tiff=None,
    aoi_shapefile=None,
    target_srs=None,
    target_res_x=None,
    target_res_y=None,
    resampling_method=None,
    clip=False,
    clip_by_extent=False,
    no_data=None,
):
    """Reproject, optionally clip, and resample a raster with `gdalwarp`.

    Extent coordinates are interpreted in the AOI's CRS, resolution in the
    target CRS's units. The input is never overwritten.
    """
    if not input_tiff:
        raise ValueError("input_tiff must be provided")
    if not output_tiff:
        base, _ = os.path.splitext(input_tiff)
        output_tiff = f"{base}_new.tif"
    if _same_path(input_tiff, output_tiff):
        raise ValueError("Input and output raster paths must differ")

    cmd_reproject = ["gdalwarp"]
    if target_srs:
        cmd_reproject.extend(["-t_srs", str(target_srs)])
    if target_res_x is not None or target_res_y is not None:
        if (
            target_res_x is None
            or target_res_y is None
            or not (
                np.isfinite([target_res_x, target_res_y]).all()
                and target_res_x > 0
                and target_res_y > 0
            )
        ):
            raise ValueError("Both target resolutions must be positive")
        cmd_reproject.extend(["-tr", str(target_res_x), str(target_res_y)])
    if resampling_method:
        cmd_reproject.extend(["-r", str(resampling_method)])
    if clip:
        if aoi_shapefile is None:
            raise ValueError("AOI shapefile must be provided if clip is True")
        if clip_by_extent:
            aoi = (
                aoi_shapefile
                if isinstance(aoi_shapefile, gpd.GeoDataFrame)
                else gpd.read_file(aoi_shapefile)
            )
            _require_crs(aoi.crs, "AOI")
            bounds = aoi.total_bounds
            if (
                not np.isfinite(bounds).all()
                or bounds[0] >= bounds[2]
                or bounds[1] >= bounds[3]
            ):
                raise ValueError("AOI must have a non-empty extent")
            cmd_reproject.extend(
                ["-te", *(str(value) for value in bounds), "-te_srs", aoi.crs.to_wkt()]
            )
        else:
            if isinstance(aoi_shapefile, gpd.GeoDataFrame):
                raise TypeError(
                    "aoi_shapefile must be a file path when clip_by_extent is False"
                )
            cmd_reproject.extend(["-cutline", aoi_shapefile, "-crop_to_cutline"])
    if no_data is not None:
        cmd_reproject.extend(["-dstnodata", str(no_data)])
    cmd_reproject.extend([input_tiff, output_tiff])
    _run_command(cmd_reproject)
    return output_tiff


def _warp_to_reference(input_path, reference_path):
    """Reproject all bands and validity masks to the exact reference grid."""
    with rasterio.open(reference_path) as ref:
        crs, transform, width, height = ref.crs, ref.transform, ref.width, ref.height
    _require_crs(crs, "Reference raster")
    with rasterio.open(input_path) as src:
        _require_crs(src.crs, "Input raster")
        profile = src.profile.copy()
        profile.update(crs=crs, transform=transform, width=width, height=height)
        result = np.full(
            (src.count, height, width),
            src.nodata if src.nodata is not None else 0,
            dtype=src.dtypes[0],
        )
        valid = np.zeros((src.count, height, width), dtype=np.uint8)
        kwargs = dict(
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=transform,
            dst_crs=crs,
            resampling=Resampling.nearest,
        )
        for band in range(1, src.count + 1):
            reproject(
                src.read(band),
                result[band - 1],
                src_nodata=src.nodata,
                dst_nodata=src.nodata,
                **kwargs,
            )
            reproject(
                src.read_masks(band),
                valid[band - 1],
                src_nodata=0,
                dst_nodata=0,
                **kwargs,
            )
        result[valid == 0] = src.nodata if src.nodata is not None else 0
        descriptions = src.descriptions
        scales, offsets = src.scales, src.offsets
        tags = src.tags()
    return result, profile, valid, descriptions, scales, offsets, tags


def _write_warped(output_path, data):
    result, profile, valid, descriptions, scales, offsets, tags = data
    # GeoTIFF has a dataset-wide mask. Do not mask valid zero-valued pixels.
    with rasterio.open(output_path, "w", **profile) as dst:
        dst.write(result)
        if profile["nodata"] is None and not np.all(valid):
            dst.write_mask(np.all(valid != 0, axis=0).astype("uint8") * 255)
        dst.descriptions = descriptions
        dst.scales = scales
        dst.offsets = offsets
        dst.update_tags(**tags)


def _align(rasters, output_folder, output_suffix):
    if not rasters:
        return False
    if not output_suffix:
        raise ValueError("output_suffix must not be empty")
    os.makedirs(output_folder, exist_ok=True)
    reference = rasters[0]
    outputs = [
        os.path.join(output_folder, _output_path_with_suffix(path, output_suffix))
        for path in rasters
    ]
    if len(set(map(os.path.realpath, outputs))) != len(outputs):
        raise ValueError("Alignment output paths are not unique")
    if set(map(os.path.realpath, outputs)) & set(map(os.path.realpath, rasters)):
        raise ValueError("Alignment output suffix would overwrite an input raster")
    for path, output in zip(rasters, outputs):
        _write_warped(output, _warp_to_reference(path, reference))
    return True


def align_rasters(rasters, source_path, output_suffix, folder_name="Aligned"):
    """Align all rasters to the first raster's CRS, transform, and exact dimensions.

    Outputs use nearest-neighbor resampling and are written to a sibling folder.
    """
    if not rasters:
        return False
    parent_dir = os.path.dirname(os.fspath(source_path).rstrip(os.sep))
    return _align(list(rasters), os.path.join(parent_dir, folder_name), output_suffix)


def align_rasters_in_place(folder_path, output_suffix):
    """Align TIFFs to the first alphabetically sorted raster; write new files beside them."""
    if not output_suffix:
        raise ValueError("output_suffix must not be empty")
    rasters = [
        os.path.join(folder_path, filename)
        for filename in sorted(os.listdir(folder_path))
        if filename.lower().endswith((".tiff", ".tif"))
        and not (
            output_suffix not in (".tif", ".tiff") and filename.endswith(output_suffix)
        )
    ]
    return _align(rasters, folder_path, output_suffix)


def stack_rasters(
    tiff_files, output_tiff, aoi_shapefile=None, chunk_size=None, operation=None
):
    """Sum or average valid, scale/offset-decoded bands across aligned rasters.

    All AOI features are used when clipping. Mismatched grids raise ValueError.
    All-missing cells remain missing (NaN); output uses the raster grid's CRS.
    """
    if not tiff_files:
        raise ValueError("tiff_files must contain at least one raster path")
    if operation not in {"mean", "sum"}:
        raise ValueError("Invalid operation. Choose 'mean' or 'sum'")
    if any(_same_path(path, output_tiff) for path in tiff_files):
        raise ValueError("Output must not overwrite an input raster")

    aoi = gpd.read_file(aoi_shapefile) if aoi_shapefile is not None else None
    if aoi is not None:
        _require_crs(aoi.crs, "AOI")
        if aoi.empty:
            raise ValueError("AOI contains no features")
    raster_arrays = []
    grid = None
    for tiff in tiff_files:
        with rioxarray.open_rasterio(
            tiff, chunks=chunk_size, mask_and_scale=True
        ) as raster:
            candidate = (
                raster.rio.crs,
                raster.rio.transform(),
                raster.rio.width,
                raster.rio.height,
            )
            if grid is None:
                grid = candidate
            elif candidate != grid:
                raise ValueError(
                    "Input rasters must share the same CRS, transform and dimensions"
                )
            if aoi is not None:
                _require_crs(raster.rio.crs, "Raster")
                raster = raster.rio.clip(aoi.geometry, aoi.crs, drop=True)
            raster_arrays.append(
                raster.where(np.isfinite(raster)).astype("float32").load()
            )

    stacked = xr.concat(raster_arrays, dim="band", join="exact")
    if operation == "mean":
        result = stacked.mean(dim="band", skipna=True)
    else:
        result = stacked.sum(dim="band", skipna=True, min_count=1)
    result = result.astype("float32")
    # Keep physical values rather than accidentally reapplying input encoding.
    result.encoding = {}
    for key in ("scale_factor", "add_offset", "_FillValue"):
        result.attrs.pop(key, None)
    if grid[0] is not None:
        result.rio.write_crs(grid[0], inplace=True)
    result.rio.write_nodata(np.nan, inplace=True)
    result.rio.to_raster(output_tiff)
    return output_tiff


def ssm_nan_fix(raster_dir):
    """Update .tiff SSM files in place: cap values above 200 at 255 and halve the others."""
    for filename in sorted(os.listdir(raster_dir)):
        if filename.lower().endswith(".tiff"):
            with rasterio.open(os.path.join(raster_dir, filename), "r+") as dataset:
                for band in range(1, dataset.count + 1):
                    array = dataset.read(band, masked=True)
                    data = array.data.astype(float)
                    valid = ~np.ma.getmaskarray(array) & np.isfinite(data)
                    data[valid & (data > 200)] = 255
                    data[valid & (data != 255)] /= 2
                    dataset.write(data.astype(dataset.dtypes[band - 1]), band)
    return True


def assign_crs(input_tiffs, crs):
    """Assign CRS metadata in place without resampling or changing any bands."""
    if isinstance(input_tiffs, (str, os.PathLike)):
        input_tiffs = [input_tiffs]
    target = CRS.from_epsg(crs)
    outputs = []
    for tiff in input_tiffs:
        with rasterio.open(tiff, "r+") as src:
            src.crs = target
        outputs.append(tiff)
    return outputs


def _clip_geometries(
    raster_path, vector_data, output_path, all_touched, by_extent=False
):
    if _same_path(raster_path, output_path):
        raise ValueError("Input and output raster paths must differ")
    _require_crs(vector_data.crs, "Vector")
    with rasterio.open(raster_path) as src:
        _require_crs(src.crs, "Raster")
        vector_data = vector_data.to_crs(src.crs)
        geometries = (
            [box(*vector_data.total_bounds)] if by_extent else vector_data.geometry
        )
        out_image, out_transform = mask(
            src, geometries, crop=True, all_touched=all_touched, filled=False
        )
        out_meta = src.profile.copy()
        out_meta.update(
            driver="GTiff",
            height=out_image.shape[1],
            width=out_image.shape[2],
            transform=out_transform,
        )
        descriptions, scales, offsets = src.descriptions, src.scales, src.offsets
    with rasterio.open(output_path, "w", **out_meta) as dest:
        dest.write(
            out_image.filled(
                out_meta["nodata"] if out_meta["nodata"] is not None else 0
            )
        )
        if out_meta["nodata"] is None:
            dest.write_mask(
                (~np.ma.getmaskarray(out_image)).all(axis=0).astype("uint8") * 255
            )
        dest.descriptions = descriptions
        dest.scales = scales
        dest.offsets = offsets
    return output_path


def clip_raster_all_pixels(raster_path, vector_path, output_path, all_touched=True):
    """Clip with a vector mask reprojected to the raster CRS, preserving source values."""
    return _clip_geometries(
        raster_path, gpd.read_file(vector_path), output_path, all_touched
    )


def split_raster_bands(file_path, directory_path):
    """Split all bands into single-band GeoTIFFs without modifying the source."""
    os.makedirs(directory_path, exist_ok=True)
    output_paths = []
    with rasterio.open(file_path) as src:
        for band_idx in range(1, src.count + 1):
            name = f"{os.path.splitext(os.path.basename(file_path))[0]}_B{band_idx}.tif"
            output = os.path.join(directory_path, name)
            profile = src.profile.copy()
            profile.update(count=1)
            with rasterio.open(output, "w", **profile) as dst:
                dst.write(src.read(band_idx), 1)
                dst.write_mask(src.read_masks(band_idx))
                dst.descriptions = (src.descriptions[band_idx - 1],)
                dst.scales = (src.scales[band_idx - 1],)
                dst.offsets = (src.offsets[band_idx - 1],)
            output_paths.append(output)
    return output_paths


def _merge_files(paths, output_tif):
    """Mosaic compatible rasters; preserve valid zeroes, masks, and encoding."""
    if any(_same_path(path, output_tif) for path in paths):
        raise ValueError("Mosaic output must not overwrite an input raster")
    with ExitStack() as stack:
        sources = [stack.enter_context(rasterio.open(path)) for path in paths]
        first = sources[0]
        for src in sources[1:]:
            a, b = src.nodata, first.nodata
            same_nodata = a == b or (
                a is not None and b is not None and np.isnan(a) and np.isnan(b)
            )
            if (
                src.crs != first.crs
                or src.dtypes != first.dtypes
                or src.count != first.count
                or not same_nodata
                or src.scales != first.scales
                or src.offsets != first.offsets
            ):
                raise ValueError(
                    "Mosaic inputs must have compatible CRS, bands, dtype, NoData and scaling"
                )
        merge(sources, method="last", dst_path=output_tif)
        with rasterio.open(output_tif, "r+") as dst:
            dst.scales = first.scales
            dst.offsets = first.offsets
            dst.descriptions = first.descriptions
        if first.nodata is None:
            # With no designated NoData sentinel, zeros can be valid. A separate
            # coverage-count mosaic distinguishes gaps from real zero values.
            with tempfile.TemporaryDirectory() as folder:
                counts = os.path.join(folder, "coverage.tif")
                merge(
                    sources, method="count", dtype="uint32", nodata=0, dst_path=counts
                )
                with (
                    rasterio.open(counts) as coverage,
                    rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True),
                ):
                    with rasterio.open(output_tif, "r+") as dst:
                        for _, window in dst.block_windows(1):
                            valid = (coverage.read(window=window) > 0).all(
                                axis=0
                            ).astype("uint8") * 255
                            dst.write_mask(valid, window=window)
    return output_tif


def merge_tiffs(input_dir, output_tif):
    """Mosaic compatible TIFFs, excluding the existing output from the inputs.

    Later files in alphabetical order take priority where valid data overlap.
    """
    tiff_files = sorted(
        path
        for path in glob.glob(os.path.join(input_dir, "*"))
        if path.lower().endswith((".tif", ".tiff")) and not _same_path(path, output_tif)
    )
    if not tiff_files:
        return None
    return _merge_files(tiff_files, output_tif)


def subset_raster_into_parts(input_raster, num_parts):
    """Divide a raster into horizontal strips preserving all bands and georeferencing."""
    with rasterio.open(input_raster) as src:
        if (
            not isinstance(num_parts, (int, np.integer))
            or not 1 <= num_parts <= src.height
        ):
            raise ValueError("num_parts must be between 1 and the raster height")
        part_height = src.height // num_parts
        output_files = []
        for i in range(num_parts):
            top = i * part_height
            height = part_height if i < num_parts - 1 else src.height - top
            window = Window(0, top, src.width, height)
            output_file = f"{os.path.splitext(input_raster)[0]}_part_{i + 1}.tif"
            profile = src.profile.copy()
            profile.update(
                width=src.width, height=height, transform=src.window_transform(window)
            )
            with rasterio.open(output_file, "w", **profile) as dst:
                dst.write(src.read(window=window))
                dst.write_mask(src.dataset_mask(window=window))
                dst.descriptions = src.descriptions
                dst.scales = src.scales
                dst.offsets = src.offsets
            output_files.append(output_file)
    return output_files


def polygonize_raster(
    input_tiff, output_vector=None, layer_name="layer", output_format="Parquet"
):
    """Polygonize connected valid band-1 pixels, writing a DN value per polygon."""
    formats = {
        "GPKG": (".gpkg", "GPKG"),
        "GeoJSON": (".geojson", "GeoJSON"),
        "Parquet": (".parquet", None),
        "Shapefile": (".shp", "ESRI Shapefile"),
        "ESRI Shapefile": (".shp", "ESRI Shapefile"),
    }
    if output_format not in formats:
        raise ValueError(f"Unsupported output format: {output_format}")
    extension, driver = formats[output_format]
    if output_vector is None:
        output_vector = os.path.splitext(input_tiff)[0] + extension
    with rasterio.open(input_tiff) as src:
        data = src.read(1)
        valid = (src.read_masks(1) != 0) & np.isfinite(data)
        if data.dtype not in ("int16", "int32", "uint8", "uint16", "float32"):
            if np.issubdtype(data.dtype, np.integer) and valid.any():
                limits = np.iinfo(np.int32)
                if data[valid].min() < limits.min or data[valid].max() > limits.max:
                    raise ValueError(
                        "Raster values are outside the polygonizer's int32 range"
                    )
            data = data.astype(
                "float32" if np.issubdtype(data.dtype, np.floating) else "int32"
            )
        features = [
            (shape(geometry), value)
            for geometry, value in shapes(data, mask=valid, transform=src.transform)
        ]
        result = gpd.GeoDataFrame(
            {"DN": [value for _, value in features]},
            geometry=[geometry for geometry, _ in features],
            crs=src.crs,
        )
    if driver is None:
        result.to_parquet(output_vector)
    else:
        kwargs = {"layer": layer_name} if driver == "GPKG" else {}
        result.to_file(output_vector, driver=driver, **kwargs)
    return output_vector


def clip_rasters_by_extent(input_folder, output_folder, mask_layer_path):
    """Clip TIFFs to the mask's bounding box, transformed to each raster's CRS."""
    os.makedirs(output_folder, exist_ok=True)
    aoi = gpd.read_file(mask_layer_path)
    _require_crs(aoi.crs, "Mask")
    outputs = []
    for file_name in sorted(os.listdir(input_folder)):
        if file_name.lower().endswith((".tif", ".tiff")) and not os.path.splitext(
            file_name
        )[0].endswith("_clipped"):
            base_name, ext = os.path.splitext(file_name)
            output = os.path.join(output_folder, f"{base_name}_clipped{ext}")
            _clip_geometries(
                os.path.join(input_folder, file_name),
                aoi,
                output,
                all_touched=True,
                by_extent=True,
            )
            outputs.append(output)
    return outputs


def clip_raster_with_vector(raster_file, geojson_directory, output_directory):
    """Clip one raster by every GeoJSON mask in a directory."""
    os.makedirs(output_directory, exist_ok=True)
    outputs = []
    for file_name in sorted(os.listdir(geojson_directory)):
        if file_name.lower().endswith(".geojson"):
            path = os.path.join(geojson_directory, file_name)
            output = os.path.join(
                output_directory, os.path.splitext(file_name)[0] + "_clipped.tif"
            )
            # Preserve the original pixel-center behavior of rioxarray.clip.
            clip_raster_all_pixels(raster_file, path, output, all_touched=False)
            outputs.append(output)
    return outputs


def clip_raster_by_masks(input_raster_path, mask_input, output_folder):
    """Clip one or many TIFFs by one or many Shapefile/GeoJSON masks."""
    input_raster_path, mask_input = os.fspath(input_raster_path), os.fspath(mask_input)
    os.makedirs(output_folder, exist_ok=True)
    if os.path.isdir(input_raster_path):
        rasters = [
            os.path.join(input_raster_path, name)
            for name in sorted(os.listdir(input_raster_path))
            if name.lower().endswith((".tif", ".tiff"))
        ]
    elif os.path.isfile(input_raster_path) and input_raster_path.lower().endswith(
        (".tif", ".tiff")
    ):
        rasters = [input_raster_path]
    else:
        raise ValueError("Invalid raster input.")
    if os.path.isdir(mask_input):
        masks = [
            os.path.join(mask_input, name)
            for name in sorted(os.listdir(mask_input))
            if name.lower().endswith((".shp", ".geojson"))
        ]
    elif os.path.isfile(mask_input) and mask_input.lower().endswith(
        (".shp", ".geojson")
    ):
        masks = [mask_input]
    else:
        raise ValueError("Invalid mask input.")
    outputs = []
    for raster_path in rasters:
        stem = os.path.splitext(os.path.basename(raster_path))[0]
        if "_clipped_by_" in stem:
            continue
        for mask_path in masks:
            mask_name = os.path.splitext(os.path.basename(mask_path))[0]
            output = os.path.join(output_folder, f"{stem}_clipped_by_{mask_name}.tif")
            clip_raster_all_pixels(raster_path, mask_path, output, all_touched=False)
            outputs.append(output)
    return outputs


def clip_raster_to_reference_extent(ground_truth_path, prediction_path):
    """Resample ground truth in place to the prediction grid using nearest neighbor.

    Returns the aligned array and its updated raster profile. The input is
    explicitly replaced only after the new raster has been written successfully.
    """
    data = _warp_to_reference(ground_truth_path, prediction_path)
    # Write a complete temporary dataset in the same directory before replacing
    # the original. GDAL's internal mask avoids an orphaned sidecar file.
    fd, temporary = tempfile.mkstemp(
        suffix=".tif", dir=os.path.dirname(os.path.abspath(ground_truth_path))
    )
    os.close(fd)
    try:
        with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
            _write_warped(temporary, data)
        os.replace(temporary, ground_truth_path)
        # A previous external mask must not override the replacement raster.
        old_mask = os.fspath(ground_truth_path) + ".msk"
        if os.path.exists(old_mask):
            os.remove(old_mask)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    return data[0], data[1]
