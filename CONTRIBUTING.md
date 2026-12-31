# Contributing to pysatgeo

## Development environment

Clone the repository and install the package in editable mode:

```bash
pip install -e ".[test]"
python -m pytest -q
```

For GDAL-specific work, use the Conda environment described in the installation
guide. Earth Engine tests should use mocks for offline testing; live integration
tests require a separately authenticated account.

## Code organization

- `pysatgeo/`: public modules grouped by processing domain.
- `tests/`: tests grouped by the same domain; use tiny generated datasets and
  temporary paths rather than requiring external files.
- `docs/`: installation, usage, and API reference.
- `pyproject.toml`: package metadata and optional dependency groups.

Keep existing public import paths and function signatures compatible.
Test both successful outputs and error cases, and document coordinate systems,
nodata handling, units, and any in-place file modifications.
Avoid introducing a new runtime dependency unless an existing function needs it.

## Pull requests and CodeRabbit

Create a feature branch and open a regular pull request targeting `main`.
Include a concise description, tests run and any limitations. The repository
uses `.coderabbit.yaml` for automated reviews, with shared development
guidance in `AGENTS.md` (also imported by `CLAUDE.md`).

Once the CodeRabbit GitHub App is enabled for this repository, it reviews
new non-draft pull requests. After addressing findings, comment
`@coderabbitai review` to request another review. CodeRabbit does not replace
maintainer review or passing CI; do not merge on a bot's review alone.

## Release checks

```bash
python -m pytest -q
python -m pip install build twine
python -m build
python -m twine check dist/*
```

Install the built wheel in a separate environment and run the public API smoke
tests before publishing. Version numbers must match in `pyproject.toml` (including
bumpversion metadata) and `pysatgeo/__init__.py`. Add release notes to
`CHANGELOG.md` and bump the version only for an explicitly approved release.
Once merged into `main`, the release workflow publishes new stable versions to
PyPI and creates the matching GitHub tag and release automatically.
