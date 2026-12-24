🌐 **English** | [日本語](../ja/s3-tables-putrows.md)

# Writing rows into Amazon S3 Tables with PutRows

Amazon S3 Tables added a `PutRows` API in November 2026. A producer sends rows in one API call, and S3 Tables validates them, writes Parquet files and commits them to an Apache Iceberg table. This page is for readers who curate data that lives on Amazon FSx for NetApp ONTAP (FSx for ONTAP) S3 Access Points into Iceberg tables in S3 Tables, and want to know whether PutRows replaces the PyIceberg `append` path this repository uses today. It separates what AWS documents from what one run in ap-northeast-1 measured.

## Summary

- **What it is.** `PutRows` appends rows to an S3 Tables table. Rows go in the request body as newline-delimited JSON or an Avro object container file. It does not update or delete rows.
- **Region.** The User Guide lists Asia Pacific (Tokyo) and Asia Pacific (Osaka) among the supported Regions. A call in ap-northeast-1 succeeded.
- **Measured.** One run read a 10,000-row Parquet file through an FSx for ONTAP S3 Access Point, wrote it with one PutRows request, and read it back with Amazon Athena and DuckDB 2.0.1. Count, sums and the group-by result equal a computation made directly from the source file.
- **Limit that differs between AWS pages.** The API reference says 500,000 rows per request. The quotas page says 100,000. The service rejected 100,001 rows in this run.
- **Not covered.** Avro payloads, concurrent producers, schema changes during ingestion, partitioned tables and SSE-KMS were not tested.

## Where PutRows fits in this repository's pattern

The repository's [Iceberg Metadata Catalog](iceberg-metadata-catalog.md) writes metadata about files on an FSx for ONTAP S3 Access Point into S3 Tables with the PyIceberg SDK (`append`). Other integrations here read Parquet from an access point and curate it into Iceberg.

| Question | PyIceberg `append` | `PutRows` |
|---|---|---|
| What does the writer need? | An Iceberg catalog client, Arrow tables, and the Iceberg commit protocol in the producer | One S3 Tables API call with a JSON or Avro body |
| Who commits to the table? | The producer, so concurrent writers can hit commit conflicts | S3 Tables, which merges rows from all producers |
| File layout | The producer decides; small files rely on compaction | S3 Tables writes Parquet toward the table's target file size |
| Row updates and deletes | Supported through Iceberg engines | Not supported; use an Iceberg engine |
| Deduplication of retries | Depends on the producer | None; delivery is at least once |

This page does not say which to choose. PutRows suits producers that emit small batches often and want S3 Tables to own file layout and commits. `append` from Arrow suits batch jobs that already hold a full table and need transactions with other Iceberg operations. A sequence that curates files from an S3 Access Point can use either.

## Documented behavior

