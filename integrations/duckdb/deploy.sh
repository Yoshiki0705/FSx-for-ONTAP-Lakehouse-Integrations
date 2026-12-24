#!/bin/bash
set -euo pipefail

# =============================================================================
# FSx for ONTAP DuckDB Integration — Deployment Script
# =============================================================================
# Builds the DuckDB Lambda Layer (with httpfs and aws bundled, pinned by SHA-256),
# uploads the layer and the function code to an artifact bucket, deploys the
# CloudFormation stack, captures outputs, and tests Lambda invocation.
#
# Redeploys. CloudFormation compares the S3 keys, not the objects. The layer key contains
# the SHA-256 prefix of the layer zip and the code key the SHA-256 prefix of handler.py, so
# a changed zip is a changed parameter and the stack updates the layer version and the
# function code. Old zips stay in the bucket under their old keys.
#
# Prerequisites:
#   - AWS CLI configured with appropriate permissions
#   - Docker (optional; without it build_layer.sh downloads the aarch64 wheel)
#   - params.example.json copied to params.json with values filled
#
# Optional params.json keys (defaults in parentheses): ResourcePrefix (fsxn-duckdb),
# LayerArtifactBucket (fsxn-duckdb-layers-<account>-<region>, created if missing),
# DeployInVpc ("false"; "true" needs SubnetIds and SecurityGroupId),
# EnableWriteBack ("false"), ReservedConcurrentExecutions (-1), AlarmTopicArn (""),
# DuckDBThreads (""), DuckDBMemoryLimit (""), DurationAlarmPercentOfTimeout (80),
# AllowRuntimeExtensionInstall ("false"), LogRetentionDays (14),
# StackName (fsxn-duckdb-integration-<env>).
#
# Usage:
#   ./deploy.sh [--region ap-northeast-1] [--env dev] [--skip-layer]
#               [--layer-key KEY] [--code-key KEY]
#
#   --skip-layer     keep the layer the stack uses now (handler-only change)
#   --layer-key KEY  use the layer zip that is already in the artifact bucket under KEY
#   --code-key KEY   use the function zip that is already in the artifact bucket under KEY
#   The two key options deploy an earlier build again (rollback); see the README.
# =============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PARAMS_FILE="${SCRIPT_DIR}/params.json"
STACK_NAME_PREFIX="fsxn-duckdb-integration"

# Default values
REGION="${AWS_DEFAULT_REGION:-ap-northeast-1}"
ENVIRONMENT="dev"
SKIP_LAYER=false
GIVEN_LAYER_KEY=""
GIVEN_CODE_KEY=""
# Parse arguments
while [[ $# -gt 0 ]]; do
  case $1 in
    --region) REGION="$2"; shift 2 ;;
    --env) ENVIRONMENT="$2"; shift 2 ;;
    --skip-layer) SKIP_LAYER=true; shift ;;
    --layer-key) GIVEN_LAYER_KEY="$2"; shift 2 ;;
    --code-key) GIVEN_CODE_KEY="$2"; shift 2 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

echo "============================================"
echo "FSx for ONTAP DuckDB Integration Deployment"
echo "============================================"
echo "Region:      ${REGION}"
echo "Environment: ${ENVIRONMENT}"
echo "Skip Layer:  ${SKIP_LAYER}"
echo ""

# --- Load parameters ---
if [[ ! -f "${PARAMS_FILE}" ]]; then
  echo "❌ params.json not found. Copy params.example.json and fill values."
  echo "   cp params.example.json params.json"
  exit 1
fi

