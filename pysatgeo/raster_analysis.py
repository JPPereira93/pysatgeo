"""Raster analysis, normalization, and clustering helpers."""

import os

from mapclassify import NaturalBreaks
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from scipy.ndimage import distance_transform_edt
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score


def _read_valid(src, all_bands=False):
    """Return floating-point values and a finite, unmasked validity mask."""
    data = src.read(masked=True) if all_bands else src.read(1, masked=True)
    values = np.asarray(data.data, dtype=np.float64)
    valid = ~np.ma.getmaskarray(data) & np.isfinite(values)
    return values, valid


def _float_output(path, data, profile, nodata=np.nan):
    """Write float32 output, replacing invalid values with the output sentinel."""
    profile = profile.copy()
    profile.update(
        dtype="float32", count=data.shape[0] if data.ndim == 3 else 1, nodata=nodata
    )
    output = np.where(np.isfinite(data), data, nodata).astype("float32")
    with rasterio.open(path, "w", **profile) as dst:
        if output.ndim == 2:
            dst.write(output, 1)
        else:
            dst.write(output)
    return path


def distance_matrix(input_raster_path, output_raster_path, target_value=1):
    """Calculate Euclidean distance in pixels to the nearest valid target cell."""
    with rasterio.open(input_raster_path) as src:
        raster_data, valid = _read_valid(src)
        meta = src.profile

    target_cells = valid & (raster_data == target_value)
    if not target_cells.any():
        raise ValueError("No valid target cells found in raster")
    distance = distance_transform_edt(~target_cells)
    distance[~valid] = np.nan
    return _float_output(output_raster_path, distance, meta)


def reclassify_raster(input_raster_path):
    """Classify positive, valid band-1 values into five equal intervals (1–5)."""
    base, ext = os.path.splitext(input_raster_path)
    output_raster_path = f"{base}_ebreaks_reclassified{ext}"
    with rasterio.open(input_raster_path) as src:
        values, valid = _read_valid(src)
        profile = src.profile
    valid &= values > 0
    result = np.full(values.shape, np.nan)
    if valid.any():
        minimum, maximum = values[valid].min(), values[valid].max()
        if minimum == maximum:
            result[valid] = 1
        else:
            result[valid] = np.minimum(
                5, np.floor((values[valid] - minimum) / (maximum - minimum) * 5) + 1
            )
    return _float_output(output_raster_path, result, profile)


def reclassify_raster_nbreaks(input_raster_path, accept_zero_as_min=False):
    """Classify valid band-1 values with up to five Jenks natural breaks."""
    base, ext = os.path.splitext(input_raster_path)
    output_raster_path = f"{base}_nbreaks_reclassified{ext}"
    with rasterio.open(input_raster_path) as src:
        values, valid = _read_valid(src)
        profile = src.profile
    if not accept_zero_as_min:
        valid &= values > 0
    result = np.full(values.shape, np.nan)
    if valid.any():
        unique = np.unique(values[valid]).size
        result[valid] = (
            1 if unique == 1 else NaturalBreaks(values[valid], k=min(5, unique)).yb + 1
        )
    return _float_output(output_raster_path, result, profile)


def set_nodata_value(input_raster_path, nodata_value):
    """Set dataset-wide NoData metadata in place without modifying pixel values."""
    with rasterio.open(input_raster_path, "r+") as src:
        for dtype in src.dtypes:
            dt = np.dtype(dtype)
            if np.issubdtype(dt, np.integer):
                limits = np.iinfo(dt)
                if nodata_value is not None and (
                    not np.isfinite(nodata_value)
                    or nodata_value != int(nodata_value)
                    or not limits.min <= nodata_value <= limits.max
                ):
                    raise ValueError(f"NoData value is not representable in {dtype}")
        src.nodata = nodata_value
    return input_raster_path


