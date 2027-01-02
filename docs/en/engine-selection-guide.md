# Engine Selection Guide

**English** | [日本語](../ja/engine-selection-guide.md)

> Choose the right analytics engine for your FSx for ONTAP S3 Access Point use case based on cost, governance needs, and AI readiness.

---

## Quick Decision Table

| Primary Question | Recommended Engine | Access Pattern | Governance | AI Readiness | PoC Cost (1 day) |
|---|---|---|---|---|---|
| "Cheapest way to query NAS data" | DuckDB Lambda | No load step | IAM role, access point policy and file system user; no column or row control | Discovery / profiling | ~$0.01 |
| "Serverless SQL, no infrastructure" | Athena | Zero-copy | Glue + Lake Formation | Discovery → curated dataset | ~$0.05 |
| "Serverless SQL in the DuckDB dialect" (Preview) | Athena DuckDB engine | No load step | Glue (Lake Formation-managed locations are not readable in the Preview) | Discovery → curated dataset | Billed per DPU-millisecond; see [estimating a DuckDB-engine query](#estimating-a-duckdb-engine-query) and the [measured run](../../integrations/duckdb/README.md#duckdb-on-aws-after-reinvent-2026) |
| "Need Spark ETL with write-back" | EMR Serverless | Zero-copy (read) + write to FSx for ONTAP | IAM | Curated Parquet / Iceberg creation | ~$0.50 |
| "Need DWH JOINs + enterprise governance" | Redshift Spectrum + Lake Formation | Zero-copy | Lake Formation (column/row/tag) | Governed analytics | ~$1.50 |
| "Need AI on NAS data (summarize, RAG, sentiment)" | Snowflake External Table + Cortex | Zero-copy | Snowflake RBAC + Tags | AI-ready (Cortex AI immediate) | ~$5 |
| "Already use Databricks, need full UC + ML" | DataSync → S3 → UC | With S3 sync | Unity Catalog (full) | Full ML/AI (Mosaic AI, Feature Store) | ~$10 |
| "Can we write Iceberg or Delta on FSx for ONTAP?" | Iceberg: yes with Athena and the Glue Data Catalog (small tables measured). Delta Lake: no (HTTP 501). Hudi: not tested | Read: zero-copy. Write: depends on the writer ([table formats](#open-table-format-considerations)) | Depends on engine | Depends on engine | ~$0.50 |

---

## When FSx for ONTAP + S3 AP Applies (vs S3-only)

| Consideration | S3 only | FSx for ONTAP + S3 AP |
|---|---|---|
| Existing NFS/SMB workloads | Must migrate or maintain dual paths | No change — existing apps continue on NFS/SMB |
| Storage efficiency | No dedup/compression | ONTAP dedup + compression (1.5–2x typical) |
| Point-in-time recovery | S3 Versioning (per-object, costly at scale) | ONTAP Snapshot (volume-level, instant, space-efficient) |
| Dev/test data provisioning | Full copy required | FlexClone (instant zero-copy clone) |
| Multi-protocol access | S3 only | NFS + SMB + S3 on same data simultaneously |
| Application changes needed | Yes (rewrite to S3 SDK) | No (NFS/SMB unchanged, S3 AP is additive) |

---

## Architecture Patterns by Engine

### Pattern A: Read-Only Analytics (Athena, DuckDB, Redshift Spectrum)

```
Analytics Engine → (S3 API) → S3 Access Point → FSx for ONTAP Volume
```

- Register as External Table / External Stage
- Query Parquet, CSV, JSON, ORC files directly
- No write-back to FSx for ONTAP required

### Pattern B: Read-Write ETL (EMR Spark, Glue)

```
FSx for ONTAP → S3 AP → EMR/Glue (transform) → S3 AP → FSx for ONTAP (curated)
```

- Raw → Bronze → Silver → Gold (Medallion)
- Write-back works for Parquet/CSV. For Iceberg it depends on the writer; for Delta Lake it does not work ([table formats](#open-table-format-considerations))

### Pattern C: External Platform with S3 AP ARN (Snowflake)

```
Snowflake → External Stage (AWS_ACCESS_POINT_ARN) → S3 AP → FSx for ONTAP
```

- Requires explicit AP ARN in stage configuration
- Full SELECT + External Table support verified ([evidence](../../verification-pack/snowflake/evidence/2026-05-24/evidence-record.yaml), ap-northeast-1)

### Pattern D: Sync-Based (Databricks)

```
FSx for ONTAP → DataSync → S3 → Unity Catalog (Delta tables)
```

- Used when the platform cannot directly consume S3 AP ARN
- Adds latency (sync interval) but enables full platform features

### Pattern E: OpenSharing (Zero-Copy Governed Access) — Provider Side Verified, Native Recipient Not Verified

```
FSx for ONTAP → OpenSharing Server → Catalog → Lakehouse Compute
```

- Provider side verified: an OpenSharing server vends prefix-scoped STS credentials (directory access) and a recipient reads the FSx for ONTAP S3 Access Points directly with them. Presigned URLs also worked but are the fallback ([details](opensharing-integration-analysis.md))
- Not verified: whether a Unity Catalog recipient consumes a share backed by FSx for ONTAP S3 Access Points natively
- Reference server: [opensharing-server](../../integrations/opensharing-server/README.md)
- See [OpenSharing Integration Analysis](opensharing-integration-analysis.md)

---

## Open Table Format Considerations

FSx for ONTAP S3 Access Points do **not** support conditional writes (`If-None-Match`). This means:

| Format | Read | Write |
|---|---|---|
| Delta Lake | Works | Returns HTTP 501 |
| Apache Iceberg, catalog = AWS Glue Data Catalog, writer = Athena engine version 3 or the Athena DuckDB engine (Preview) | Works (2026-08-06 and 2026-12-24; small tables) | Works. The commit is a pointer update in the catalog, not a conditional write on the access point ([Iceberg spec](https://iceberg.apache.org/spec/), "Metastore Tables"). Data, delete and metadata files were listed on the access point |
| Apache Iceberg, writer = Spark on EMR Serverless with S3FileIO | Not tested | Fails (`NullPointerException` on the alias, 2026-08) |
| Apache Hudi | Not tested | Not tested |

**Recommended approach**: Choose the writer first. Athena with the Glue Data Catalog wrote Iceberg to an access point in the measured runs. Where the writer is not one of those, or the table is Delta Lake, read source data from FSx for ONTAP via S3 Access Points and write managed tables to native S3. Details and evidence are in the [compatibility matrix](compatibility-matrix.md).

### Iceberg format version

Athena engine version 3 creates Iceberg v2 tables ([AWS documentation](https://docs.aws.amazon.com/athena/latest/ug/querying-iceberg-creating-tables.html)). Iceberg v3 replaces position delete files with deletion vectors ([Iceberg spec](https://iceberg.apache.org/spec/)). AWS documents engine version 3 as unable to read or write v3 tables, and the upgrade from v2 to v3 as one-way ([AWS Prescriptive Guidance, read 2026-12-25](https://docs.aws.amazon.com/prescriptive-guidance/latest/apache-iceberg-on-aws/working-with-iceberg-tables-by-using-athena-sql-queries.html)). The AWS announcement post says the DuckDB engine reads and writes v3 ([post, read 2026-12-25](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4)); the two statements are about different engines and this repository tested neither. Engine version 3 is also the engine that runs `OPTIMIZE` and `VACUUM` for tables the DuckDB engine writes. Keep tables on format-version 2 while engine version 3 must read or maintain them. This repository tested v2 only. Not tested: v3 tables on an access point, the DuckDB engine on v3, and the DuckDB 2.0.1 `iceberg` extension on v3.

### Names used in this repository

- **Athena DuckDB engine**: the workgroup engine (Preview).
- **DuckDB Athena extension**: a DuckDB extension that attaches such a workgroup from a notebook or laptop.
- **DuckDB in Lambda**: the open-source library in your own function.

For the Preview, the design and operation points are in [DuckDB design and operations](duckdb-design-and-operations.md).

### Multi-Platform Bridge via Iceberg

For environments using both Snowflake and Databricks, open Iceberg format enables cross-platform sharing:

```
FSx for ONTAP (source) → S3 AP / DataSync → S3 → Snowflake Managed Iceberg Table
                                                          ↓
                                                Same Iceberg on S3
                                                          ↓
                                    Athena (reads it through a Glue table)
```

Measured on 2027-01-02 with a small table: Snowflake wrote the Managed Iceberg table to a standard S3 bucket, and Athena read the same rows through a Glue table. On 2027-01-03, Databricks Unity Catalog read the same kind of table through Snowflake catalog federation (a foreign catalog on a connection to Snowflake) and returned the same values; the earlier attempt with hand-made Glue table definitions had not read it as a table. On that path Databricks reads the files directly, so Snowflake masking and row access policies were not applied, and Unity Catalog row filters and column masks were ([evidence](../../verification-pack/snowflake/evidence/2027-01-03/iceberg-federation-log.md)). EMR was not tried. The diagram shows the engine confirmed on 2027-01-02. Data ownership stays with the bucket owner, and each platform applies its own governance layer.

---

## Cost Comparison Summary

| Engine | Monthly cost (idle) | Per-query cost | Best for |
|---|---|---|---|
| DuckDB Lambda | $0 | ~$0.00001 (calculated; conditions below the table) | Ad-hoc exploration, profiling |
| Athena | $0 | $5/TB scanned | Serverless SQL, infrequent queries |
| Athena DuckDB engine (Preview) | $0 | 0.35 USD per DPU-hour (example rate on the [Athena pricing page](https://aws.amazon.com/athena/pricing/), read 2026-12-25), billed per millisecond with a 100 ms minimum | Serverless SQL where the DuckDB dialect is wanted; Delta Lake, Hudi, ORC and Lake Formation-managed locations stay on engine version 3 |
| EMR Serverless | $0 | ~$0.05/job (small) | ETL, Spark workloads |
| Redshift Spectrum | Cluster cost | $5/TB scanned | Enterprise DWH with governance |
| Snowflake | Credit-based | ~$2/credit | Multi-cloud, AI/Cortex |
| Databricks (via DataSync) | Cluster/Serverless | DBU-based | Full ML/AI platform |

DuckDB Lambda per-query figure: Lambda GB-seconds at the arm64 price plus the request charge, for a 1,024 MB function running 0.05 to 1.7 s (the 2026-12-24 measurements on a 144 KB file). It excludes access point request charges and any NAT gateway. Calculated, not measured; the Lambda price was not looked up for this edit.

Storage-side cost: provisioned throughput capacity of the file system is billed whether or not queries run. If analytics scans take throughput that NFS or SMB clients need, the extra MBps is part of the query cost. See [live volume or a copy](duckdb-design-and-operations.md#live-volume-or-a-copy).

### Estimating a DuckDB-engine query

Cost = DPUs used x run seconds x 0.35 / 3,600, with a 100 ms minimum ([Athena pricing](https://aws.amazon.com/athena/pricing/), read 2026-12-25). Athena picks the compute size inside the workgroup's DPU range, so table layout changes the bill. One published measurement on a TPC-DS SF10 Iceberg v2 table in Tokyo ([source](https://nttdocomo-developers.jp/entry/2026/12/24/090000_14), read 2026-12-25; not reproduced here) saw about 100 s on 12 DPU, about 0.116 USD per query, before compaction (1,498 data files, 51,875 delete files) and 1.5 to 1.9 s, about 0.00008 USD, after `OPTIMIZE ... REWRITE DATA USING BIN_PACK`. The source reports under 1 DPU-second per query after compaction, so the formula gives about 0.0001 USD or less; the 0.00008 USD is the source's figure. Engine version 3 on the same queries billed 0.00005 to 0.0004 USD by scanned bytes. This repository has not measured any of these numbers; its own runs returned no DPU values (see the [operations page](duckdb-design-and-operations.md#cost-and-controls)).

For detailed cost modeling, see [Cost Estimation](../adoption-guide/cost-estimation.md).

---

## Related Resources

- [Compatibility Matrix](compatibility-matrix.md) — Detailed platform support status
- [Architecture](architecture.md) — Full system architecture
- [Industry Solution Catalog](industry-solution-catalog.md) — 26 industries with recommended patterns
- [PoC Execution Guide](../implementation-guide/poc-execution-guide.md) — Step-by-step deployment