DEPLOY_IN_VPC=$(jq -r '.DeployInVpc // "false"' "${PARAMS_FILE}")
ENABLE_WRITE_BACK=$(jq -r '.EnableWriteBack // "false"' "${PARAMS_FILE}")
RESOURCE_PREFIX=$(jq -r '.ResourcePrefix // "fsxn-duckdb"' "${PARAMS_FILE}")
RESERVED_CONCURRENCY=$(jq -r '.ReservedConcurrentExecutions // -1' "${PARAMS_FILE}")
ALARM_TOPIC_ARN=$(jq -r '.AlarmTopicArn // ""' "${PARAMS_FILE}")
DUCKDB_THREADS=$(jq -r '.DuckDBThreads // ""' "${PARAMS_FILE}")
DUCKDB_MEMORY_LIMIT=$(jq -r '.DuckDBMemoryLimit // ""' "${PARAMS_FILE}")
DURATION_ALARM_PERCENT=$(jq -r '.DurationAlarmPercentOfTimeout // 80' "${PARAMS_FILE}")
ALLOW_RUNTIME_INSTALL=$(jq -r '.AllowRuntimeExtensionInstall // "false"' "${PARAMS_FILE}")
LOG_RETENTION_DAYS=$(jq -r '.LogRetentionDays // 14' "${PARAMS_FILE}")
STACK_NAME=$(jq -r --arg d "${STACK_NAME_PREFIX}-${ENVIRONMENT}" '.StackName // $d' "${PARAMS_FILE}")
SUBNET_IDS=$(jq -r '(.SubnetIds // []) | join(",")' "${PARAMS_FILE}")
SECURITY_GROUP_ID=$(jq -r '.SecurityGroupId // ""' "${PARAMS_FILE}")
S3_AP_NAME=$(jq -r '.S3AccessPointName // "fsxn-duckdb-ap"' "${PARAMS_FILE}")
S3_AP_ALIAS=$(jq -r '.S3AccessPointAlias' "${PARAMS_FILE}")
LAMBDA_MEMORY=$(jq -r '.LambdaMemorySize // 1024' "${PARAMS_FILE}")
LAMBDA_TIMEOUT=$(jq -r '.LambdaTimeout // 300' "${PARAMS_FILE}")

ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
LAYER_BUCKET=$(jq -r --arg d "fsxn-duckdb-layers-${ACCOUNT_ID}-${REGION}" '.LayerArtifactBucket // $d' "${PARAMS_FILE}")
sha256_prefix() {
  if command -v sha256sum &>/dev/null; then sha256sum "$1" | cut -c1-12; else shasum -a 256 "$1" | cut -c1-12; fi
}
echo "📋 Parameters:"
echo "  Stack:           ${STACK_NAME}"
echo "  Deploy in VPC:   ${DEPLOY_IN_VPC}"
echo "  Subnet IDs:      ${SUBNET_IDS}"
echo "  Security Group:  ${SECURITY_GROUP_ID}"
echo "  Write-back:      ${ENABLE_WRITE_BACK}"
echo "  S3 AP Name:      ${S3_AP_NAME}"
echo "  S3 AP Alias:     ${S3_AP_ALIAS}"
echo "  Lambda Memory:   ${LAMBDA_MEMORY} MB"
echo "  Lambda Timeout:  ${LAMBDA_TIMEOUT} s"
echo "  Artifact bucket: ${LAYER_BUCKET}"
echo ""

ensure_bucket() {
  # Create the artifact bucket only when head-bucket reports that it does not exist (404);
  # any other failure (for example 403 on a bucket of another account) stops the script.
  local out
  if out=$(aws s3api head-bucket --bucket "${LAYER_BUCKET}" --region "${REGION}" 2>&1); then
    return 0
  fi
  if [[ "${out}" != *"404"* && "${out}" != *"Not Found"* ]]; then
    echo "❌ Cannot use bucket ${LAYER_BUCKET}: ${out}" >&2
    exit 1
  fi
  echo "  Creating artifact bucket ${LAYER_BUCKET}..."
  aws s3api create-bucket \
    --bucket "${LAYER_BUCKET}" \
    --region "${REGION}" \
    --create-bucket-configuration LocationConstraint="${REGION}" > /dev/null
  aws s3api put-public-access-block --bucket "${LAYER_BUCKET}" --region "${REGION}" \
    --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
}
require_object() {
  aws s3api head-object --bucket "${LAYER_BUCKET}" --key "$1" --region "${REGION}" > /dev/null 2>&1 || {
    echo "❌ s3://${LAYER_BUCKET}/$1 does not exist" >&2
    exit 1
  }
}
# --- Step 1: Build Lambda Layer ---
DIST_DIR="${SCRIPT_DIR}/dist"
mkdir -p "${DIST_DIR}"
ensure_bucket
if [[ -n "${GIVEN_LAYER_KEY}" ]]; then
  LAYER_KEY="${GIVEN_LAYER_KEY}"
  require_object "${LAYER_KEY}"
  echo "⏭  Step 1: Using the layer zip already uploaded as ${LAYER_KEY}"
  echo ""
