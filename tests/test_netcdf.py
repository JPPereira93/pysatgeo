"""Tests for netcdf."""

import pandas as pd

import pysatgeo


def test_extract_year_from_filename_returns_middle_token():
    assert pysatgeo.extract_year_from_filename("chirps_2024_daily.nc") == "2024"


def test_save_to_csv_writes_expected_file(tmp_path):
    save_dir = tmp_path / "csv"
    frame = pd.DataFrame(
        {"value": [1, 2]}, index=pd.to_datetime(["2024-01-01", "2024-01-02"])
    )

    result = pysatgeo.save_to_csv(frame, "2024", str(save_dir), "precip")

    saved = pd.read_csv(result)
    assert result.endswith("precip_2024_pixel_values.csv")
    assert len(saved) == 2


def test_process_netcdf_transposes_dimensions_and_keeps_missing_cells(tmp_path):
    import numpy as np
    import xarray as xr

    source = tmp_path / "rain_2024_daily.nc"
    # x, time, y order on purpose; y coordinates are descending.
    dataset = xr.Dataset(
        {"rain": (("x", "time", "y"), np.array([[[1.0, 2.0]], [[3.0, np.nan]]]))},
        coords={
            "x": [10.0, 11.0],
            "y": [2.0, 1.0],
            "time": pd.to_datetime(["2024-01-01"]),
        },
    )
    dataset.to_netcdf(source, engine="scipy")
    result = pysatgeo.process_netcdf(source, "rain")
    assert list(result.columns) == [
        "rain (1.00, 10.00)",
        "rain (1.00, 11.00)",
        "rain (2.00, 10.00)",
        "rain (2.00, 11.00)",
    ]
    assert result.iloc[0, 0] == 2
    assert np.isnan(result.iloc[0, 1])
    assert result.iloc[0, 2:].tolist() == [1, 3]
    assert len(pysatgeo.process_all_netcdfs(tmp_path, tmp_path / "csv", "rain")) == 1


def test_process_netcdf_legacy_band_dimension(tmp_path):
    import numpy as np
    import xarray as xr

    source = tmp_path / "rain_2024.nc"
    xr.Dataset(
        {"rain": (("band", "y", "x"), np.array([[[1.0]]]))},
        coords={"band": pd.to_datetime(["2024-01-01"]), "y": [1.0], "x": [2.0]},
    ).to_netcdf(source, engine="scipy")
    result = pysatgeo.process_netcdf(source, "rain")
    assert result.iloc[0, 0] == 1
