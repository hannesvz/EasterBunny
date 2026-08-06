#!/usr/bin/env bash
# Build the Lambda deployment package into build/package:
#   - pip-installs requirements.txt for the Lambda platform (py3.9, manylinux x86_64)
#   - copies the app source (../src) in alongside the dependencies
# Run this before `tofu plan` / `tofu apply`; data.archive_file zips build/package.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/../src"
PKG="$HERE/build/package"

echo ">> cleaning $PKG"
rm -rf "$PKG"
mkdir -p "$PKG"

echo ">> installing dependencies for the Lambda platform"
python3 -m pip install \
  -r "$HERE/requirements.txt" \
  --platform manylinux2014_x86_64 \
  --python-version 3.13 \
  --implementation cp \
  --only-binary=:all: \
  --target "$PKG"

echo ">> copying app source"
cp "$SRC"/*.py "$PKG"/
# HTML (homepage/installed) is served statically from S3+CloudFront, not the Lambda.

echo ">> done. package staged at $PKG"