elif [[ "${SKIP_LAYER}" == "true" ]]; then
  LAYER_KEY=$(aws cloudformation describe-stacks --stack-name "${STACK_NAME}" --region "${REGION}" \
    --query "Stacks[0].Parameters[?ParameterKey=='LayerArtifactKey'].ParameterValue" --output text)
  if [[ -z "${LAYER_KEY}" || "${LAYER_KEY}" == "None" ]]; then
    echo "❌ --skip-layer needs an existing stack ${STACK_NAME} with a LayerArtifactKey parameter" >&2
    exit 1
  fi
  echo "⏭  Step 1: Keeping the layer of the stack (${LAYER_KEY})"
  echo ""
else
  echo "📦 Step 1: Building DuckDB Lambda Layer (arm64, extensions bundled and pinned)..."
  LAYER_SCRIPT="${SCRIPT_DIR}/lambda/build_layer.sh"
  if [[ ! -f "${LAYER_SCRIPT}" ]]; then
    echo "❌ build_layer.sh not found at ${LAYER_SCRIPT}"
    exit 1
  fi
  # Bundling httpfs and aws means the function needs no outbound internet access for extensions.
  bash "${LAYER_SCRIPT}" --output-dir "${DIST_DIR}" --bundle-extensions
  LAYER_ZIP="${DIST_DIR}/duckdb-layer.zip"
  if [[ ! -f "${LAYER_ZIP}" ]]; then
    echo "❌ duckdb-layer.zip not generated"
    exit 1
  fi
  LAYER_KEY="layers/duckdb-layer-${ENVIRONMENT}-$(sha256_prefix "${LAYER_ZIP}").zip"
  echo "  ✅ Layer built: ${LAYER_ZIP} ($(du -h "${LAYER_ZIP}" | cut -f1))"
  echo "  Uploading layer to s3://${LAYER_BUCKET}/${LAYER_KEY}..."
  aws s3 cp "${LAYER_ZIP}" "s3://${LAYER_BUCKET}/${LAYER_KEY}" --region "${REGION}"
  echo "  ✅ Layer uploaded"
  echo ""
fi
# --- Step 2: Package and upload the function code ---
if [[ -n "${GIVEN_CODE_KEY}" ]]; then
  CODE_KEY="${GIVEN_CODE_KEY}"
  require_object "${CODE_KEY}"
  echo "⏭  Step 2: Using the function zip already uploaded as ${CODE_KEY}"
else
  echo "📦 Step 2: Packaging Lambda function..."
  LAMBDA_ZIP="${DIST_DIR}/function.zip"
  rm -f "${LAMBDA_ZIP}"
  zip -qj "${LAMBDA_ZIP}" "${SCRIPT_DIR}/lambda/handler.py"
  # The key follows handler.py, not the zip: a zip carries timestamps, so its hash changes on every run.
  CODE_KEY="code/function-${ENVIRONMENT}-$(sha256_prefix "${SCRIPT_DIR}/lambda/handler.py").zip"
  aws s3 cp "${LAMBDA_ZIP}" "s3://${LAYER_BUCKET}/${CODE_KEY}" --region "${REGION}"
  echo "  ✅ Function code uploaded to s3://${LAYER_BUCKET}/${CODE_KEY}"
