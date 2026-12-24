# DuckDB on Amazon FSx for NetApp ONTAP S3 Access Points: design and operations

🌐 **English** | [日本語](../ja/duckdb-design-and-operations.md)

For a data engineer or platform architect who plans to run DuckDB SQL (the Athena DuckDB engine, the DuckDB Athena extension, or DuckDB in Lambda or on EC2) against data on Amazon FSx for NetApp ONTAP (FSx for ONTAP) through S3 Access Points, and who needs to decide where it runs, what it can disturb, what it costs and how to operate it. The runs behind this page used one 144 KB Parquet file on a disposable volume (see [Measured, documented and not measured](#measured-documented-and-not-measured)). Read the numbers as functional results, not as capacity figures.

Terms: "engine version 3" is the Athena SQL engine that is not DuckDB. "Preview" is the status AWS documents for Amazon Athena powered by DuckDB (general availability announced for 2027). AWS documentation was read on 2026-12-25.

## Which route to choose

| Route | Choose it when | Do not choose it when |
|---|---|---|
| Athena DuckDB engine (Preview) | You want serverless SQL over a Glue table whose location is an access point alias, with no code to deploy | The table is Delta Lake, Hudi or ORC, uses partition projection, or has a location registered with Lake Formation. The tables need `OPTIMIZE`, `VACUUM` or `MERGE INTO`. The workload is production (AWS advises staying on engine version 3 until general availability) |
| DuckDB Athena extension | You work in a notebook or on a laptop and want DuckDB SQL while Athena does the heavy work | You need the controls Lake Formation provides (see [Security posture](#security-posture)) |
| DuckDB in Lambda or on EC2 | You need a small function next to the data, custom code, or `COPY ... TO` write-back without a Glue table | The scan is large or repeated (see [Live volume or a copy](#live-volume-or-a-copy)), or the work needs more than one machine |

What the DuckDB engine can gain, from a published measurement on Amazon S3 that was not reproduced here: on a compacted Iceberg table of tens of MB, the DuckDB engine billed about 0.00008 USD per query (engine version 3: 0.00005 to 0.00041 USD) and finished in 1.5 to 1.9 s, while the same table before compaction billed about 0.116 USD per query ([source](https://nttdocomo-developers.jp/entry/2026/12/24/090000_14), read 2026-12-25). The source states that the "50% lower cost" figure applies to queries over 100 GB. A smaller reproduction on an FSx for ONTAP access point is under "Layout drives the DuckDB-engine bill".

Related pages: [engine selection guide](engine-selection-guide.md), [integration README](../../integrations/duckdb/README.md).

## Live volume or a copy

An access point reads the same volume that NFS and SMB clients use. AWS states that the throughput and requests per second you can drive to the file system through the S3 API depend on the file system's provisioned throughput ([AWS documentation](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/accessing-data-via-s3-access-points.html), read 2026-12-25). Analytics scans therefore share one throughput pool with production clients.

| Situation | Choose | Reason |
|---|---|---|
| Ad hoc, small scans, measured headroom, data changes rarely | The live volume | No copy, current data |
| Large or repeated scans, or NFS/SMB writers are active | A copy on a separate volume or file system with its own access point. DataSync makes an ordinary volume copy. A FlexClone volume or a SnapMirror destination can serve as the copy only if an access point can be attached to it (open, see below) | Isolates throughput and gives a stable view |
| Multi-file table commits written over NFS/SMB | A copy taken after the commit | A read during a write can return incomplete data ([S3 access point design considerations](s3ap-design-considerations.md)) |

Sizing steps before the first scan of a live volume:

1. Estimate bytes scanned per query times queries per hour, and divide by 3,600 for MB/s.
2. Compare with the throughput capacity minus the peak NFS/SMB traffic. Read both from the file system's Amazon CloudWatch metrics ([monitoring documentation](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/monitoring-cloudwatch.html)).
3. Cap the engine: DuckDB `SET threads`, Lambda reserved concurrency, the Athena workgroup DPU range.
4. Run the first scan outside peak hours and watch the production clients' latency.

Two more points for live volumes. `read_parquet('s3://<alias>/dir/*.parquet')` and `glob()` list the directory first, so each query enumerates that directory on the production volume. List a specific prefix, never the root, and keep files large and directories bounded; the file count at which listing becomes slow on FSx for ONTAP was not measured here. `COPY ... TO` writes the final key directly. If NFS or SMB clients read the same directory, write to a staging prefix and rename on the NFS side, or give the output a directory that production clients never read. What an NFS reader sees during an S3 PUT was not tested.

Provisioned throughput capacity is billed whether queries run or not. If analytics pushes the file system toward its limit, the price of the extra MBps belongs to the query cost.

Open: whether a SnapMirror destination volume or a FlexClone volume can have an access point attached; the AWS restrictions page lists no rule on volume type and states no answer. Test one access point creation on such a volume before designing around either (see the [access point restrictions](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-point-for-fsxn-restrictions-limitations-naming-rules.html)). Not measured (reason: time and budget): the effect of a DuckDB scan on NFS client latency. All runs used an otherwise idle file system.

## Identity and network

- **File system identity.** Each access point has an IAM access point policy and one UNIX or Windows file system user. After IAM allows a request, that user's permissions on the volume decide file access for every request ([AWS documentation](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/s3-ap-manage-access-fsxn.html)). Match the identity type to the volume's security style and give it the narrowest permissions the access point needs. The runs in this repository used UNIX `root` on a disposable volume, which is not a production choice. Access points attach only to file systems running ONTAP 9.17.1 or later, in the same Region and account as the volume ([AWS documentation](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-point-for-fsxn-restrictions-limitations-naming-rules.html), read 2026-12-25).
- **Network origin.** An internet-origin access point accepts requests from the internet if IAM allows them. Compensate with an access point policy that names the calling role (and, for an organization, `aws:PrincipalOrgID`), a permission boundary or service control policy on who can edit that policy, and CloudTrail data events on the access point. This page does not test the condition key. Keep data that must not leave the VPC on a VPC-origin access point and off the Athena engine. <!-- spoke-checked: aws-service (the Spokes hold nothing on IAM condition keys with access point policies; the search hits were unrelated service-role names and link lists) --> A VPC-origin access point accepts only requests from its VPC. Athena needs an internet-origin access point; every DuckDB-engine measurement here used one. VPC-origin access points with the engine were not tried. Details: [compatibility matrix](compatibility-matrix.md).
- **Lambda placement.** The Lambda run in this repository placed the function outside a VPC. `template.yaml` still attaches the function to a VPC and was not deployed in that run. For a VPC-attached function, an S3 gateway endpoint can block access to internet-origin access points ([networking](fsx-ontap-s3ap-networking.md)); use a NAT gateway, or a VPC-scoped access point with an S3 interface endpoint. A VPC-attached function also needs outbound internet access for the extension download (see [Lambda operation](#lambda-operation)).

## Table formats and maintenance

- **Iceberg format version.** Athena engine version 3 creates Iceberg v2 tables and does not read or write v3 tables. Upgrading a table from v2 to v3 is one-way, and the table can then no longer be queried from engine version 3 ([AWS Prescriptive Guidance](https://docs.aws.amazon.com/prescriptive-guidance/latest/apache-iceberg-on-aws/working-with-iceberg-tables-by-using-athena-sql-queries.html), read 2026-12-25). The AWS announcement post says the DuckDB engine reads and writes Iceberg v3 ([post](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4), read 2026-12-25). This repository tested neither, and the DuckDB engine cannot run `OPTIMIZE` or `VACUUM`. Keep tables on v2 while engine version 3 must read or maintain them. This repository tested v2 only.
- **Deletes accumulate.** `UPDATE` and `DELETE` on Athena write position-delete files (merge-on-read), and each later query must apply them.
- **Maintenance runs elsewhere.** The DuckDB engine does not support `OPTIMIZE`, `VACUUM`, snapshot expiry, orphan-file removal or compaction ([AWS documentation](https://docs.aws.amazon.com/athena/latest/ug/duckdb-considerations-limitations.html)). Run `OPTIMIZE ... REWRITE DATA USING BIN_PACK` and `VACUUM` on engine version 3, or enable the Glue Data Catalog table optimizers (compaction, snapshot retention, orphan file deletion; [AWS Glue documentation](https://docs.aws.amazon.com/glue/latest/dg/table-optimizers.html)). Engine version 3 `OPTIMIZE` and `VACUUM` ran on an access point table written by engine version 3 ([evidence](../../verification-pack/athena-iceberg/evidence/2026-08-06/evidence-record.yaml)); on a 2026-12-25 run, `OPTIMIZE ... REWRITE DATA USING BIN_PACK` turned 301 data files and 40 delete files into 1 data file (1.5 MB, 386,979 rows), and `VACUUM` took the objects under the table prefix from 1,832 to 148 once the snapshot age was set to 60 s ([evidence](../../verification-pack/athena-duckdb-compaction/evidence/2026-12-25/evidence-record.yaml)). Compaction of delete files written by the DuckDB engine was not run, and the Glue table optimizers were not run against an access point location.
- **What `VACUUM` needs.** The query execution role needs `s3:DeleteObject` on the location, and the file system user of the access point must be allowed to delete the files. Without the permission the statement succeeds and deletes nothing ([AWS documentation](https://docs.aws.amazon.com/athena/latest/ug/vacuum-statement.html), read 2026-12-25). Defaults: snapshots older than 5 days (432,000 s) are expired, at least 1 snapshot is kept, and 100 old metadata files are kept. Expired snapshots can no longer be used for time travel. Check the result by listing the files (or `$files`) before and after. On the 2026-12-25 run, `VACUUM` with the default retention removed no object (1,832 objects before and after); with `vacuum_max_snapshot_age_seconds` set to 60 and `vacuum_min_snapshots_to_keep` set to 1 it removed the unused files on an access point whose file system user is UNIX `root`. Not tested on an access point with the permission removed.
- **Layout drives the DuckDB-engine bill.** A published measurement ([source](https://nttdocomo-developers.jp/entry/2026/12/24/090000_14), read 2026-12-25; not reproduced here) reports, for an Iceberg v2 table of about 1,500 data files and 52,000 position-delete files in Tokyo, about 100 s per query on 12 DPU for the DuckDB engine before `OPTIMIZE ... BIN_PACK` and about 1.8 s after. Engine version 3 took 4 to 41 s before and 2 to 3 s after. Measured here on an FSx for ONTAP access point (single run per cell, `ap-northeast-1`, 2026-12-25; [evidence](../../verification-pack/athena-duckdb-compaction/evidence/2026-12-25/evidence-record.yaml)): an Iceberg v2 table of 301 data files (1.8 MB) and 40 delete files holding 386,979 rows, queried with `SUM(amount) GROUP BY store` for 1 day, 1 month, all days and all rows (median of 3 timed runs). Before `OPTIMIZE ... BIN_PACK` the DuckDB engine took 2.2, 6.1, 14.9 and 15.7 s and was billed 0.000093 to 0.011906 USD per query, because the same query ran on 1 DPU in some runs and on 8 DPUs in others; the run time did not change with the DPU count. After compaction it took 1.4 to 1.6 s on 1 DPU and was billed 0.000056 to 0.000076 USD. Engine version 3 took 3.0 to 3.2 s before and 1.0 to 2.0 s after, and was billed 0.00005 USD at the 10 MB minimum in both. The direction matches the published measurement and the size does not: this table had about a fifth of the data files and about 1/1,300 of the delete files, and its slowest query took 15.7 s, not about 100 s. Ten and 30 simultaneous copies of the 1-day query on the compacted table all succeeded: wall time 2.9 and 3.3 s on engine version 3 (summed cost 0.0005 and 0.0015 USD), 2.2 and 2.3 s on the DuckDB engine (0.000614 and 0.001916 USD).
- **Other readers.** The DuckDB `iceberg` extension reading a table the Athena engine wrote on an access point was not run. The DuckDB `iceberg` extension is a separate implementation from the Athena DuckDB engine. <!-- spoke-checked: aws-service (a search of the 15 sibling repositories for iceberg_scan found nothing; this concerns a DuckDB extension, not an AWS service) -->
- **Recovery.** A volume-level restore can leave an Iceberg table needing repair; see [recovery semantics](recovery-semantics.md).

How DuckDB reaches a table on the access point (documented; only the first two rows were run here). DuckDB needs a catalog to commit Iceberg writes ([DuckDB documentation, "Iceberg"](https://duckdb.org/docs/2.0/core_extensions/iceberg/overview), read 2026-12-24).

| Route | Catalog | Direction | Run here |
|---|---|---|---|
| Athena DuckDB engine | Glue Data Catalog | Read and write | Yes (2026-12-24) |
| DuckDB `athena` extension (`ATTACH` of a DuckDB workgroup) | The workgroup's Glue tables; the query runs in Athena | Read and `INSERT` | Yes (2026-12-24) |
| DuckDB `glue` extension (Hive tables), or `iceberg` extension on the Glue Iceberg REST endpoint | Glue Data Catalog; runs locally and skips Athena | Per extension documentation | No |
| DuckDB `iceberg` extension with `ATTACH 'arn:aws:s3tables:...' (TYPE iceberg, ENDPOINT_TYPE s3_tables)` | S3 Tables | Read and write | Yes for S3 Tables, not for a table on an access point ([S3 Tables PutRows](s3-tables-putrows.md)) |
| `iceberg_scan` on a metadata file path | None | Read only | No |

Source for the first four rows: [AWS announcement post](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4), read 2026-12-25.

## Cost and controls

- **Cost model.** DuckDB-engine cost = `DpuConsumedInMillis` / 1,000 x 0.35 / 3,600 (USD, equal to DPUs x run seconds when the size is constant; 0.35 is the example rate on the [Athena pricing page](https://aws.amazon.com/athena/pricing/), read 2026-12-25), billed per millisecond with a 100 ms minimum. Athena picks one compute size per query. A range that contains no size (for example 2 to 3 DPUs) fails the query at start, and a query runs across several workers only when `max-dpu-count` is 8 or more, or not set ([AWS documentation](https://docs.aws.amazon.com/athena/latest/ug/duckdb-usage-and-costs.html), read 2026-12-25). The sizes include 1 DPU and 4 DPUs, and the largest in Tokyo is 60 DPUs ([AWS documentation](https://docs.aws.amazon.com/athena/latest/ug/duckdb-usage-and-costs.html)). Engine version 3 is billed by bytes scanned. S3 requests, Glue Data Catalog requests and CloudWatch are billed separately.
- **Workgroup limits.** Set `min-dpu-count` and `max-dpu-count` in the `athena-execution-properties` classification. `max-dpu-count` caps the compute of one query, and the minimum is not a minimum charge. Set `EnforceWorkGroupConfiguration` to `true` so that client overrides are ignored.
- **No byte cutoff.** `BytesScannedCutoffPerQuery` is accepted but not enforced on a DuckDB workgroup. Use DPU limits and CloudWatch alarms.
- **Quota.** The on-demand DPU quota is per account and Region and is shared by DuckDB queries and Spark 3.5 sessions: 60 DPUs by default in Tokyo (120 in N. Virginia, Oregon and Ireland). Engine version 3 queries do not count ([quotas](https://docs.aws.amazon.com/athena/latest/ug/duckdb-quotas.html)). The queue timeout is 30 minutes and the run time per query is 60 minutes; neither can be changed during the Preview.
- **Reading usage.** `GetQueryExecution` returns `DpuConsumedInMillis` (DPU-milliseconds) and `DpuCount` (peak concurrent DPUs, not a total) in `Statistics`. Both are omitted for a couple of minutes after a query completes, and during the Preview they can differ between runs of the same query. The 2026-12-24 runs returned no DPU values. On 2026-12-25 the values were read several minutes after completion and the same query on the same table used 1 DPU in some runs and 8 DPUs in others (see "Layout drives the DuckDB-engine bill"). Engine version 3 returned neither field.
- **Lambda.** Cost is GB-seconds plus requests; conditions are in the [engine selection guide](engine-selection-guide.md#cost-comparison-summary).

## Monitoring and runbook

New DuckDB workgroups publish query metrics to CloudWatch by default. `ProcessedBytes` is always 0 for DuckDB queries; use `DataScannedInBytes`. Create alarms on DPU usage and on the query count of the workgroup. For Lambda, alarm on `Errors`, `Throttles` and `Duration` against the function timeout. `template.yaml` defines no alarms (see [Items that need template or code changes](#items-that-need-template-or-code-changes)).

When a query takes far longer than before:

1. Call `GetQueryExecution` and read `DpuConsumedInMillis` and `DpuCount` (call again after a few minutes if absent).
2. Check the table layout: the number of data files and delete files. Count data files with the `$files` metadata table and read the delete-file count from the snapshot summary (`$snapshots`); not verified for the DuckDB engine.
3. For an Iceberg table, run compaction on engine version 3 or through the Glue table optimizers, then run the query again.
4. If DPU use is at `max-dpu-count`, raise it within the quota. If the queue is long, check whether Spark sessions share the DPU quota.
5. For a throughput problem on the volume, check the file system's throughput utilization and reduce the engine's concurrency.

## Security posture

- **Lake Formation.** The DuckDB engine does not support tables in locations registered with Lake Formation ([AWS documentation](https://docs.aws.amazon.com/athena/latest/ug/duckdb-permissions.html)). DuckDB in Lambda or on a laptop does not call Lake Formation. Column and row governance therefore does not apply on these routes; access is decided per object by IAM, the access point policy and the file system user.
- **Reads by path.** The Athena DuckDB engine can read `s3://` paths directly with `read_parquet`. Glue and Lake Formation table permissions do not limit that; only the principal's S3 permissions do.
- **Audit.** CloudTrail data events are off by default, are billed, and are absent from Event history ([AWS documentation](https://docs.aws.amazon.com/AmazonS3/latest/userguide/cloudtrail-logging-s3-info.html)). A measurement in the Cyber Resilience repository read operations through FSx for ONTAP S3 Access Points in CloudTrail data events and in the ONTAP file access audit log ([measurement results](https://github.com/Yoshiki0705/FSx-for-ONTAP-Cyber-Resilience-Patterns/blob/51fa483/docs/en/forensics-measurement-results.md)). Whether the Athena DuckDB engine's calls appear there, and under which identity, was not measured here (reason: time). Glue Data Catalog lineage records the alias string, which names neither the volume nor the reader ([lineage page](glue-data-catalog-lineage.md)).
- **Credentials.** In your own DuckDB code, use the credential chain (`CREATE SECRET (TYPE s3, PROVIDER credential_chain)`) instead of SQL text that contains keys, because statement text can appear in error messages and logs. The Athena DuckDB engine does not allow DuckDB secrets; it uses the credentials of the principal that runs the query.
- **Least privilege.** Grant read-only actions by default. Give write actions (`PutObject`, `DeleteObject`) only to a function that writes back and to the role that runs `VACUUM` (which needs `s3:DeleteObject`; without it the statement succeeds and deletes nothing). `template.yaml` currently grants write actions and a wide log resource; edit the policy before deploying a read-only function.
- **Cross-account.** Catalogs in other accounts are not supported on a DuckDB workgroup.
- **Encryption and roles.** Data on an access point is encrypted at rest with the file system key (SSE-FSX is the only mode; [AWS documentation](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html), read 2026-12-25). A DuckDB workgroup rejects client-side encryption (CSE-KMS) for results, the workgroup settings `CustomerContentEncryptionConfiguration` and `ExecutionRole`, and Iceberg writes fail on tables whose catalog requests S3 server-side encryption (`s3.sse.type` other than `none`) ([AWS documentation](https://docs.aws.amazon.com/athena/latest/ug/duckdb-considerations-limitations.html), read 2026-12-25). Because there is no execution role, the access point policy and the IAM policy of each person or role that runs a query must allow the access point. Data residency terms for the Preview and the encryption of query results in a workgroup that uses managed query results were not checked.

## Lambda operation

- **Memory and threads.** The tested function used the settings in `handler.py`: `threads` 4 and `memory_limit` 512 MB on a 1,024 MB function, and no `temp_directory`. The runs used at most 185 MB. DuckDB recommends 1 to 4 GB of memory per thread (1 to 2 GB for aggregation-heavy and 3 to 4 GB for join-heavy work) and gives 125 MB per thread as a minimum ([DuckDB documentation, "Environment"](https://duckdb.org/docs/2.0/guides/performance/environment.html), read 2026-12-25). The handler's 512 MB over 4 threads is 128 MB per thread, at that minimum. Lambda's CPU share scales with memory, and at 1,024 MB a function gets well under one vCPU, so extra threads add memory use, not speed. For files larger than the 144 KB tested, raise the function memory, set `threads` to 1 or 2, set `memory_limit` below the function memory, and set `temp_directory` to a path under `/tmp` with ephemeral storage larger than the biggest spill. A query that exceeds `memory_limit` and cannot spill is expected to return a DuckDB out-of-memory error in the invocation result. Not measured (reason: time and budget): queries larger than memory, spill to `/tmp`, the effect of `threads` at 1,024 MB.
- **Extension download.** `INSTALL httpfs` downloads the extension at every cold start (1,172 to 1,256 ms of a 1,523 to 1,647 ms cold start on the access point), so the function needs outbound internet access. Pinning the DuckDB wheel (2.0.1) does not pin the extension. Bundling the extension in the layer would avoid the download and fix its version; that was not run. DuckDB reads extensions from the directories in `extension_directories`, and an extension must be built for the same DuckDB version and platform (`linux_arm64`), so a layer upgrade from 2.0.1 needs the matching `httpfs`. Extensions run with the privileges of the function's role. After bundling, set `autoinstall_known_extensions = false`, `allow_community_extensions = false`, `allow_extension_repositories = 'forbidden'` and `lock_configuration = true` ([DuckDB documentation, "Securing extensions"](https://duckdb.org/docs/2.0/operations_manual/securing_duckdb/securing_extensions.html)); these settings were not run here.
- **Layer upgrade and rollback.** Build with `build_layer.sh` and the new DuckDB version, publish a new layer version, point the function at it, and run one query that starts cold. The extension download was tested only for 2.0.1. Rollback: point the function at the previous layer version. A 1.1.3 layer failed at `INSTALL httpfs` with HTTP 404 on 2026-12-24.
- **Credential expiry.** `handler.py` copies the role's temporary credentials into DuckDB settings once and caches the connection, while the credentials expire during the life of the execution environment. A `credential_chain` secret refreshes them (see the items below).
- **Latency.** Warm queries on the access point took 50 to 168 ms against 16 to 53 ms on an ordinary S3 bucket (single runs, one 144 KB file). The cause was not isolated.

## Preview risk and rollback

- AWS advises keeping production workloads on engine version 3 until general availability.
- New workgroups use the DuckDB engine by default during the Preview in supported Regions; existing workgroups keep their engine ([Athena FAQ](https://aws.amazon.com/athena/faqs/), read 2026-12-24). State the engine in infrastructure as code: CloudFormation `AWS::Athena::WorkGroup` with `WorkGroupConfiguration.EngineVersion.SelectedEngineVersion` set to `DuckDB` for DuckDB workgroups, and to an explicit engine version 3 value for the others.
- Rollback: change the workgroup's engine version back to engine version 3 and run the query again. The tables stay in the Glue Data Catalog and on the access point, so no data moves. Statements the DuckDB engine does not support (see [Table formats and maintenance](#table-formats-and-maintenance)) run on engine version 3 against the same tables.
- The engine accepts one statement per query. Session statements such as `SET`, `ATTACH` and `INSTALL` are not supported inside it, and Athena manages query results for 24 hours.

## Measured, documented and not measured

Measured (single runs on one 144 KB Parquet file, a disposable volume and an internet-origin access point, `ap-northeast-1`, 2026-12-24): local DuckDB 2.0.1 read, `glob` and write; Athena DuckDB engine `SELECT`, CTAS, `INSERT`, `COPY`, and Iceberg v2 `CREATE`, `INSERT`, `UPDATE`, `DELETE` with engine version 3 reading the result; the Athena extension; Lambda with DuckDB 2.0.1. Evidence: [athena-duckdb](../../verification-pack/athena-duckdb/evidence/2026-12-24/evidence-record.yaml), [duckdb-local](../../verification-pack/duckdb-local/evidence/2026-12-24/evidence-record.yaml).
Measured on 2026-12-25 (one run, a disposable volume and an internet-origin access point, `ap-northeast-1`): an Iceberg v2 table of 300,000 base rows, fragmented by 300 small `INSERT` and 40 `DELETE` statements from 4 sessions, queried by engine version 3 and the DuckDB engine before and after `OPTIMIZE` and `VACUUM`, with DPU values and 10 and 30 concurrent queries. Evidence: [athena-duckdb-compaction](../../verification-pack/athena-duckdb-compaction/evidence/2026-12-25/evidence-record.yaml).

Documented by AWS or the Iceberg specification, not measured here: DPU sizing and quotas, the unsupported-feature list, Lake Formation behavior, the Iceberg v3 statements (which differ between the Athena SQL guidance and the DuckDB engine announcement).

Not measured:

| Item | Reason |
|---|---|
| Tables larger than 1.8 MB, more than 30 concurrent queries, production-scale cost | Time and budget |
| Tables with thousands of data files or tens of thousands of delete files | Time (each statement is one commit) |
| Delete files written by the DuckDB engine, and compaction of them | Time |
| Effect of scans on NFS/SMB clients | Time and budget |
| VPC-origin access points with the DuckDB engine; VPC-attached Lambda | Time and budget |
| Glue table optimizers on an access point location | Time and budget |
| CloudTrail data events for DuckDB-engine calls; Iceberg v3 | Time and budget |
| DuckDB Scales; the Redshift extension | Out of scope (separate products) |

## Items that need template or code changes

The code in this repository does not implement the following settings yet. They are tracked separately; this page recommends them and does not say the code does them.

- Credentials through a `credential_chain` secret instead of SQL-interpolated keys.
- A read-only IAM policy and a narrower log resource in `template.yaml`.
- An option to deploy the function outside a VPC.
- Alarms for `Errors`, `Duration` and `Throttles`, and reserved concurrency.
- A pinned or bundled `httpfs` extension.
- An `AWS::Athena::WorkGroup` example with the engine pinned and DPU limits set.
