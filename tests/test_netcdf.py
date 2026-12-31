"""Tests for netcdf."""

import pandas as pd

import pysatgeo


def test_extract_year_from_filename_returns_middle_token():
    assert pysatgeo.extract_year_from_filename("chirps_2024_daily.nc") == "2024"



def test_save_to_csv_writes_expected_file(tmp_path):
    save_dir = tmp_path / "csv"
    frame = pd.DataFrame({"value": [1, 2]}, index=pd.to_datetime(["2024-01-01", "2024-01-02"]))

    result = pysatgeo.save_to_csv(frame, "2024", str(save_dir), "precip")

    saved = pd.read_csv(result)
    assert result.endswith("precip_2024_pixel_values.csv")
    assert len(saved) == 2