Everything in this section comes from the AWS pages listed under [Sources](#sources), read in full on 2026-12-24.

- `PutRows` writes rows to the `default` channel of a table. Only one channel per table, named `default`, is supported. AWS creates it on the first write.
- The request is `POST /tables/rows` with `tableArn`, `payloadFormat` (`JSON` or `AVRO`), the payload, and a payload checksum. The AWS SDKs compute the checksum. The response is `{"acceptedRows": N}`.
- JSON payloads are newline-delimited (NDJSON), UTF-8, with `\n` as the only line delimiter, no blank lines, no JSON array. Avro payloads are one object container file with the writer schema embedded.
- A request succeeds or fails as a whole. Every row is validated against the table's current Iceberg schema before acceptance.
- Delivery is at least once. A retry after a lost response can write the rows twice.
- Rows become queryable "typically within a minute, and in as little as 10 seconds for high-throughput workloads".
- Other engines can write to the same table through the S3 Tables Iceberg REST endpoint. While accepted rows are not yet committed, AWS blocks schema changes and other commits that could keep those rows from committing.
- The table must be Iceberg format version 2 or 3 and must not use Iceberg table encryption. SSE-S3 and SSE-KMS table buckets are supported; with SSE-KMS the service principal `putrows.s3tables.amazonaws.com` needs `kms:GenerateDataKey` and `kms:Decrypt` on the key.
- Permissions: `s3tables:GetTableData`, `s3tables:PutTableData`, `s3tables:GetTableMetadataLocation` and `s3tables:UpdateTableMetadataLocation`. There is no `s3tables:PutRows` action. `s3tables:GetChannel` is needed only for `GetChannel`.
- PutRows calls are recorded as CloudTrail data events and, when enabled, in server access logs. CloudWatch publishes PutRows metrics for every table that PutRows writes to.

### Quotas

| Quota | Default | Adjustable |
|---|---|---|
| Request payload size | 50 MiB (52,428,800 bytes), applied to the compressed body, the uncompressed body and the decoded data | No |
| Rows per request | 100,000 (quotas page) or 500,000 (API reference page) | No |
| Distinct partition values per request | 1,000 | No |
| Requests per second per table | 1,000 | No |
| Data throughput per table | 10 GB/s | No |
| Table schema size | 1 MB | No |

### Regions and pricing

The Setting up PutRows page lists these Regions: US East (N. Virginia, Ohio), US West (N. California, Oregon), Asia Pacific (Hyderabad, Malaysia, Mumbai, Osaka, Seoul, Singapore, Sydney, Tokyo), Canada (Central), Europe (Frankfurt, Ireland, London, Paris, Spain, Stockholm) and South America (São Paulo). A December 2026 What's New post names nine Regions added after the launch.

The S3 pricing page states that PutRows charges for the uncompressed data inserted, and not for input encoding or field names, and that the destination table's storage, object monitoring and maintenance charges also apply. The per-GB PutRows rate was not retrieved when this page was written; check the S3 pricing page for the rate in your Region. The announcement's "up to 80% lower cost" compares PutRows with building and running your own streaming ingestion, and this page did not measure it.

## Measured run

### Conditions

| Item | Value |
|---|---|
| Date and Region | 2026-12-24, ap-northeast-1 |
| Source | 10,000-row Snappy Parquet file, 224,994 bytes, generated locally and stored on a disposable 1 GB UNIX-style FSx for ONTAP volume behind an internet-origin S3 Access Point (UNIX user root) |
| Destination | A disposable table bucket with one Iceberg table of seven columns (long, microsecond timestamp, 2 strings, double, int, boolean) |
| Writer | boto3 1.45.8 from a workstation. AWS CLI 2.38.3 did not have an `s3tables put-rows` subcommand |
| Readers | Amazon Athena engine v3; DuckDB 2.0.1 with the `iceberg` extension |
| Repetitions | One run. Visibility timing was observed twice |

### Write path

1. `GetObject` on the access point alias returned the Parquet file; its SHA-256 equals the local file's.
2. pyarrow converted the rows to NDJSON (1,306,619 bytes). Timestamps were written as `YYYY-MM-DDTHH:MM:SS.ffffff` strings.
3. One `put_rows` call returned `acceptedRows: 10000` with HTTP 200 in 1.45 s. `get_channel` returned `state: active` with 0 buffered rows.

### Read-back and control

The control is a computation from the source file with pyarrow, which involves none of S3 Tables, Athena or DuckDB. Each row is a query result compared with that computation.

| Check | Source file | Athena | DuckDB 2.0.1 |
|---|---|---|---|
| Row count | 10,000 | 10,000 | 10,000 |
| Sum of `amount` | 5,006,129.27 | 5,006,129.27 | 5,006,129.27 |
| Sum of `count` | 253,499 | 253,499 | 253,499 |
| Earliest and latest `event_time` | 2026-11-01 00:00:00 and 2026-11-05 06:46:03.000999 | same | not queried |
| Rows with `flag` true in ap-northeast-1, eu-west-1, us-east-1 | 1,655 / 1,660 / 1,609 | same | same |
| Sum of `amount` for those rows | 829,675.09 / 823,212.97 / 811,061.28 | same | same |

A second writer (for example PyIceberg `append` of the same rows) was not run, so the table contents were compared with the source and not with another writer's output.

### Visibility and retries

- The first DuckDB read about 15 s after the request returned 0 rows. A read about 65 s after returned all 10,000.
- On a second table, 5 rows were sent in two requests. Both returned `acceptedRows: 5`. The rows were first seen 34.1 s after the first request, with polls every 5 s, and the table held 10 rows. PutRows did not deduplicate.

### Limits and errors observed

Every rejection returned HTTP 400. The table lists the error code and the start of the message.

| Request | Result |
|---|---|
| 100,000 rows | Accepted |
| 100,001 rows | `BadRequestException`: payload exceeds the maximum of 100000 rows |
| 500,001 rows | `BadRequestException`: payload exceeds the maximum of 100000 rows |
| About 60 MB payload (100 rows of 600 KB each) | `BadRequestException`: The request body exceeds the maximum allowed size. |
| JSON array, blank line between rows, or CRLF delimiter | `BadRequestException`: the payload is not valid JSON |
| Empty payload | `ValidationException`: Member must not be null |
| Key that is not a table column | `SchemaValidationException`: the row has a column the table does not define |
| Required column missing | `SchemaValidationException`: a required column is missing or null |
| String `"abc"` in a double column | `SchemaValidationException`: a value does not match its column's type |
| Timestamp with `+01:00` offset in a `timestamp` (no zone) column | `SchemaValidationException`: a value does not match its column's type |
| `channelId` other than `default` | `BadRequestException`: The requested channel is not supported. Use the 'default' channel. |

The message for a schema error names the row index (`Row at index 0`) but, in these probes, not the column.

## Reading the table back

### Athena

Athena reaches an S3 Tables table through a Glue federated catalog. In this account the existing `s3tablescatalog` is under Lake Formation control, and the calling role is not a Lake Formation administrator, so a new table bucket did not appear in it. The run did not change Lake Formation settings. It created a Glue catalog for the single table bucket with the connection `aws:s3tables` and the default permissions granted to `IAM_ALLOWED_PRINCIPALS`, ran Athena with `Catalog=<that catalog>`, and deleted the catalog afterwards. If your account already integrates S3 Tables through `s3tablescatalog` with your role authorized, use the documented route instead. Whether the per-bucket catalog route is a supported pattern was not checked against AWS documentation in this run. <!-- spoke-checked: aws-service -->

### DuckDB 2.0.1

```sql
INSTALL aws; INSTALL httpfs; INSTALL iceberg;
LOAD aws; LOAD httpfs; LOAD iceberg;
CREATE SECRET (TYPE s3, PROVIDER credential_chain, CHAIN 'sso;env;config', REGION 'ap-northeast-1');
ATTACH 'arn:aws:s3tables:ap-northeast-1:<account-id>:bucket/<table-bucket>' AS tb
  (TYPE iceberg, ENDPOINT_TYPE s3_tables);
SELECT count(*) FROM tb.<namespace>.<table>;
```

The credential chain used an IAM Identity Center session; no access key was created or exported. In DuckDB 2.0.1's Python client, `Relation.fetchone()` raises an error; use `fetchall()`.

## What was not tested

- Avro payloads, gzip-compressed request bodies and tables in SSE-KMS table buckets (technical scope not reached in one run).
- Concurrent producers, sustained throughput and `TooManyRequestsException` behavior (needs a load test outside a sub-dollar run).
- Schema changes while rows are buffered, and partitioned tables.
- Table maintenance and compaction over days.
- Reading the access point from inside a VPC, and an access point on a volume with NTFS security style.
- The PutRows per-GB price (rate text not retrieved).

## Sources

- [What's New: Amazon S3 Tables now support writing rows directly into Apache Iceberg tables at up to 80% lower cost (November 2026)](https://aws.amazon.com/about-aws/whats-new/2026/11/amazon-s3-tables-direct-streaming-ingestion/)
- [What's New: direct streaming ingestion in 9 additional AWS Regions (December 2026)](https://aws.amazon.com/about-aws/whats-new/2026/12/amazon-s3-tables-direct-streaming-ingestion-additional-regions/)
- [Directly ingest data into S3 Tables using PutRows](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows.html) and its sub-pages: [How PutRows works](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-how-it-works.html), [Setting up PutRows](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-setting-up.html), [Writing rows with PutRows](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-writing.html), [Payload formats](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-payload-formats.html), [Writing rows in JSON](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-json.html), [Best practices, monitoring, and troubleshooting](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-monitoring.html)
- [PutRows API reference](https://docs.aws.amazon.com/AmazonS3/latest/API/API_s3Buckets_PutRows.html)
- [S3 Tables Regions, endpoints, and service quotas](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-regions-quotas.html)
- [Amazon S3 pricing](https://aws.amazon.com/s3/pricing/) (Tables section)
- Evidence record for the measured run: [verification-pack/s3-tables-putrows/evidence/2026-12-24/evidence-record.yaml](../../verification-pack/s3-tables-putrows/evidence/2026-12-24/evidence-record.yaml)
