# DuckDB Integration

🌐 **English** | [日本語](docs/ja/README.md)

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
- **Parquet-native**: Reads Parquet files directly from S3 with predicate pushdown
- **Zero-copy**: No ETL needed — query files where they are

![DuckDB Web Shell](../../docs/images/duckdb-web-shell.png)
*DuckDB Web Shell — Try SQL queries in your browser at [shell.duckdb.org](https://shell.duckdb.org)*

**Why DuckDB for FSx for ONTAP?**
- Query Parquet/CSV/JSON on FSx for ONTAP S3 AP without provisioning any analytics infrastructure
- Deploy in Lambda for serverless, pay-per-invocation analytics ($0 when idle)
- No session policy issues (unlike Databricks/Snowflake) — uses direct IAM credentials
- Sub-second queries on millions of rows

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
                    └── S3 AP (VPC-scoped) ──→ FSx for ONTAP     └── S3 AP ──→ FSx for ONTAP
```

## Key Features

- **Zero infrastructure**: DuckDB runs in-process (no database server)
- **Lambda deployment**: Serverless, pay-per-invocation, arm64 Graviton
- **Parquet pushdown**: Predicate and projection pushdown for minimal data transfer
- **Write-back**: COPY results to FSx for ONTAP as Parquet/CSV
- **Sub-second queries**: Warm Lambda queries in 200-500ms

## Status: ✅ Functional Verified (2026-05-23)

Verified locally with DuckDB 1.4.4 + httpfs on FSx for ONTAP S3 AP (internet-origin).
- Read: 10K rows in 628ms, 5M rows in 779ms
- Aggregation: GROUP BY in 1.2s, Window function in 1.0s
- Write-back: COPY TO Parquet in 304ms
- Lambda deployment: Ready (template.yaml + handler.py complete)

## DuckDB on AWS after re:Invent 2026
Announced on 2026-12-01 ([DuckDB blog](https://duckdb.org/2026/12/01/duckdb-scales.html), [AWS post](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4)). Amazon Athena powered by DuckDB and the Athena and Redshift extensions for DuckDB are in Preview; general availability is planned for 2027. Native DuckDB in Amazon EMR and Amazon Redshift is announced as coming soon.

One run on 2026-12-24 in `ap-northeast-1` (one 144 KB Parquet file, a disposable volume and an internet-origin access point; DuckDB 2.0.1) gave these results ([evidence](../../verification-pack/athena-duckdb/evidence/2026-12-24/evidence-record.yaml)):

| Route | What ran against the FSx for ONTAP S3 Access Point | Result |
|---|---|---|
| DuckDB 2.0.1, `httpfs`, local | `read_parquet`, `glob`, `COPY ... TO` | Same rows as an ordinary S3 bucket |
| Athena DuckDB engine | `SELECT` on a Glue table, `CREATE TABLE AS`, `INSERT INTO`, `COPY ... TO`, Iceberg `CREATE`/`INSERT`/`UPDATE`/`DELETE` | Succeeded; Athena engine version 3 read the written data |
| DuckDB 2.0.1 + Athena extension | `ATTACH` a DuckDB workgroup, `SELECT`, `ATHENA_QUERY()`, `INSERT INTO` | Succeeded |

How to choose between the routes:

| If you want | Use | Constraint |
|---|---|---|
| No infrastructure, pay per query, a Glue table over the access point | Athena DuckDB engine | Preview. Billed per DPU-hour (price list entry for Tokyo on 2026-12-24: 0.35 USD) instead of 5 USD per TB scanned. Delta Lake, Hudi, ORC, partition projection and Lake Formation-managed locations are not readable (AWS documentation) |
| DuckDB SQL from a notebook or laptop, with the work done in Athena | DuckDB + Athena extension | Needs a DuckDB workgroup. A direct join of an Athena table with a local file reads the whole table first |
| A function that runs where the data is read | DuckDB in Lambda (this integration) | The layer in this directory is still pinned to DuckDB 1.1.3. A DuckDB 2.0.1 wheel for Python 3.12 on arm64 exists on PyPI; it has not been run in Lambda here |

Not tried in this run: DuckDB Scales (available in Athena only, Preview), the Redshift extension, and VPC-origin access points with the DuckDB engine.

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
