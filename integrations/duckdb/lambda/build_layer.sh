#!/bin/bash
set -euo pipefail

# =============================================================================
# DuckDB Lambda Layer Builder
# =============================================================================
# Builds a Lambda Layer containing DuckDB for Python 3.12 on arm64 (Graviton).
# Uses Docker when its daemon is running; otherwise downloads the prebuilt
# manylinux aarch64 wheel (no Docker needed; this is the path run on 2026-12-24).
#
# Extensions. By default the layer carries no extension, and handler.py runs
# INSTALL httpfs / INSTALL aws at cold start (the function then needs outbound
# internet access and the download is not pinned). With --bundle-extensions the
# script also downloads httpfs and aws for the same DuckDB version and
# linux_arm64 from the core extension repository, decompresses them into
#   duckdb_extensions/v<version>/linux_arm64/<name>.duckdb_extension
# inside the layer (mounted at /opt/duckdb_extensions), and prints their
# SHA-256. handler.py then runs SET extension_directory and LOAD only.
# Fails closed: the SHA-256 of each download must match its line in extensions.sha256, and a
# DuckDB version, platform or extension with no line stops the script. Pass --allow-unpinned
# to bundle a version that has no pin yet (the script prints the hashes to add to the file).
#
# URL pattern of the core repository (http://extensions.duckdb.org is the
# repository address in the DuckDB documentation, "Installing Extensions"):
#   https://extensions.duckdb.org/v<duckdb version>/<platform>/<name>.duckdb_extension.gz
#
# Output: duckdb-layer.zip (ready to upload to S3 and deploy)
#
# Usage:
#   ./build_layer.sh [--output-dir ./dist] [--duckdb-version 2.0.1] [--bundle-extensions]
#                    [--allow-unpinned]
# =============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTPUT_DIR="${SCRIPT_DIR}/../dist"
DUCKDB_VERSION="2.0.1"
LAYER_NAME="duckdb-layer"
BUNDLE_EXTENSIONS=false
ALLOW_UNPINNED=false
EXTENSION_PLATFORM="linux_arm64"
EXTENSION_NAMES=(httpfs aws)
EXTENSION_REPO="https://extensions.duckdb.org"
PINS_FILE="${SCRIPT_DIR}/extensions.sha256"

while [[ $# -gt 0 ]]; do
  case $1 in
    --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
    --duckdb-version) DUCKDB_VERSION="$2"; shift 2 ;;
    --bundle-extensions) BUNDLE_EXTENSIONS=true; shift ;;
    --allow-unpinned) ALLOW_UNPINNED=true; shift ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

mkdir -p "${OUTPUT_DIR}"
OUTPUT_DIR="$(cd "${OUTPUT_DIR}" && pwd)"