def normalize_raster(input_tiffs):
    """Min-max scale all valid values per file to [0, 1]; invalid cells stay NaN."""
    output_paths = []
    for input_tiff in input_tiffs:
        with rasterio.open(input_tiff) as src:
            values, valid = _read_valid(src, all_bands=True)
            profile = src.profile
        result = np.full(values.shape, np.nan)
        if valid.any():
            minimum, maximum = values[valid].min(), values[valid].max()
            result[valid] = (
                (values[valid] - minimum) / (maximum - minimum)
                if maximum != minimum
                else 0
            )
        base, ext = os.path.splitext(input_tiff)
        output_paths.append(_float_output(f"{base}_normalized{ext}", result, profile))
    return output_paths


def normalize_raster_fixed_scale(
    input_raster_path, output_normalized_raster_path, fixed_min, fixed_max
):
    """Scale valid band-1 values by a fixed range, without clipping outliers."""
    if not np.isfinite([fixed_min, fixed_max]).all() or fixed_max < fixed_min:
        raise ValueError(
            "fixed_min and fixed_max must define a finite increasing range"
        )
    with rasterio.open(input_raster_path) as src:
        values, valid = _read_valid(src)
        profile = src.profile
    result = np.full(values.shape, np.nan)
    result[valid] = (
        (values[valid] - fixed_min) / (fixed_max - fixed_min)
        if fixed_max != fixed_min
        else 0
    )
    return _float_output(output_normalized_raster_path, result, profile)


def invert_raster_values(input_raster_path, output_raster_path):
    """Invert valid band-1 values using max(valid values) - value."""
    with rasterio.open(input_raster_path) as src:
        values, valid = _read_valid(src)
        profile = src.profile
    result = np.full(values.shape, np.nan)
    if valid.any():
        result[valid] = values[valid].max() - values[valid]
    return _float_output(output_raster_path, result, profile)


def process_kmeans(input_raster, n_clusters=None, verbose=True):
    """Cluster valid band-1 values; labels start at 1 and NoData is label 0."""
    with rasterio.open(input_raster) as src:
        values, valid = _read_valid(src)
        raster_meta = src.profile
    if not isinstance(n_clusters, (int, np.integer)) or n_clusters < 1:
        raise ValueError("n_clusters must be a positive integer")
    raster_valid = values[valid]
    if not raster_valid.size:
        raise ValueError("No valid data points found for clustering.")
    if np.unique(raster_valid).size < n_clusters:
        raise ValueError("n_clusters exceeds the number of unique valid values")
    kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    cluster_labels = kmeans.fit_predict(raster_valid.reshape(-1, 1))
    cluster_ranges = [
        (
            cluster + 1,
            float(raster_valid[cluster_labels == cluster].mean()),
            int(np.count_nonzero(cluster_labels == cluster)),
        )
        for cluster in range(n_clusters)
        if np.any(cluster_labels == cluster)
    ]
    clustered_raster = np.zeros(values.shape, dtype=np.int32)
    clustered_raster[valid] = cluster_labels + 1
    raster_meta.update(dtype="int32", count=1, nodata=0)
    if verbose and not valid.all():
        print(f"Excluded {valid.size - valid.sum()} invalid raster cells")
    return clustered_raster, raster_meta, cluster_ranges


def relabel_clusters(cluster_ranges):
    """Relabel cluster identifiers by ascending mean value."""
    sorted_means = sorted(cluster_ranges, key=lambda item: item[1])
    return {
        old_cluster_id: new_index + 1
        for new_index, (old_cluster_id, _mean_value, _count) in enumerate(sorted_means)
    }


