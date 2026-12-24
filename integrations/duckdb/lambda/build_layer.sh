#!/bin/bash
set -euo pipefail

# =============================================================================
# DuckDB Lambda Layer Builder
# =============================================================================
# Builds a Lambda Layer containing DuckDB + httpfs extension for Python 3.12
# on arm64 (Graviton). Uses Docker when its daemon is running; otherwise downloads the
# prebuilt manylinux aarch64 wheel (no Docker needed; this is the path run on 2026-12-24).
# The httpfs extension is NOT bundled: the handler runs INSTALL httpfs at cold start,
# so the function needs outbound internet access (see README).
#
# Output: layer.zip (ready to upload to S3 and deploy)
#
# Usage:
#   ./build_layer.sh [--output-dir ./dist] [--duckdb-version 2.0.1]
# =============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTPUT_DIR="${SCRIPT_DIR}/../dist"
DUCKDB_VERSION="2.0.1"
LAYER_NAME="duckdb-layer"

while [[ $# -gt 0 ]]; do
  case $1 in
    --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
    --duckdb-version) DUCKDB_VERSION="$2"; shift 2 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

mkdir -p "${OUTPUT_DIR}"

echo "============================================"
echo "DuckDB Lambda Layer Builder"
echo "============================================"
echo "DuckDB version: ${DUCKDB_VERSION}"
echo "Output:         ${OUTPUT_DIR}/${LAYER_NAME}.zip"
echo ""

# Check if Docker is available and its daemon is running
if command -v docker &>/dev/null && docker info &>/dev/null; then
  echo "🐳 Building with Docker (arm64 compatible)..."

  docker run --rm \
    --platform linux/arm64 \
    -v "${OUTPUT_DIR}:/output" \
    public.ecr.aws/lambda/python:3.12-arm64 \
    bash -c "
      pip install duckdb==${DUCKDB_VERSION} --target /tmp/python/lib/python3.12/site-packages/ --quiet
      cd /tmp && zip -r /output/${LAYER_NAME}.zip python/ -x '*.pyc' -x '*/__pycache__/*'
      echo 'Layer size:' \$(du -sh /output/${LAYER_NAME}.zip | cut -f1)
    "

  echo "✅ Layer built: ${OUTPUT_DIR}/${LAYER_NAME}.zip"

else
  echo "ℹ  Docker not available. Downloading the prebuilt aarch64 wheel (cp312, manylinux)..."
  echo ""
  BUILD_DIR=$(mktemp -d)
  mkdir -p "${BUILD_DIR}/python" "${BUILD_DIR}/wheel"
  pip3 download "duckdb==${DUCKDB_VERSION}" \
    --platform manylinux_2_28_aarch64 --python-version 3.12 \
    --only-binary=:all: --no-deps -d "${BUILD_DIR}/wheel" --quiet
  unzip -q "${BUILD_DIR}"/wheel/duckdb-*.whl -d "${BUILD_DIR}/python"
  (cd "${BUILD_DIR}" && zip -qr "${OUTPUT_DIR}/${LAYER_NAME}.zip" python/ -x "*.pyc" -x "*/__pycache__/*")
  rm -rf "${BUILD_DIR}"
  echo "✅ Layer built: ${OUTPUT_DIR}/${LAYER_NAME}.zip"
fi

# Show layer size
LAYER_SIZE=$(du -sh "${OUTPUT_DIR}/${LAYER_NAME}.zip" | cut -f1)
echo "   Size: ${LAYER_SIZE}"
echo ""
echo "Next step: Upload to S3"
echo "  aws s3 cp ${OUTPUT_DIR}/${LAYER_NAME}.zip s3://<bucket>/layers/${LAYER_NAME}-dev.zip"
