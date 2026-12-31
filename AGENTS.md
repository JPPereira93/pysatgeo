# pysatgeo contributor and agent instructions

## Scope and compatibility

pysatgeo is a Python toolkit for local raster and vector processing and Earth
observation workflows. Keep improvements focused on the requested behavior;
prefer small, maintainable fixes over new frameworks or unrelated features.

- Support Python 3.10+ and preserve existing public names, module import paths,
  function signatures, and documented output behavior unless a breaking change
  has been explicitly approved.
- Keep the top-level imports lazy in `pysatgeo/__init__.py`. The current public
  API exposes 61 functions across nine modules; update tests and documentation
  when intentionally adding to that API.
- Use Rasterio, GeoPandas, Shapely, NumPy, pandas, Xarray and other existing
  dependencies where appropriate. Do not make native GDAL bindings or optional
  Earth Engine, NetCDF4 and Dask integrations mandatory for core installation.
- Prefer readable, focused functions and follow the existing module conventions.
  Document public parameters, return values, units, errors and side effects.
  Do not add a runtime dependency without a concrete need.

## Repository map

| Path | Responsibility |
| --- | --- |
| `pysatgeo/raster.py` | Raster I/O, alignment, reprojection, clipping, stacking and mosaics |
| `pysatgeo/raster_analysis.py` | Statistics, normalization, classification, distance and clustering |
| `pysatgeo/vector.py` | Vector CRS, conversion, geometry, rasterization and merging |
| `pysatgeo/terrain.py` | DEM products, IDW and missing-value filling |
| `pysatgeo/sampling.py` | Point generation and raster sampling |
| `pysatgeo/gee.py` | Earth Engine image preparation and tiled exports |
| `pysatgeo/netcdf.py` | NetCDF processing and CSV exports |
| `pysatgeo/ranking.py`, `pysatgeo/styles.py` | AHP ranking and QGIS color ramps |
| `tests/` | Domain-specific regression tests and public API smoke tests |
| `docs/` | MkDocs documentation and runnable examples |
| `pyproject.toml`, `.github/workflows/` | Packaging, CI and release automation |

## Geospatial correctness

- Distinguish assigning a CRS from reprojecting coordinates. Transform masks
  and point data to the target CRS before spatial operations. Check coordinate
  axis order and use suitable projected units for distance and area calculations.
  Do not silently assume a missing CRS.
- Preserve the required raster grid (CRS, affine transform, resolution, extent,
  width and height), band count, dtype, mask and NoData metadata. Check alignment
  before combining grids; select resampling appropriate to the data, using
  nearest neighbor for categorical values.
- Treat valid zero, NoData, masked pixels, NaN and infinity distinctly. Protect
  all-missing arrays, empty inputs and constant ranges. Avoid silent truncation,
  overflow, unintended dtype changes and loss of per-band scale or offset.
- Close datasets and temporary resources, avoid loading entire large rasters
  when a windowed or chunked approach is appropriate, and preserve documented
  in-place behavior. Do not overwrite inputs or outputs unexpectedly.
- Validate impossible requests early (including infeasible sampling), handle
  partial failures explicitly and avoid unbounded retries. Mock authenticated
  services in automated tests; never commit credentials or real user datasets.

## Development and validation

From the repository root, use a virtual environment and run:

```bash
python -m pip install -e ".[test]"
python -m pytest -q
python -m pytest -q tests/test_api.py
```

- Add a regression test for behavior changes. For raster tests use small
  deterministic arrays, `tmp_path` and the fixture in `tests/conftest.py`.
  Exercise values and relevant georeferencing, shape, dtype, NoData and masks,
  plus representative error paths. Use appropriate numerical tolerances.
- Keep core tests offline. Report native-GDAL or optional integration skips
  explicitly, and run affected integration tests with matching dependencies
  when available. Do not remove assertions only to make CI pass.
- For documentation, install `requirements_dev.txt` and run `mkdocs build`.
  Update usage examples and API docs when behavior or dependencies change.
- For packaging changes, build and check both distributions:

```bash
python -m pip install build twine
python -m build
python -m twine check dist/*
```

Install the wheel in a separate environment, check dependencies with
`python -m pip check`, and run smoke tests outside the source checkout.
CI checks Linux, Windows and macOS, including native GDAL and core-wheel jobs.

## GitHub and releases

- Work on a feature branch and open a regular pull request targeting `main`.
  Describe the change, validation results and limitations. Keep generated
  artifacts, environments, datasets and credentials out of commits.
- Create pull requests and post maintainer comments using GitHub CLI authenticated
  as `JPPereira93`, or the maintainer's own signed-in GitHub web session. Do not
  use the ChatGPT Codex Connector for these actions. Check that the pull request
  and comment author is `JPPereira93` and that GitHub reports no acting GitHub
  App (`performed_via_github_app` is null). CodeRabbit should keep its own bot
  identity. If the personal session is unavailable, ask the maintainer to
  authorize GitHub CLI using the official device-login flow; do not fall back
  to the connector or request a personal access token in chat.
- Address actionable CodeRabbit findings and request a new review after fixes
  by commenting `@coderabbitai review`. Do not treat AI review as a substitute
  for test evidence or maintainer review. Merge only with authorization and
  after relevant CI checks and substantive review findings are resolved.
- Do not bump the version for routine development, review or documentation
  changes. An approved stable release updates the version in `pyproject.toml`
  (including bumpversion metadata) and `pysatgeo/__init__.py`, and adds release
  notes to `CHANGELOG.md` before merging.
- The PyPI workflow automatically tests, builds, tags, uploads and creates a
  GitHub release when a new stable version reaches `main`. Never reuse a
  released version or move published tags. Do not publish without approval.
- Never expose tokens or change release permissions, secret handling, or
  automated publishing behavior as an unrelated part of a feature.
