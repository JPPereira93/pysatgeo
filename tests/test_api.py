"""Tests for api."""

import importlib
import subprocess
import sys

import pysatgeo


def test_package_has_version():
    assert isinstance(pysatgeo.__version__, str)
    assert pysatgeo.__version__



def test_top_level_exports_are_available():
    assert callable(pysatgeo.reproject_clip_resample_tiff)
    assert callable(pysatgeo.assign_crs_to_vector)
    assert callable(pysatgeo.normalize_custom_ranking)



def test_raster_module_imports():
    raster = importlib.import_module("pysatgeo.raster")
    assert hasattr(raster, "stack_rasters")



def test_vector_module_imports():
    vector = importlib.import_module("pysatgeo.vector")
    assert hasattr(vector, "assign_crs_to_vector")



def test_all_public_exports_resolve():
    """Every documented public module and function remains importable."""
    for name in pysatgeo.__all__:
        assert getattr(pysatgeo, name) is not None, name


def test_import_is_lazy():
    """A plain package import does not initialize geospatial dependencies."""
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, pysatgeo; "
            "assert not {'rasterio', 'geopandas', 'osgeo', 'ee', 'geemap'} "
            ".intersection(sys.modules)",
        ],
        check=True,
    )
