# Changelog

## Unreleased

- Keep the existing public API and processing modules.
- Separate direct GDAL requirements and optional Earth Engine, NetCDF4 and
  Dask integrations from the core pip installation.
- Declare runtime dependencies in package metadata and align the Python minimum
  with the dependency and CI requirements.
- Organize tests by processing domain and expand public API smoke tests.
- Clarify installation, quick-start examples, and release checks.

## 1.0.0 (2026-06-20)

- Cleaned up the package structure and exposed public functions through lazy
  top-level imports.
- See the [GitHub release](https://github.com/JPPereira93/pysatgeo/releases/tag/v1.0.0).