def process_directory(
    input_directory, output_directory, n_clusters=None, process_single_file=False
):
    """Apply KMeans clustering and relabeling to one raster or a whole directory."""
    os.makedirs(output_directory, exist_ok=True)
    if process_single_file:
        raster_paths = [input_directory] if os.path.isfile(input_directory) else []
    else:
        raster_paths = [
            os.path.join(input_directory, filename)
            for filename in sorted(os.listdir(input_directory))
            if filename.lower().endswith((".tiff", ".tif"))
            and not os.path.splitext(filename)[0].endswith("_relabeled")
        ]
    if not raster_paths:
        raise ValueError("No valid raster files found to process.")

    output_paths = []
    for input_raster in raster_paths:
        clustered_raster, raster_meta, cluster_ranges = process_kmeans(
            input_raster, n_clusters
        )
        labels = relabel_clusters(cluster_ranges)
        result = clustered_raster.copy()
        for old_label, new_label in labels.items():
            result[clustered_raster == old_label] = new_label
        filename = os.path.basename(input_raster)
        stem, ext = os.path.splitext(filename)
        output_raster = os.path.join(output_directory, f"{stem}_relabeled{ext}")
        with rasterio.open(output_raster, "w", **raster_meta) as dst:
            dst.write(result, 1)
        output_paths.append(output_raster)
    return output_paths


def convert_raster_to_integers(input_tiff, output_tiff):
    """Round valid raster values and write signed int32, reserving its minimum for NoData."""
    with rasterio.open(input_tiff) as src:
        values, valid = _read_valid(src, all_bands=True)
        profile = src.profile
    rounded = np.rint(values[valid])
    limits = np.iinfo(np.int32)
    if np.any((rounded <= limits.min) | (rounded > limits.max)):
        raise ValueError("Rounded values exceed the supported int32 range")
    result = np.full(values.shape, limits.min, dtype=np.int32)
    result[valid] = rounded.astype(np.int32)
    profile.update(dtype="int32", nodata=limits.min)
    with rasterio.open(output_tiff, "w", **profile) as dst:
        dst.write(result)
    return output_tiff


def plot_silhouette_scores(data, k_range=None):
    """Plot silhouette scores for valid KMeans cluster counts."""
    data = np.asarray(data, dtype=float)
    if data.ndim == 1:
        data = data.reshape(-1, 1)
    if data.ndim != 2 or not np.isfinite(data).all():
        raise ValueError("data must be a finite two-dimensional array")
    upper = min(len(data) - 1, len(np.unique(data, axis=0)))
    counts = list(range(2, min(10, upper) + 1)) if k_range is None else list(k_range)
    if not counts or any(
        not isinstance(k, (int, np.integer)) or not 2 <= k <= upper for k in counts
    ):
        raise ValueError(
            "Cluster counts must be between 2 and the valid silhouette limit"
        )
    scores = []
    for k in counts:
        labels = KMeans(n_clusters=k, random_state=42, n_init=10).fit_predict(data)
        scores.append(silhouette_score(data, labels))
    plt.figure()
    plt.plot(counts, scores, "b*-")
    plt.grid(True)
    plt.xlabel("Number of Clusters (K)")
    plt.ylabel("Silhouette Score")
    plt.title("Silhouette Score vs. Number of Clusters")
    plt.show()


def process_raster_for_silhouette(input_raster, k_range=None):
    """Pass finite, unmasked raster values to the silhouette plotter."""
    with rasterio.open(input_raster) as src:
        values, valid = _read_valid(src, all_bands=True)
    plot_silhouette_scores(values[valid].reshape(-1, 1), k_range=k_range)


def remove_outliers(input_tiff, output_tiff, no_data_value=-9999):
    """Mask per-file IQR outliers, excluding existing NoData and nonfinite values."""
    if not (np.isfinite(no_data_value) or np.isnan(no_data_value)):
        raise ValueError("no_data_value must be finite or NaN")
    with rasterio.open(input_tiff) as src:
        values, valid = _read_valid(src, all_bands=True)
        profile = src.profile
    if np.isfinite(no_data_value):
        valid &= values != no_data_value
    result = np.full(values.shape, np.nan)
    if valid.any():
        q1, q3 = np.percentile(values[valid], [25, 75])
        iqr = q3 - q1
        keep = valid & (values >= q1 - 1.5 * iqr) & (values <= q3 + 1.5 * iqr)
        result[keep] = values[keep]
    _float_output(output_tiff, result, profile, no_data_value)
    return {"input_tiff": input_tiff, "output_tiff": output_tiff}
