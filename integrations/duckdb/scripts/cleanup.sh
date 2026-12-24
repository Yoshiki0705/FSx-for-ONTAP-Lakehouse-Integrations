#!/bin/bash
set -euo pipefail
# FSx for ONTAP DuckDB Integration — Resource Cleanup
#
# Deletes the CloudFormation stack that deploy.sh created. The layer in template.yaml has
# DeletionPolicy Retain, so every layer version stays after the stack is gone; this script
# lists them and deletes them after a second confirmation. The artifact bucket and the
# query-result bucket are not touched; delete them separately.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PARAMS_FILE="${SCRIPT_DIR}/../params.json"
REGION="${AWS_DEFAULT_REGION:-ap-northeast-1}"
ENVIRONMENT="dev"
STACK_NAME="fsxn-duckdb-integration-${ENVIRONMENT}"
RESOURCE_PREFIX="fsxn-duckdb"
if [[ -f "${PARAMS_FILE}" ]]; then
  STACK_NAME=$(jq -r --arg d "${STACK_NAME}" '.StackName // $d' "${PARAMS_FILE}")
  RESOURCE_PREFIX=$(jq -r --arg d "${RESOURCE_PREFIX}" '.ResourcePrefix // $d' "${PARAMS_FILE}")
fi
LAYER_NAME="${RESOURCE_PREFIX}-layer-${ENVIRONMENT}"
echo "🗑  FSx for ONTAP DuckDB Cleanup"
read -p "Delete stack ${STACK_NAME}? [y/N] " -n 1 -r; echo
[[ ! $REPLY =~ ^[Yy]$ ]] && exit 0
# Delete CloudFormation stack
echo "  Deleting stack: ${STACK_NAME}..."
aws cloudformation delete-stack --stack-name "${STACK_NAME}" --region "${REGION}"
aws cloudformation wait stack-delete-complete --stack-name "${STACK_NAME}" --region "${REGION}"
# Retained layer versions
VERSIONS=$(aws lambda list-layer-versions --layer-name "${LAYER_NAME}" --region "${REGION}" \
  --query 'LayerVersions[].Version' --output text 2>/dev/null || true)
if [[ -n "${VERSIONS}" ]]; then
  echo "  Retained versions of layer ${LAYER_NAME}: ${VERSIONS}"
  read -p "Delete these layer versions? [y/N] " -n 1 -r; echo
  if [[ $REPLY =~ ^[Yy]$ ]]; then
    for v in ${VERSIONS}; do
      aws lambda delete-layer-version --layer-name "${LAYER_NAME}" --version-number "${v}" --region "${REGION}"
    done
  fi
fi
# Clean local artifacts
rm -rf "${SCRIPT_DIR}/../tests/results/" "${SCRIPT_DIR}/../dist/"
echo "✅ Cleanup complete"
