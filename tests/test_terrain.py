"""Tests for terrain command wrappers."""

import pysatgeo


def test_calculate_slope_dispatches_gdaldem(monkeypatch):
    commands = []

    def fake_run(command, **kwargs):
        commands.append((command, kwargs))

    monkeypatch.setattr("pysatgeo.terrain.subprocess.run", fake_run)
    result = pysatgeo.calculate_slope("dem.tif", "slope.tif")
    assert result == {"input_dem": "dem.tif", "output_slope": "slope.tif"}
    assert commands == [
        (["gdaldem", "slope", "dem.tif", "slope.tif", "-compute_edges"], {"check": True})
    ]