sha256_of() {
  if command -v sha256sum &>/dev/null; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

echo "============================================"
echo "DuckDB Lambda Layer Builder"
echo "============================================"
echo "DuckDB version:     ${DUCKDB_VERSION}"
echo "Bundle extensions:  ${BUNDLE_EXTENSIONS}"
echo "Output:             ${OUTPUT_DIR}/${LAYER_NAME}.zip"
echo ""

BUILD_DIR=$(mktemp -d)
trap 'rm -rf "${BUILD_DIR}"' EXIT
mkdir -p "${BUILD_DIR}/python"

# --- Step 1: DuckDB Python package ---
if command -v docker &>/dev/null && docker info &>/dev/null; then
  echo "Building the Python package with Docker (arm64)..."
  docker run --rm \
    --platform linux/arm64 \
    --entrypoint /bin/bash \
    -v "${BUILD_DIR}:/output" \
    public.ecr.aws/lambda/python:3.12-arm64 \
    -c "pip install duckdb==${DUCKDB_VERSION} --target /output/python/lib/python3.12/site-packages/ --quiet && chown -R $(id -u):$(id -g) /output"
else
  echo "Docker not available. Downloading the prebuilt aarch64 wheel (cp312, manylinux)..."
  mkdir -p "${BUILD_DIR}/wheel"
  pip3 download "duckdb==${DUCKDB_VERSION}" \
    --platform manylinux_2_28_aarch64 --python-version 3.12 \
    --only-binary=:all: --no-deps -d "${BUILD_DIR}/wheel" --quiet
  unzip -q "${BUILD_DIR}"/wheel/duckdb-*.whl -d "${BUILD_DIR}/python"
  rm -rf "${BUILD_DIR}/wheel"
fi

# --- Step 2 (optional): bundle pinned extensions ---
if [[ "${BUNDLE_EXTENSIONS}" == "true" ]]; then
  EXT_DIR="${BUILD_DIR}/duckdb_extensions/v${DUCKDB_VERSION}/${EXTENSION_PLATFORM}"
  mkdir -p "${EXT_DIR}"
  echo ""
  echo "Bundling extensions for v${DUCKDB_VERSION} / ${EXTENSION_PLATFORM}:"
  for name in "${EXTENSION_NAMES[@]}"; do
    url="${EXTENSION_REPO}/v${DUCKDB_VERSION}/${EXTENSION_PLATFORM}/${name}.duckdb_extension.gz"
    gz="${BUILD_DIR}/${name}.duckdb_extension.gz"
    curl -fsSL "${url}" -o "${gz}"
    gz_sha="$(sha256_of "${gz}")"
    pinned=""
    if [[ -f "${PINS_FILE}" ]]; then
      pinned="$(awk -v v="${DUCKDB_VERSION}" -v p="${EXTENSION_PLATFORM}" -v n="${name}" \
        '$1==v && $2==p && $3==n {print $4}' "${PINS_FILE}")"
    fi
    if [[ -n "${pinned}" && "${pinned}" != "${gz_sha}" ]]; then
      echo "ERROR: ${name}.duckdb_extension.gz SHA-256 ${gz_sha} does not match the pin ${pinned} in extensions.sha256" >&2
      exit 1
    fi
    if [[ -z "${pinned}" && "${ALLOW_UNPINNED}" != "true" ]]; then
      echo "ERROR: extensions.sha256 has no line for ${DUCKDB_VERSION} ${EXTENSION_PLATFORM} ${name}; downloaded SHA-256 is ${gz_sha}." >&2
      echo "       Check the hash against a second source, add the line to extensions.sha256, or pass --allow-unpinned." >&2
      exit 1
    fi
    gunzip -c "${gz}" > "${EXT_DIR}/${name}.duckdb_extension"
    rm -f "${gz}"
    echo "  ${name}  gz sha256=${gz_sha}"
    echo "  ${name}  file sha256=$(sha256_of "${EXT_DIR}/${name}.duckdb_extension")  ($(du -h "${EXT_DIR}/${name}.duckdb_extension" | cut -f1))"
    echo "  ${name}  url=${url}"
  done
fi

# --- Step 3: zip ---
rm -f "${OUTPUT_DIR}/${LAYER_NAME}.zip"
(cd "${BUILD_DIR}" && zip -qr "${OUTPUT_DIR}/${LAYER_NAME}.zip" python/ $([[ "${BUNDLE_EXTENSIONS}" == "true" ]] && echo duckdb_extensions/) -x "*.pyc" -x "*/__pycache__/*")

echo ""
echo "Layer built: ${OUTPUT_DIR}/${LAYER_NAME}.zip"
echo "   Size:   $(du -h "${OUTPUT_DIR}/${LAYER_NAME}.zip" | cut -f1)"
echo "   SHA-256: $(sha256_of "${OUTPUT_DIR}/${LAYER_NAME}.zip")"
echo ""
echo "Next step: upload to S3 and pass the bucket and key as LayerArtifactBucket and LayerArtifactKey"
echo "  aws s3 cp ${OUTPUT_DIR}/${LAYER_NAME}.zip s3://<bucket>/layers/${LAYER_NAME}.zip"
