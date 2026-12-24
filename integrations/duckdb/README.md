# DuckDB Integration

🌐 **English** | [日本語](docs/ja/README.md)

> **Next to read:** [DuckDB design and operations](../../docs/en/duckdb-design-and-operations.md) covers choosing a route, sizing against NFS/SMB clients, identity, table maintenance, cost controls and a runbook. This page records what was run.

## Overview

Lightweight, in-process analytics on FSx for ONTAP data using DuckDB. No server required.
Deploy as Lambda for serverless pay-per-invocation queries, or run locally/on EC2.

## What is DuckDB?

DuckDB is an in-process SQL OLAP database — think "SQLite for analytics." It runs inside your application (Python, Node.js, Java, etc.) with zero infrastructure. No database server to manage, no cluster to provision.

![DuckDB Homepage](../../docs/images/duckdb-homepage.png)
*DuckDB — An in-process SQL OLAP database management system ([duckdb.org](https://duckdb.org))*

**Key characteristics:**
- **In-process**: Runs inside Lambda, your laptop, or any compute — no separate DB server
- **Columnar**: Optimized for analytical queries (aggregations, scans, JOINs)
- **Parquet**: DuckDB documents partial reads with HTTP range requests; bytes read here were not measured
- **No load step**: Query files where they are; the bytes still travel over the network to the process that runs DuckDB

![DuckDB Web Shell](../../docs/images/duckdb-web-shell.png)
*DuckDB Web Shell — Try SQL queries in your browser at [shell.duckdb.org](https://shell.duckdb.org)*

**Why DuckDB for FSx for ONTAP?**
- Query Parquet/CSV/JSON on FSx for ONTAP S3 Access Points without provisioning any analytics infrastructure
- Deploy in Lambda for serverless, pay-per-invocation analytics (no charge for the function while idle)
- Uses the caller's IAM credentials directly; the access point policy and the file system user decide access ([design and operations](../../docs/en/duckdb-design-and-operations.md#identity-and-network))
- Measured on small data only: see [Status](#status)

![Why DuckDB](../../docs/images/duckdb-why-duckdb.png)
*DuckDB design philosophy — simple, portable, fast ([duckdb.org/why_duckdb](https://duckdb.org/why_duckdb))*

## Architecture

```
Lambda (arm64, Python 3.12)          Local / EC2
    │                                    │
    └── DuckDB (in-process)              └── DuckDB (in-process)
            │                                    │
            └── httpfs extension                  └── httpfs extension
                    │                                    │
                    └── S3 Access Points ──→ FSx for ONTAP    └── S3 Access Points ──→ FSx for ONTAP
```

`template.yaml` deploys the function outside a VPC by default (`DeployInVpc=false`), which suits an internet-origin access point. `DeployInVpc=true` adds `VpcConfig` and the network-interface permissions; that setting was checked with cfn-lint only and was not deployed. The Lambda runs recorded below placed the function outside a VPC and used an internet-origin access point.

## Key Features

- **Zero infrastructure**: DuckDB runs in-process (no database server)
- **Lambda deployment**: Serverless, pay-per-invocation, arm64 Graviton
- **Parquet pushdown**: DuckDB documents predicate and projection pushdown for Parquet. Bytes read through an access point were not measured here (`notebooks/02_pushdown_verification.py` exists; no result is recorded)
- **Write-back**: COPY results to FSx for ONTAP as Parquet/CSV. The default IAM policy is read-only; `EnableWriteBack=true` adds `PutObject`, `DeleteObject` and `AbortMultipartUpload`
- **Credentials**: a `credential_chain` secret built from the execution role; no key appears in SQL text, and the secret is created again every 300 seconds
- **Extensions**: `httpfs` and `aws` can be bundled in the layer (`build_layer.sh --bundle-extensions`), so a cold start downloads nothing
- **Warm query time**: 39-48 ms on one 144 KB Parquet file in Lambda (1,024 MB, 6 invocations, 2026-12-25); 50-168 ms in the 2026-12-24 run

## Status

| Run | Date | DuckDB | Where | Data | What ran |
|---|---|---|---|---|---|
| Local | 2026-05-23 | 1.4.4 + `httpfs` | macOS laptop over the internet, internet-origin access point, UNIX `root` | Parquet, 10,000 rows and 5,000,000 rows, 7 columns | Read, `GROUP BY`, window function, `COPY ... TO` |
| Lambda and local | 2026-12-24 | 2.0.1 | See [Lambda verification](#lambda-verification-duckdb-201) | One 144,340-byte Parquet file | Read, aggregation, write-back, Athena routes |
| Lambda, hardened template, Athena workgroup | 2026-12-25 | 2.0.1 | See [Hardened template and handler](#hardened-template-and-handler-2026-12-25) | The same 144,340-byte Parquet file | Bundled extensions, `credential_chain` secret, read-only and write-back policy, alarms, DuckDB-engine workgroup |

The 2026-05-23 times (single runs, file size and repetitions not recorded): `COUNT(*)` on 10,000 rows 628 ms, on 5,000,000 rows 779 ms; `GROUP BY` 1,233 ms; window function 1,007 ms; `COPY ... TO` Parquet 304 ms. A `COUNT(*)` on a Parquet file can be answered from file metadata, so the 5,000,000-row figure does not show scan speed. Evidence: [`duckdb-local/evidence/2026-05-23`](../../verification-pack/duckdb-local/evidence/2026-05-23/evidence-record.yaml). The 2026-12-24 run is the one on DuckDB 2.0.1; the earlier version number applies only to the first run.

**S3 calls.** DuckDB's `httpfs` extension issues these calls against an access point alias. The middle two columns are documentation; the last column is what these runs showed. No request log was captured, so the calls themselves were not observed.

| DuckDB operation | S3 calls ([DuckDB documentation](https://duckdb.org/docs/2.0/core_extensions/httpfs/s3api.html), read 2026-12-25) | FSx for ONTAP access points ([AWS documentation](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html), read 2026-12-25) | Observed here (2026-12-24) |
|---|---|---|---|
| `read_parquet`, CSV read | `GET` with HTTP range requests; the DuckDB troubleshooting tip names an HTTP `HEAD` error, so `HEAD` is also issued | `GetObject`, `HeadObject` supported | Read succeeded |
| `glob()`, wildcard path | `ListObjectsV2` | Supported | `glob` succeeded |
| `COPY ... TO` | Multipart upload (`CreateMultipartUpload`, `UploadPart`, `CompleteMultipartUpload`); an existence check on the target whose calls the documentation does not name | Supported; uploads up to 50 GiB | Write and read-back succeeded |

AWS lists conditional writes, object versioning, Object Lock and object lifecycle as not supported on these access points, so DuckDB features that rely on them are unavailable.

## Lambda Verification (DuckDB 2.0.1)

Run on 2026-12-24 in ap-northeast-1: Lambda (python3.12, arm64, 1024 MB, **outside the VPC**) with a DuckDB 2.0.1 layer, reading and writing a disposable volume through an internet-origin access point (FSx for ONTAP S3 Access Points, UNIX user `root`; a disposable volume only, not a choice for data you care about, see [identity and network](../../docs/en/duckdb-design-and-operations.md#identity-and-network)). The unchanged `lambda/handler.py` was used. The same query ran against an ordinary S3 bucket as a control. The data was one Snappy Parquet file (10,000 rows, 144,340 bytes). All times are single runs on that file, not production-scale numbers.

| Item | Result |
|---|---|
| `SELECT version()` inside Lambda | `v2.0.1` |
| GROUP BY aggregation (`COUNT`, `SUM` per region, `flag = true`) | Same three rows as the reference computed from the source data, on both the access point and the control bucket |
| Cold start, S3 Access Points (3 runs) | Duration 1,523 / 1,530 / 1,647 ms, of which connection setup including `INSTALL httpfs` took 1,172-1,256 ms; Init Duration 389-477 ms |
| Cold start, control bucket (2 runs) | Duration 1,339 / 1,273 ms; connection setup 1,158-1,215 ms |
| Warm query, S3 Access Points (3 runs) | 168, 51, 50 ms |
| Warm query, control bucket (3 runs) | 53, 18, 16 ms |
| Write-back `COPY ... TO 's3://<alias>/out/flagged.parquet'` (5,000 rows) | 113 ms; read back 5,000 rows, `SUM(amount)` 2,495,000, 56,624-byte object |
| Max Memory Used (1024 MB configured) | 185 MB |
| `INSTALL httpfs` at runtime | Worked. `duckdb_extensions()` shows `/tmp/.duckdb/extensions/v2.0.1/linux_arm64/httpfs.duckdb_extension`. The extension is downloaded on every cold start, so the function needs outbound internet access |

**Layer.** `lambda/build_layer.sh` now defaults to DuckDB 2.0.1. Without Docker it downloads the prebuilt `manylinux_2_28_aarch64` cp312 wheel (22 MB) and unzips it into `python/`; this path was run. The Docker path was not run in this verification (it was run on 2026-12-25; see below).

**DuckDB 1.1.3 (previous default).** With the 1.1.3 aarch64 wheel as the layer, `INSTALL httpfs` returned HTTP 404 for `v1.1.3/linux_arm64_gcc4/httpfs.duckdb_extension.gz` in 2 of 2 invocations on 2026-12-24, so no query ran. DuckDB 2.0.1 is the tested version. The layer in this directory defaults to 2.0.1. <!-- spoke-checked: aws-service (the sibling repositories hold nothing on DuckDB httpfs; this concerns the DuckDB extension repository, not an AWS service) -->

**Not tested in the 2026-12-24 run.** The bundled extension, the credential refresh and the Docker build path were run on 2026-12-25 (next section). The VPC-attached function, files larger than 144 KB, concurrency and CloudTrail data events were not run in either. <!-- spoke-checked: aws-service (the sibling repositories hold nothing on DuckDB in Lambda; this concerns this integration's own runs, not an AWS service limit) -->

Evidence: [`verification-pack/duckdb-local/evidence/2026-12-24/evidence-record.yaml`](../../verification-pack/duckdb-local/evidence/2026-12-24/evidence-record.yaml)

## Hardened Template and Handler (2026-12-25)

Run on 2026-12-25 in ap-northeast-1 with the changed `handler.py`, `build_layer.sh`, `template.yaml` and `athena-workgroup.yaml`: Lambda (python3.12, arm64, 1,024 MB, outside the VPC, `EnableWriteBack=false` then `true`) reading and writing a disposable volume through an internet-origin access point (UNIX user `root`, disposable volume only). The data was the same 10,000-row, 144,340-byte Parquet file as on 2026-12-24. Times are single invocations, not production-scale numbers. The layer was built with the Docker path of `build_layer.sh --bundle-extensions` (DuckDB 2.0.1 wheel, `httpfs` and `aws` extensions for `linux_arm64`, 50 MB zip, 158 MB unzipped).

What the code does now, against the six requests of the documentation review:

| Request | What the code does | Result in this run |
|---|---|---|
| Credentials | `CREATE OR REPLACE SECRET (TYPE s3, PROVIDER credential_chain, REGION, ENDPOINT, URL_STYLE 'path')`, created again once it is older than `DUCKDB_SECRET_REFRESH_SECONDS` (default 300). No key is placed in SQL text | `which_secret()` named the `credential_chain` secret for the access point path. With the refresh interval set to 5 seconds, four invocations reported `secret_refreshed` true (cold start), false (immediately after), true (after a 7 s pause) and false (immediately after). Expiry of real role credentials after hours was not waited for (reason: time) |
| Threads, memory, endpoint | `threads` = 1 per 1,769 MB rounded up (at most 6), `memory_limit` = 60% of the function memory, `temp_directory` `/tmp/duckdb_tmp`; `DUCKDB_THREADS` and `DUCKDB_MEMORY_LIMIT` override. `s3_endpoint` is `s3.<AWS_REGION>.amazonaws.com` | 1,024 MB: 1 thread, 585.5 MiB. 3,008 MB: 2 threads, 1.6 GiB. Spill to `/tmp/duckdb_tmp` was not run (reason: time) |
| Bundled extensions | `httpfs` and `aws` under `/opt/duckdb_extensions/v2.0.1/linux_arm64/`; the handler sets `extension_directory` and runs `LOAD` only. If the files are missing it runs `INSTALL` as before. `extensions.sha256` pins the SHA-256 of the downloaded files | `duckdb_extensions()` showed both extensions loaded from `/opt/duckdb_extensions/...`; `/tmp/.duckdb/extensions` held 0 files, so nothing was downloaded |
| IAM and logs | Read-only by default (`GetObject`, `ListBucket`); `EnableWriteBack=true` adds `PutObject`, `DeleteObject`, `AbortMultipartUpload`; log permissions only on the function's log group; no `GetBucketLocation` | Reads and `glob()` worked without `GetBucketLocation`. `COPY ... TO` with `EnableWriteBack=false` failed with HTTP 403 `AccessDenied` for `s3:PutObject` and wrote nothing. After a stack update to `true`, it wrote 5,000 rows in 289 ms; read back 5,000 rows, `SUM(amount)` 2,495,000, 56,624 bytes |
| Layer artifact, VPC option | `LayerArtifactBucket`, `LayerArtifactKey` and `FunctionCodeKey` parameters (the template creates no bucket); `DeployInVpc` (default `false`) adds `VpcConfig` and network-interface permissions | Deployed with `DeployInVpc=false`: the function had no VPC configuration. `DeployInVpc=true` was not deployed (reason: time and budget; it needs a NAT gateway or a VPC-scoped access point) |
| Alarms, concurrency | Alarms on `Errors`, `Throttles` and p95 `Duration` as a percentage of the timeout (default 80); optional `AlarmTopicArn`; `ReservedConcurrentExecutions` | The three alarms existed in state `OK`. A stack update with `ReservedConcurrentExecutions=1` set the function's reserved concurrency to 1. No function alarm was driven into `ALARM` (reason: time) |

Measured at 1,024 MB with the final handler (3 cold starts, each followed by 2 warm invocations). The last column is the 2026-12-24 run:

| Item | 2026-12-25, bundled extensions | 2026-12-24, `INSTALL httpfs` at run time |
|---|---|---|
| `SELECT version()` | `v2.0.1` | `v2.0.1` |
| GROUP BY aggregation (`COUNT`, `SUM` per region) | Same three rows as the reference computed from the source data (1,667 / 1,666 / 1,667 rows) | Same |
| Cold start Duration | 2,568 / 2,865 / 2,934 ms | 1,523 / 1,530 / 1,647 ms |
| Init Duration | 363 / 481 / 480 ms | 389-477 ms |
| Connection setup in the handler | 2,372 / 2,488 / 2,594 ms: `LOAD httpfs` 501-572 ms, `LOAD aws` 1,384-1,643 ms | 1,172-1,256 ms, including the download |
| Warm Duration | 42-50 ms (6 invocations) | 50-168 ms (query time) |
| Max Memory Used | 225-234 MB | 185 MB |

At 3,008 MB (2 cold starts with an earlier build of the same handler that did not yet report `secret_refreshed`): Duration 1,331 and 1,461 ms; `LOAD httpfs` 248 and 178 ms, `LOAD aws` 682 and 677 ms. Bundling removes the download and the dependency on outbound internet access, but at 1,024 MB it did not shorten the cold start: loading the 66 MB `aws` extension took about 1.4 s, and the load time shrank with more memory (more CPU). Whether a function that needs only `httpfs` (static keys, no `credential_chain`) would start faster was not measured (reason: time).

The `Errors` metric counts unhandled exceptions, timeouts and out-of-memory kills. `handler.py` catches a `duckdb.Error` and returns `statusCode` 500 in the response body, so a failed query does not raise the `Errors` alarm. If failed queries must page someone, use a log metric filter on the error text or check the status code in the caller; neither was built here.

**Athena workgroup (`athena-workgroup.yaml`).** `AWS::Athena::WorkGroup` with `EngineVersion.SelectedEngineVersion: DuckDB`, `EnforceWorkGroupConfiguration: true` and `PublishCloudWatchMetricsEnabled: true`. CloudFormation has no dedicated DPU property; `min-dpu-count` and `max-dpu-count` go in `EngineConfiguration.Classifications` under `athena-execution-properties`, and the deployed workgroup returned them (1 and 4). One query (`SELECT version(), 42`) ran on the workgroup: `EffectiveEngineVersion` `DuckDB`, `version()` returned `v2.0-cyanoptera`, 383 ms in total, `DpuCount` 1.0. `DpuConsumedInMillis` was absent from the response. No `DPUCount` data point appeared in CloudWatch for the workgroup, so the alarms use `TotalExecutionTime`: `failed-queries` (state `ALARM` after one failed query) and `slow-query` (state `OK`). `ExecutionRole` is not set because a DuckDB workgroup rejects it.

**Not run, with the reason.**

- `DeployInVpc=true`, a VPC-scoped access point: time and budget (needs a NAT gateway or an interface endpoint).
- Files larger than 144 KB, concurrency, spill to `/tmp`: time and budget.
- Function alarms entering `ALARM`: time.
- Credential expiry after hours in a long-lived execution environment: time.
- `lock_configuration` and the other settings in "Securing extensions": time.

Evidence: [`verification-pack/duckdb-local/evidence/2026-12-25/evidence-record.yaml`](../../verification-pack/duckdb-local/evidence/2026-12-25/evidence-record.yaml)

## DuckDB on AWS after re:Invent 2026

Announced on 2026-12-01 ([DuckDB blog](https://duckdb.org/2026/12/01/duckdb-scales.html), [AWS post](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4)). Amazon Athena powered by DuckDB and the Athena and Redshift extensions for DuckDB are in Preview; general availability is planned for 2027. Native DuckDB in Amazon EMR and Amazon Redshift is announced as coming soon.

One run on 2026-12-24 in `ap-northeast-1` (one 144 KB Parquet file, a disposable volume and an internet-origin access point; DuckDB 2.0.1) gave these results ([evidence](../../verification-pack/athena-duckdb/evidence/2026-12-24/evidence-record.yaml)):

| Route | What ran against the FSx for ONTAP S3 Access Point | Result |
|---|---|---|
| DuckDB 2.0.1, `httpfs`, local | `read_parquet`, `glob`, `COPY ... TO` | Same rows as an ordinary S3 bucket |
| Athena DuckDB engine | `SELECT` on a Glue table, `CREATE TABLE AS`, `INSERT INTO`, `COPY ... TO`, Iceberg `CREATE`/`INSERT`/`UPDATE`/`DELETE` | Succeeded; Athena engine version 3 read the written data |
| DuckDB 2.0.1 + Athena extension | `ATTACH` a DuckDB workgroup, `SELECT`, `ATHENA_QUERY()`, `INSERT INTO` | Succeeded |

Syntax of the Athena extension as published in the [AWS announcement post](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4) (read 2026-12-25). The 2026-12-24 run used the same statements, with `Region 'ap-northeast-1'` and a disposable DuckDB workgroup.

```sql
CREATE EXTENSION REPOSITORY IF NOT EXISTS aws.amazon.com;
INSTALL athena FROM aws.amazon.com;
LOAD athena FROM aws.amazon.com;
INSTALL AND LOAD aws;
ATTACH 'arn:aws:athena' AS ath (TYPE athena, Region '<region>', WorkGroup '<duckdb-workgroup>');
SELECT ... FROM ath.<database>.<table>;
-- Run an aggregation in Athena and join only its result with a local file:
SELECT ... FROM ATHENA_QUERY('ath', '<sql>') AS a JOIN 'local.csv' USING (<key>);
```

The extension reads credentials from the default AWS credential chain of the machine that runs DuckDB, so that principal needs Athena query permissions, read access to the data and write access to the query results location. The query is billed as an Athena DuckDB-engine query. How DuckDB reaches a table through each route is in [table formats and maintenance](../../docs/en/duckdb-design-and-operations.md#table-formats-and-maintenance).

How to choose between the routes:

| If you want | Use | Constraint |
|---|---|---|
| No infrastructure, pay per query, a Glue table over the access point | Athena DuckDB engine | Preview. Billed per DPU-millisecond (example rate 0.35 USD per DPU-hour on the [Athena pricing page](https://aws.amazon.com/athena/pricing/), 100 ms minimum; engine version 3 is billed by bytes scanned). The bill depends on table layout: see [cost and controls](../../docs/en/duckdb-design-and-operations.md#cost-and-controls). Delta Lake, Hudi, ORC, partition projection and Lake Formation-managed locations are not readable; `OPTIMIZE` and `VACUUM` are not supported ([AWS documentation](https://docs.aws.amazon.com/athena/latest/ug/duckdb-considerations-limitations.html)) |
| DuckDB SQL from a notebook or laptop, with the work done in Athena | DuckDB + Athena extension | Needs a DuckDB workgroup, which is the Athena DuckDB engine above, so the same limits apply. A direct join of an Athena table with a local file reads the whole table first |
| A function that runs where the data is read | DuckDB in Lambda (this integration) | The layer in this directory defaults to DuckDB 2.0.1, which ran in Lambda on 2026-12-24 ([Lambda verification](#lambda-verification-duckdb-201)). With `build_layer.sh --bundle-extensions` the extensions load from the layer and nothing is downloaded; without it they are downloaded at run time and the function needs outbound internet access. On 2026-12-25 the bundled cold start took 2,568-2,934 ms at 1,024 MB ([hardened template](#hardened-template-and-handler-2026-12-25)). Large or repeated scans share throughput with NFS/SMB clients: see [live volume or a copy](../../docs/en/duckdb-design-and-operations.md#live-volume-or-a-copy) |

Not tried in this run (reason: time and budget, except where noted): DuckDB Scales (Athena only, Preview; separate product), the Redshift extension (separate product), and VPC-origin access points with the DuckDB engine.

## Quick Start

```bash
# Local queries
pip install duckdb boto3
python notebooks/01_local_queries.py --ap-alias <your-ap-alias>

# Lambda deployment
./lambda/build_layer.sh
./deploy.sh
python scripts/validate_connectivity.py
```

`deploy.sh` builds the layer with `--bundle-extensions` (Docker if its daemon runs, otherwise the aarch64 wheel), creates the artifact bucket if it is missing, uploads the layer and `handler.py`, and deploys `template.yaml`. Optional `params.json` keys (`DeployInVpc`, `EnableWriteBack`, `ReservedConcurrentExecutions`, `AlarmTopicArn`, `ResourcePrefix`) are listed in the script header. Teardown: `scripts/cleanup.sh`; delete the artifact bucket separately.

Run on 2026-12-25: `build_layer.sh --bundle-extensions` (Docker path), `aws cloudformation deploy` of `template.yaml` and `athena-workgroup.yaml` with the parameters that `deploy.sh` passes, and the unit tests in `tests/` (17 passed, `pytest integrations/duckdb/tests`). Not run: `deploy.sh` itself (reason: time; the same steps were run by hand).

To deploy the Athena workgroup example:

```bash
aws cloudformation deploy --template-file athena-workgroup.yaml --stack-name <stack> \
  --parameter-overrides WorkGroupName=<name> ResultsBucket=<existing-bucket>
```

## Directory Structure

```
integrations/duckdb/
├── template.yaml                  ← CloudFormation (Lambda + Layer + IAM + alarms)
├── athena-workgroup.yaml          ← CloudFormation (Athena DuckDB-engine workgroup + alarms)
├── deploy.sh                      ← Deployment automation
├── params.example.json            ← Parameter template
├── lambda/
│   ├── handler.py                 ← Lambda function (DuckDB query executor)
│   ├── build_layer.sh             ← Layer builder (Docker or wheel, arm64, optional bundled extensions)
│   └── extensions.sha256          ← Pinned SHA-256 of the bundled extension downloads
├── notebooks/
│   ├── 01_local_queries.py        ← Local DuckDB queries on FSx for ONTAP
│   ├── 02_pushdown_verification.py ← Predicate pushdown tests
│   └── 03_write_back.py           ← Write results to FSx for ONTAP
├── scripts/
│   ├── validate_connectivity.py   ← Connectivity validation
│   └── cleanup.sh                 ← Resource cleanup
└── tests/
    └── test_handler_settings.py   ← Unit tests for threads, memory and secret settings
```

## Unstructured Data Support

| Format | Support | Access Method | Use Case |
|--------|:---:|--------------|----------|
| Images (JPEG, PNG, TIFF) | ⚠️ | httpfs binary read (Lambda) | Metadata extraction, file listing |
| Video (MP4, MOV) | ⚠️ | httpfs binary read (Lambda) | File catalog, size tracking |
| Documents (PDF, DOCX) | ⚠️ | httpfs binary read (Lambda) | File listing, pipeline trigger |
| Audio (WAV, MP3) | ⚠️ | httpfs binary read (Lambda) | File catalog, metadata query |
| Binary / Archives | ⚠️ | httpfs binary read (Lambda) | Download, custom processing |

DuckDB is a SQL query engine for structured data (Parquet, CSV, JSON) but can read binary files via httpfs. It has no built-in file catalog or unstructured data processing capabilities.

**Patterns for unstructured data workflows:**
1. **File catalog query** — Query file listings on S3 AP as metadata tables
2. **Metadata extraction** — Read Parquet metadata (row counts, schema) at high speed
3. **Pipeline integration** — Extract file paths with DuckDB, process with Lambda/Bedrock

```sql
-- Query file listings on S3 AP (glob pattern)
SELECT filename, size
FROM glob('s3://<ap-alias>/documents/*.pdf');

-- Extract processing targets from metadata table
SELECT file_path, file_size, last_modified
FROM file_catalog
WHERE file_type = 'image/jpeg' AND processed = false;
```

**Recommended alternative for unstructured data on FSx for ONTAP:**
- Use **AWS Lambda** for serverless file processing ([AWS tutorial](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/tutorial-process-files-with-lambda.html))
- Use **Amazon Bedrock** for RAG over documents ([AWS tutorial](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/tutorial-build-rag-with-bedrock.html))
- Use **Snowflake** (Directory Table + GET_PRESIGNED_URL) for file catalog and secure URL generation
