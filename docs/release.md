# Release guide

This page documents how h3lib is released to GitHub, PyPI, and conda-forge.
Version is defined in `pyproject.toml` and `src/h3lib/__init__.py` (keep them in
sync).

## 1. Tag and GitHub release

Pushing a `v*` tag triggers `.github/workflows/release.yml`, which builds the
sdist + wheel and creates a GitHub Release with the artifacts attached.

```bash
git checkout main && git pull
# bump version in pyproject.toml and src/h3lib/__init__.py, update docs/changelog.md
git commit -am "Release vX.Y.Z"
git tag -a vX.Y.Z -m "h3lib X.Y.Z"
git push origin main --follow-tags
```

## 2. Build locally

```bash
pip install build twine
rm -rf dist build
python -m build            # -> dist/h3lib-X.Y.Z-py3-none-any.whl and .tar.gz
twine check dist/*
```

## 3. Publish to PyPI

Requires a PyPI API token (`__token__` username).

```bash
export TWINE_USERNAME=__token__
export TWINE_PASSWORD=pypi-...        # or: twine upload --token pypi-...
twine upload dist/*
# TestPyPI first (optional):
twine upload --repository testpypi dist/*
```

After upload, `pip install h3lib` and `pip install "h3lib[mongodb]"` work.

## 4. Publish to conda (conda-forge)

h3lib is a pure-Python `noarch` package. A ready recipe lives in
`recipe/meta.yaml` (with the sdist sha256 filled in at release time).

1. Fork `conda-forge/staged-recipes`, copy `recipe/` into
   `recipes/h3lib/`, update `version`, `url`, and `sha256`.
2. Open a pull request; conda-forge CI lints and builds it.
3. After merge, the `h3lib` feedstock is created. Subsequent releases are made by
   opening a PR against the feedstock (or via `regro-cf-autotick-bot`).

To build the recipe locally for validation:

```bash
conda install -y conda-build
conda build recipe/ --no-anaconda-upload
```

## Optional extras

`h3lib[mongodb]`, `h3lib[postgres]`, `h3lib[mysql]`, `h3lib[mongo]`,
`h3lib[redis]`, `h3lib[all]`, `h3lib[dev]`. The conda `run` deps intentionally
include only the core (`h3`, `duckdb`); optional DB drivers are installed by the
user as needed.