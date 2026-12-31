"""NetCDF extraction and tabular export utilities."""

import os

import numpy as np
import pandas as pd
import xarray as xr


def extract_year_from_filename(filename):
    """Extract the year token from a NetCDF file name."""
    tokens = os.path.basename(filename).split("_")
    if len(tokens) < 2:
        raise ValueError("NetCDF filename must contain an underscore-delimited year")
    return tokens[1]


def process_netcdf(netcdf_file, var_name):
    """Convert a time/band, y, x NetCDF variable to a date-indexed pixel table.

    The output retains the original two-decimal coordinate labels; if rounding
    makes locations indistinguishable, use additional precision for those labels.
    """
    with xr.open_dataset(netcdf_file) as dataset:
        if var_name not in dataset:
            raise ValueError(f"Variable {var_name!r} not found in dataset")
        data = dataset[var_name]
        if "time" not in data.dims and "band" in data.dims:
            data = data.rename({"band": "time"})
        if set(data.dims) != {"time", "y", "x"}:
            raise ValueError(
                "NetCDF variable must have time (or band), y and x dimensions"
            )
        data = data.transpose("time", "y", "x").sortby("y").sortby("x")
        dates = pd.to_datetime(data["time"].values)
        x_coords = data["x"].values
        y_coords = data["y"].values
        values = data.values.reshape(len(dates), len(y_coords) * len(x_coords))
    pairs = [(lat, lon) for lat in y_coords for lon in x_coords]
    if len(set(pairs)) != len(pairs):
        raise ValueError("Spatial coordinate values must be unique")
    labels = [f"{var_name} ({lat:.2f}, {lon:.2f})" for lat, lon in pairs]
    if len(set(labels)) != len(labels):
        labels = [f"{var_name} ({lat!s}, {lon!s})" for lat, lon in pairs]
    frame = pd.DataFrame(
        values, index=pd.DatetimeIndex(dates, name="Date"), columns=labels
    )
    # Keep prior pivot-table behavior for repeated timestamps.
    if frame.index.has_duplicates:
        frame = frame.groupby(level=0).first()
    return frame.sort_index()


def process_all_netcdfs(netcdf_dir, save_dir, var_name, base_filename=None):
    """Process all NetCDF files in a folder and export one CSV per file."""
    output_paths = []
    output_prefix = base_filename or var_name
    files = [
        name for name in sorted(os.listdir(netcdf_dir)) if name.lower().endswith(".nc")
    ]
    years = [extract_year_from_filename(name) for name in files]
    if len(set(years)) != len(years):
        raise ValueError(
            "Input filenames contain duplicate years; CSV outputs would collide"
        )
    for filename, year in zip(files, years):
        frame = process_netcdf(os.path.join(netcdf_dir, filename), var_name)
        output_paths.append(save_to_csv(frame, year, save_dir, output_prefix))
    return output_paths


def save_to_csv(pivot_df, year, save_dir, base_filename):
    """Write a processed NetCDF table to CSV and return the output path."""
    os.makedirs(save_dir, exist_ok=True)
    csv_file = os.path.join(save_dir, f"{base_filename}_{year}_pixel_values.csv")
    pivot_df.to_csv(csv_file, index=True)
    return csv_file
