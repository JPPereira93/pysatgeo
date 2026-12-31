"""Google Earth Engine utilities."""

from numbers import Integral


def _validate_n(n):
    if not isinstance(n, Integral) or n < 1:
        raise ValueError("n must be a positive integer")


def _bounds(coordinates):
    xs, ys = zip(*coordinates)
    return min(xs), min(ys), max(xs), max(ys)


def split_region(geometry, n):
    """Split an Earth Engine geometry into an `n x n` grid of rectangles."""
    _validate_n(n)
    import ee

    tiles = []
    bounds = geometry.bounds().getInfo()["coordinates"][0]
    x_min, y_min, x_max, y_max = _bounds(bounds)
    width = x_max - x_min
    height = y_max - y_min
    tile_width = width / n
    tile_height = height / n

    for i in range(n):
        for j in range(n):
            x1 = x_min + i * tile_width
            y1 = y_min + j * tile_height
            x2 = x1 + tile_width
            y2 = y1 + tile_height
            tiles.append(ee.Geometry.Rectangle([x1, y1, x2, y2]))

    return tiles


def addNDVI_ee(image):
    """Add an NDVI band to a Sentinel-2 Earth Engine image."""
    ndvi = image.normalizedDifference(["B8", "B4"]).rename("ndvi")
    return image.addBands(ndvi)


def apply_cloud_masks_ee(image):
    """Mask common cloudy Sentinel-2 scene classes using the SCL band."""
    cloud_shadow = image.select("SCL").eq(3)
    cloud_low = image.select("SCL").eq(7)
    cloud_med = image.select("SCL").eq(8)
    cloud_high = image.select("SCL").eq(9)
    cloud_cirrus = image.select("SCL").eq(10)
    cloud_mask = (
        cloud_shadow.add(cloud_low).add(cloud_med).add(cloud_high).add(cloud_cirrus)
    )
    return image.updateMask(cloud_mask.eq(0))


def apply_scale_factor_ee(image):
    """Apply the common Sentinel reflectance scale factor."""
    return image.multiply(0.0001)


def export_tiled_mosaic(
    image,
    aoi,
    out_file,
    scale=500,
    crs="EPSG:4326",
    n=2,
    tmp_dir="tiles_tmp",
    max_attempts=5,
):
    """Export an Earth Engine image in tiles and merge into one raster.

    Each attempt uses a new temporary directory. Tile NoData metadata is
    retained; zero values are not automatically treated as NoData.
    """
    _validate_n(n)
    if not isinstance(max_attempts, Integral) or max_attempts < 1:
        raise ValueError("max_attempts must be a positive integer")
    if scale <= 0:
        raise ValueError("scale must be positive")

    import os
    from tempfile import TemporaryDirectory

    import geemap
    from .raster import _merge_files

    os.makedirs(tmp_dir, exist_ok=True)
    last_error = None
    for attempt in range(max_attempts):
        try:
            with TemporaryDirectory(dir=tmp_dir, prefix="pysatgeo-") as workdir:
                tile_files = []
                for index, tile_geom in enumerate(split_region(aoi, n)):
                    filename = os.path.join(workdir, f"tile_{index}.tif")
                    geemap.ee_export_image(
                        image,
                        filename=filename,
                        scale=scale,
                        region=tile_geom,
                        crs=crs,
                        file_per_band=False,
                    )
                    if not os.path.isfile(filename):
                        raise RuntimeError(
                            f"Earth Engine tile {index} was not exported"
                        )
                    tile_files.append(filename)
                _merge_files(tile_files, out_file)
            return
        except Exception as exc:
            last_error = exc
            print(
                f"Export failed at n={n} (attempt {attempt + 1}/{max_attempts}): {exc}"
            )
            n += 1
    raise RuntimeError("Export failed after maximum attempts.") from last_error
