"""Sampling and point-generation helpers."""

import geopandas as gpd
import numpy as np
import rasterio
import shapely.geometry as sg


def _check_points(points):
    if (
        not points.geometry.geom_type.eq("Point").all()
        or points.geometry.is_empty.any()
    ):
        raise ValueError("Input geometries must be non-empty points")


def get_raster_values(input_raster_path, input_points):
    """Sample band 1 at points, transforming their CRS to the raster CRS.

    Points outside the raster or on NoData cells return NaN.
    """
    _check_points(input_points)
    with rasterio.open(input_raster_path) as raster:
        if raster.crs is None or input_points.crs is None:
            raise ValueError("Raster and point data must both have a CRS")
        points = input_points.to_crs(raster.crs)
        coordinates = [(point.x, point.y) for point in points.geometry]
        values = []
        for (x, y), sample in zip(
            coordinates, raster.sample(coordinates, indexes=1, masked=True)
        ):
            row, col = raster.index(x, y)
            value = sample[0]
            if not (0 <= row < raster.height and 0 <= col < raster.width):
                values.append(float("nan"))
            elif np.ma.is_masked(value) or not np.isfinite(value):
                values.append(float("nan"))
            else:
                values.append(value.item())
        return values


def generate_points_within_polygon(polygon, spacing, crs="EPSG:32629"):
    """Generate regularly spaced interior points; spacing is in CRS units."""
    if not np.isfinite(spacing) or spacing <= 0:
        raise ValueError("spacing must be positive")
    if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
        raise ValueError("polygon must be a non-empty valid area")
    minx, miny, maxx, maxy = polygon.bounds
    x_coords = np.arange(minx, maxx, spacing)
    y_coords = np.arange(miny, maxy, spacing)
    points = [sg.Point(x, y) for x in x_coords for y in y_coords]
    points_within_polygon = [point for point in points if polygon.contains(point)]

    points_gdf = gpd.GeoDataFrame(geometry=points_within_polygon, crs=crs)
    points_gdf["fire_ocurrence"] = 1
    return points_gdf


def generate_points_outside_polygons(
    fire_polygons, existing_points_gdf, boundary_gdf, spacing=500
):
    """Sample points outside buffered polygons; spacing uses the fire CRS units.

    The output has the fire polygons' CRS and one point per existing point.
    Raises ValueError if there is no available sampling area.
    """
    if not np.isfinite(spacing) or spacing < 0:
        raise ValueError("spacing must be non-negative")
    if fire_polygons.crs is None or boundary_gdf.crs is None:
        raise ValueError("Fire polygons and boundary must have a CRS")
    if fire_polygons.crs.is_geographic and spacing:
        raise ValueError("Buffering requires a projected CRS")
    target_count = len(existing_points_gdf)
    if target_count == 0:
        return gpd.GeoDataFrame(
            {"fire_ocurrence": []}, geometry=[], crs=fire_polygons.crs
        )

    boundary = boundary_gdf.to_crs(fire_polygons.crs).geometry.union_all()
    excluded = fire_polygons.geometry.buffer(spacing).union_all()
    available = boundary.difference(excluded)
    if available.is_empty or available.area <= 0:
        raise ValueError("No available sampling area outside buffered polygons")

    # Sample components proportional to area to avoid repeated rejection across
    # large empty regions separating disjoint polygons.
    def polygon_parts(geometry):
        if geometry.geom_type == "Polygon" and geometry.area > 0:
            yield geometry
        elif hasattr(geometry, "geoms"):
            for part in geometry.geoms:
                yield from polygon_parts(part)

    polygons = list(polygon_parts(available))
    areas = np.array([part.area for part in polygons])
    if not len(polygons) or not np.isfinite(areas).all():
        raise ValueError("No valid polygonal sampling area")
    probabilities = areas / areas.sum()
    outside_points = []
    max_attempts = max(10000, target_count * 1000)
    attempts = 0
    while len(outside_points) < target_count:
        polygon = polygons[np.random.choice(len(polygons), p=probabilities)]
        minx, miny, maxx, maxy = polygon.bounds
        while attempts < max_attempts:
            attempts += 1
            point = sg.Point(
                np.random.uniform(minx, maxx), np.random.uniform(miny, maxy)
            )
            if polygon.contains(point):
                outside_points.append(point)
                break
        else:
            raise RuntimeError(
                "Unable to sample requested points within the attempt limit"
            )

    points_gdf = gpd.GeoDataFrame(geometry=outside_points, crs=fire_polygons.crs)
    points_gdf["fire_ocurrence"] = 0
    return points_gdf