fi
echo ""
# --- Step 3: Deploy CloudFormation stack ---
echo "🚀 Step 3: Deploying CloudFormation stack..."
aws cloudformation deploy \
  --template-file "${SCRIPT_DIR}/template.yaml" \
  --stack-name "${STACK_NAME}" \
  --parameter-overrides \
    ResourcePrefix="${RESOURCE_PREFIX}" \
    LayerArtifactBucket="${LAYER_BUCKET}" \
    LayerArtifactKey="${LAYER_KEY}" \
    FunctionCodeKey="${CODE_KEY}" \
    DeployInVpc="${DEPLOY_IN_VPC}" \
    SubnetIds="${SUBNET_IDS}" \
    SecurityGroupId="${SECURITY_GROUP_ID}" \
    S3AccessPointName="${S3_AP_NAME}" \
    S3AccessPointAlias="${S3_AP_ALIAS}" \
    EnableWriteBack="${ENABLE_WRITE_BACK}" \
    LambdaMemorySize="${LAMBDA_MEMORY}" \
    LambdaTimeout="${LAMBDA_TIMEOUT}" \
    ReservedConcurrentExecutions="${RESERVED_CONCURRENCY}" \
    DuckDBThreads="${DUCKDB_THREADS}" \
    DuckDBMemoryLimit="${DUCKDB_MEMORY_LIMIT}" \
    DurationAlarmPercentOfTimeout="${DURATION_ALARM_PERCENT}" \
    AllowRuntimeExtensionInstall="${ALLOW_RUNTIME_INSTALL}" \
    LogRetentionDays="${LOG_RETENTION_DAYS}" \
    AlarmTopicArn="${ALARM_TOPIC_ARN}" \
    Environment="${ENVIRONMENT}" \
  --capabilities CAPABILITY_NAMED_IAM \
  --region "${REGION}" \
  --tags \
    Project=fsxn-lakehouse-integrations \
    Vendor=duckdb \
    Environment="${ENVIRONMENT}"
echo "  ✅ CloudFormation stack deployed"
echo ""

FUNCTION_NAME="${RESOURCE_PREFIX}-query-${ENVIRONMENT}"

# --- Step 4: Capture outputs ---
echo "📤 Step 4: Capturing stack outputs..."
OUTPUTS=$(aws cloudformation describe-stacks \
  --stack-name "${STACK_NAME}" \
  --region "${REGION}" \
  --query 'Stacks[0].Outputs' \
  --output json)

FUNCTION_ARN=$(echo "${OUTPUTS}" | jq -r '.[] | select(.OutputKey=="LambdaFunctionArn") | .OutputValue')
ROLE_ARN=$(echo "${OUTPUTS}" | jq -r '.[] | select(.OutputKey=="LambdaRoleArn") | .OutputValue')
LAYER_ARN=$(echo "${OUTPUTS}" | jq -r '.[] | select(.OutputKey=="LayerVersionArn") | .OutputValue')

jq --arg fn "${FUNCTION_NAME}" \
   --arg fa "${FUNCTION_ARN}" \
   --arg ra "${ROLE_ARN}" \
   --arg la "${LAYER_ARN}" \
   '. + {FunctionName: $fn, FunctionArn: $fa, LambdaRoleArn: $ra, LayerArn: $la}' \
   "${PARAMS_FILE}" > "${PARAMS_FILE}.tmp" && mv "${PARAMS_FILE}.tmp" "${PARAMS_FILE}"

echo "  FunctionName: ${FUNCTION_NAME}"
echo "  FunctionArn:  ${FUNCTION_ARN}"
echo "  LayerArn:     ${LAYER_ARN}"
echo "  Layer key:    ${LAYER_KEY}"
echo "  Code key:     ${CODE_KEY}"
echo ""

# --- Step 5: Test Lambda invocation ---
echo "🧪 Step 5: Testing Lambda invocation..."
TEST_PAYLOAD='{"query": "SELECT version() AS duckdb_version, current_timestamp AS ts"}'
RESPONSE_FILE="/tmp/duckdb-lambda-test-response.json"

aws lambda invoke \
  --function-name "${FUNCTION_NAME}" \
  --payload "${TEST_PAYLOAD}" \
  --cli-binary-format raw-in-base64-out \
  --region "${REGION}" \
  "${RESPONSE_FILE}" > /dev/null

echo "  Response:"
jq . "${RESPONSE_FILE}"
rm -f "${RESPONSE_FILE}"
echo ""

# --- Done ---
echo "============================================"
echo "✅ Deployment complete!"
echo "============================================"
echo ""
echo "Next steps:"
echo "  1. Validate connectivity: python scripts/validate_connectivity.py"
echo "  2. Run local queries:     python notebooks/01_local_queries.py"
echo "  3. Run benchmarks:        python tests/benchmark_duckdb_fsxn.py"
echo ""
