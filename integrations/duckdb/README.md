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

`template.yaml` attaches the function to a VPC. The Lambda run recorded below placed it outside a VPC and used an internet-origin access point.

## Key Features

- **Zero infrastructure**: DuckDB runs in-process (no database server)
- **Lambda deployment**: Serverless, pay-per-invocation, arm64 Graviton
- **Parquet pushdown**: DuckDB documents predicate and projection pushdown for Parquet. Bytes read through an access point were not measured here (`notebooks/02_pushdown_verification.py` exists; no result is recorded)
- **Write-back**: COPY results to FSx for ONTAP as Parquet/CSV
- **Warm query time**: 50-168 ms on one 144 KB Parquet file in Lambda (1,024 MB, single runs, 2026-12-24)

## Status

| Run | Date | DuckDB | Where | Data | What ran |
|---|---|---|---|---|---|
| Local | 2026-05-23 | 1.4.4 + `httpfs` | macOS laptop over the internet, internet-origin access point, UNIX `root` | Parquet, 10,000 rows and 5,000,000 rows, 7 columns | Read, `GROUP BY`, window function, `COPY ... TO` |
| Lambda and local | 2026-12-24 | 2.0.1 | See [Lambda verification](#lambda-verification-duckdb-201) | One 144,340-byte Parquet file | Read, aggregation, write-back, Athena routes |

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

**Layer.** `lambda/build_layer.sh` now defaults to DuckDB 2.0.1. Without Docker it downloads the prebuilt `manylinux_2_28_aarch64` cp312 wheel (22 MB) and unzips it into `python/`; this path was run. The Docker path was not run in this verification.

**DuckDB 1.1.3 (previous default).** With the 1.1.3 aarch64 wheel as the layer, `INSTALL httpfs` returned HTTP 404 for `v1.1.3/linux_arm64_gcc4/httpfs.duckdb_extension.gz` in 2 of 2 invocations on 2026-12-24, so no query ran. DuckDB 2.0.1 is the tested version. The layer in this directory defaults to 2.0.1. <!-- spoke-checked: aws-service (the sibling repositories hold nothing on DuckDB httpfs; this concerns the DuckDB extension repository, not an AWS service) -->

**Not tested.**

- Lambda attached to a VPC (with a NAT Gateway, or with a VPC-scoped access point). `template.yaml` still deploys into a VPC and was not deployed in this run.
- Bundling the httpfs extension in the layer to avoid the runtime download.
- Credential expiry in a cached connection (see [design and operations](../../docs/en/duckdb-design-and-operations.md#lambda-operation)).
- Files larger than 144 KB, concurrency, and CloudTrail data events.
- The Docker build path of `build_layer.sh`.

Evidence: [`verification-pack/duckdb-local/evidence/2026-12-24/evidence-record.yaml`](../../verification-pack/duckdb-local/evidence/2026-12-24/evidence-record.yaml)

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
| A function that runs where the data is read | DuckDB in Lambda (this integration) | The layer in this directory defaults to DuckDB 2.0.1, which ran in Lambda on 2026-12-24 ([Lambda verification](#lambda-verification-duckdb-201)). The extension is downloaded at run time and the function needs outbound internet access. Large or repeated scans share throughput with NFS/SMB clients: see [live volume or a copy](../../docs/en/duckdb-design-and-operations.md#live-volume-or-a-copy) |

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

`deploy.sh` needs Docker to build the layer; the layer that was tested was built without Docker with `build_layer.sh`. Teardown: `scripts/cleanup.sh`; delete the layer bucket separately. Not run: the Docker path and `deploy.sh` itself.

## Directory Structure

```
integrations/duckdb/
├── template.yaml                  ← CloudFormation (Lambda + Layer + IAM)
├── deploy.sh                      ← Deployment automation
├── params.example.json            ← Parameter template
├── lambda/
│   ├── handler.py                 ← Lambda function (DuckDB query executor)
│   └── build_layer.sh             ← Layer builder (Docker, arm64)
├── notebooks/
│   ├── 01_local_queries.py        ← Local DuckDB queries on FSx for ONTAP
│   ├── 02_pushdown_verification.py ← Predicate pushdown tests
│   └── 03_write_back.py           ← Write results to FSx for ONTAP
├── scripts/
│   ├── validate_connectivity.py   ← Connectivity validation
│   └── cleanup.sh                 ← Resource cleanup
└── tests/results/                 ← Query metrics output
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
