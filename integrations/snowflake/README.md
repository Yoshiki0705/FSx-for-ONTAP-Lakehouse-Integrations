# Snowflake Integration

🌐 **English** | [日本語](docs/ja/README.md)

> **Support status: not a configuration that Snowflake's public documentation describes.**
> Snowflake documents S3 access points for Amazon S3 ([CREATE STAGE](https://docs.snowflake.com/en/sql-reference/sql/create-stage), [9.1 release notes, January 2025](https://docs.snowflake.com/en/release-notes/2025/9_01)). Neither page mentions FSx for ONTAP S3 Access Points (read 2026-12-25).
> The results below show what ran in one test environment. They are not a statement of support from Snowflake, AWS or NetApp. Confirm the configuration with Snowflake before production use.

| Area | Ran in the test environment (2027-01-02) | What the public documentation says |
|---|---|---|
| SELECT, External Table, COPY INTO, Directory Table on a stage with `AWS_ACCESS_POINT_ARN` | Ran | Snowflake: `AWS_ACCESS_POINT_ARN` is required when the stage URL is an access point alias. AWS: the access point supports GetObject, HeadObject and ListObjectsV2 |
| The same stage without `AWS_ACCESS_POINT_ARN` | LIST succeeds. SELECT and COPY INTO fail with `access denied`. An External Table is created and returns 0 rows without an error | Not described |
| `AI_*` functions on External Table columns and on files in the stage (text, PDF OCR, image) | Ran | Not described for this storage |
| Managed Iceberg Table on a standard Amazon S3 external volume, loaded from the stage | Ran. Athena returned the same rows | Standard Amazon S3 is a documented target |
| External volume on the access point (Iceberg write) | Fails at `SYSTEM$VERIFY_EXTERNAL_VOLUME` with `MD5 mismatch` | AWS: conditional writes are not supported, and the ETag is not an MD5 digest |
| Snowpipe auto-ingest, `AUTO_REFRESH` | Not available | AWS: `GetBucketNotificationConfiguration` is not supported |
| Unload (`COPY INTO @stage`) | Fails and leaves a complete object | Not described |
| Server-side copy between a standard S3 bucket and the access point (`CopyObject`) | Results by copy direction are not reported in this README | AWS: documented in both directions between a general purpose bucket and an access point in the same Region ([compatibility table](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html), read 2027-01-02; [What's New](https://aws.amazon.com/about-aws/whats-new/2026/11/s3-access-points-server-side-copy-fsx/)) |
| Registering the access point as S3-compatible storage | Snowflake's public test suite: 6 of 9 items passed (see below) | Snowflake: the endpoint must pass its test suite and the storage vendor must support it. The NetApp product in Snowflake's list is StorageGRID |

Test conditions: Snowflake 10.44.109 (Enterprise, AWS ap-northeast-1), X-Small warehouse, FSx for ONTAP SINGLE_AZ_1 with 128 MBps and ONTAP 9.17.1 or later, internet-origin access point, one run per condition. The access point's file system user was of type WINDOWS (AD). The read checks were repeated with a UNIX-type user (root) on a UNIX-style volume and gave the same results. A UNIX-type user on an NTFS-style volume was denied by the file system. Logs: [evidence](../../verification-pack/snowflake/evidence/2027-01-02/).

**S3-compatible test suite.** The public suite ([snowflake-s3compat-api-test-suite](https://github.com/snowflakedb/snowflake-s3compat-api-test-suite), commit 0fe360f) ran against the access point alias with `--skip-large`. `getBucketRegion`, `getObject`, `listObjectsV2` (1,100 objects), `deleteObject`, `deleteObjects` and `generatePresignedUrl` passed. `getObjectMetadata` and `copyObject` failed on an ETag comparison. `putObject` with user metadata returned 403. The run used session credentials through a local change to the suite's credential provider ([record](../../verification-pack/snowflake/evidence/2027-01-02/s3compat-suite-result.md)). Passing or failing this suite does not make the configuration supported.

**Unload is not a no-op.** `COPY INTO @stage` against an access point stage is not refused. The object is written intact, then the statement fails with `Remote upload failed checksum validation`. Check the target prefix and remove the leftover object ([BLK-009](../../docs/en/blocker-tracker.md)). `SYSTEM$VERIFY_EXTERNAL_VOLUME` on an access point also leaves a 21-byte test object for each attempt.

**Dynamic Table.** A Dynamic Table cannot select from an External Table (`Object ref ... of type EXTERNAL_TABLE not supported`). Load a standard table with `COPY INTO` first.

**New files.** An External Table and a Directory Table show new files only after a REFRESH. A Snowflake Task that runs `ALTER EXTERNAL TABLE ... REFRESH` or `COPY INTO` every minute made a new file visible after 59 seconds. Snowpipe is event-driven and cannot be scheduled. The Lambda-polling workaround that synthesizes S3 notifications was checked on the AWS side only, and six defects were found in its published artifacts ([results](docs/en/snowpipe-verification-results.md)).

**ListObjectsV2 latency.** Earlier revisions quoted 30-80x native S3. It was re-measured on 2026-08-05 at 1.3-1.4x for up to 5,000 objects, and the 30-80x figure was withdrawn ([BLK-006](../../docs/en/blocker-tracker.md)).

## Start here

[Reading FSx for ONTAP files from Snowflake and writing Iceberg tables](../../docs/en/snowflake-iceberg-setup.md) walks through the whole path with
the parameters explained, common failures, and teardown. It is the fastest way
to a working setup if this is your first time.

| Task | Where |
|---|---|
| Read access to an Access Point | [`template.yaml`](./template.yaml), then [`scripts/update_trust_policy.sh`](./scripts/update_trust_policy.sh) |
| Write Iceberg tables | [`template-external-volume.yaml`](./template-external-volume.yaml), driven by [`scripts/setup_external_volume.sh`](./scripts/setup_external_volume.sh) |
| Check for objects a failed unload left behind | [`shared/scripts/check_orphaned_unload_objects.py`](../../shared/scripts/check_orphaned_unload_objects.py) |

## Observed Results

One run per condition on 2027-01-02 (conditions above). Errors are quoted in the [logs](../../verification-pack/snowflake/evidence/2027-01-02/b-arn-log.md).

| Operation | Without `AWS_ACCESS_POINT_ARN` | With `AWS_ACCESS_POINT_ARN` |
|---|:---:|:---:|
| Storage Integration, stage creation | ✅ | ✅ |
| LIST @stage | ✅ | ✅ |
| SELECT @stage (Parquet, CSV) | ❌ `access denied` | ✅ |
| External Table | ⚠️ created, returns 0 rows, no error | ✅ |
| COPY INTO (load) | ❌ `access denied` | ✅ |
| Directory Table | ✅ | ✅ |
| Governance Tags | Not re-run | ✅ (2026-05-24) |
| Snowpipe (auto-ingest) | ❌ | ❌ (S3 Event Notifications not supported) |
| Iceberg on an access point external volume | ❌ | ❌ `MD5 mismatch` at `SYSTEM$VERIFY_EXTERNAL_VOLUME` |
| GET_PRESIGNED_URL | ✅ (2026-05-23) | ✅ |

Snowflake does not document the cause of the `access denied` without the ARN. The CloudTrail `AssumeRole` records (2027-01-02, us-east-1) show the session policy that Snowflake attaches when it assumes the role. For a stage without the ARN, its resources are the alias written as a bucket ARN (`arn:aws:s3:::<alias>` and `/*`). For a stage with the ARN, they also include the access point ARN and `accesspoint/<name>/object/*`. `LIST` matches the bucket-form ARN, and object reads are authorized against the access point ARN. The same IAM role could list, get and head the object with the AWS CLI on 2026-05-23. Snowflake does not document this mechanism ([record](../../verification-pack/snowflake/evidence/2027-01-02/cloudtrail-session-policy.md)).

## Partner Decision Card (Quick Reference)

Each "Ran" entry is one run in the test environment on 2027-01-02 unless a date is given. It does not mean Snowflake supports the configuration.

| Requirement | Result | Data location | What to do |
|---|---|---|---|
| Query NAS files from Snowflake | Ran | FSx for ONTAP. Read at query time | Set `AWS_ACCESS_POINT_ARN` on the stage. Without it an External Table returns 0 rows with no error |
| Governed external tables | Ran (2026-05-24) | FSx for ONTAP | Create an External Table and apply tags |
| Unstructured data catalog | Ran | FSx for ONTAP | Directory Table. New files appear after REFRESH |
| AI text processing (translate, classify, summarize, extract) | Ran with `AI_*` functions | FSx for ONTAP. Read at query time | `AI_*` functions on External Table columns. The legacy `SNOWFLAKE.CORTEX.*` functions are blocked on new accounts (error 399270) |
| AI Vision and PDF OCR | Ran directly on a stage that carries `AWS_ACCESS_POINT_ARN`. In 2026-05 the same step needed `COPY FILES` | FSx for ONTAP | `AI_COMPLETE` with `TO_FILE`, and `AI_PARSE_DOCUMENT`. On a stage without the ARN, `TO_FILE` returns `Remote file ... was not found`. Accuracy differs by model (one model read a lot number wrongly in the same test). The two image models tested need `CORTEX_ENABLED_CROSS_REGION` (they failed with `DISABLED`), so inference can run in another region |
| AI RAG / semantic search (Cortex Search) | Ran | Snowflake (copy) | `COPY INTO` a table, then create the service. 1,000 rows, 10 `SEARCH_PREVIEW` queries: 162-216 ms server-side |
| Automated enrichment (Dynamic Table) | Ran through a standard table | Snowflake (copy) | `COPY INTO` a standard table, then the Dynamic Table. An External Table as the source is rejected |
| Share curated data with partners | Not re-run | Snowflake | Unchanged from the earlier revision |
| Open format for multi-engine access | Ran for Snowflake and Athena | Standard Amazon S3 (not FSx for ONTAP) | `COPY INTO` a Managed Iceberg Table on a standard S3 external volume. Athena read it through a Glue table. Databricks read it as an Iceberg table through Snowflake catalog federation (2027-01-03, [evidence](../../verification-pack/snowflake/evidence/2027-01-03/iceberg-federation-log.md)); the 2027-01-02 attempts with hand-made Glue table definitions had not ([evidence](../../verification-pack/databricks/evidence/2027-01-02/b-c-d-log.md)) |
| Scheduled ingestion | Ran | Snowflake (copy) | A Task with `COPY INTO` or `ALTER EXTERNAL TABLE ... REFRESH`. A 1-minute schedule showed a new file after 59 seconds |
| Real-time auto-ingest (Snowpipe) | ❌ | — | No S3 Event Notifications. The synthesized-notification workarounds are [checked on the AWS side only](docs/en/snowpipe-verification-results.md) |
| Iceberg on an FSx for ONTAP access point | ❌ | — | Use standard Amazon S3 |

> Choose Snowflake when governed external tables, AI functions, data sharing, or multi-engine Iceberg interoperability are required. Choose Athena when lightweight AWS-native serverless SQL over NAS data is sufficient.

### Partner Conversation Script

**For customers with NAS data and AI requirements:**
> "Snowflake's `AI_*` functions ran on files and table columns stored on FSx for ONTAP in our test: translation, classification, summarization, PDF OCR and image reading. The data stays stored on FSx for ONTAP and is read at query time. Snowflake's public documentation does not list this storage, so this is a tested configuration, not a supported one. Confirm it with Snowflake for your case."

**For customers concerned about data movement:**
> "With an External Table, the data is stored on FSx for ONTAP and is read by Snowflake when a query runs. The read data is transferred to Snowflake's compute for processing. `COPY INTO`, Cortex Search, Dynamic Tables and Managed Iceberg Tables create a copy in Snowflake storage or in a standard S3 bucket. The same files stay reachable over NFS and SMB, and ONTAP features such as Snapshot continue to apply to the volume."

**For customers comparing Snowflake and Databricks for NAS data:**
> In a 2026-05 test, Snowflake read an FSx for ONTAP S3 Access Point once the external stage (the Snowflake object that points at a storage location) carried the access point ARN in `AWS_ACCESS_POINT_ARN`. On 2027-01-02 this was re-measured on both sides. In Databricks (Trial account on AWS; Unity Catalog metastore and Serverless SQL warehouse in us-west-2; access point in ap-northeast-1 with a UNIX-type file system user; one run per operation), an External Location and External Volume on the access point alias were created, and the four reads tried (`LIST`, `read_files`, `list_files`, `to_file`) failed with authorization errors, `LIST` and `read_files` with HTTP 403. The AWS error said no session policy allowed the request, and the CloudTrail `AssumeRole` record showed that the session policy Unity Catalog attached names the alias as a bucket ARN. An access point on a general purpose S3 bucket was denied the same way, so this is not specific to FSx for ONTAP ([evidence](../../verification-pack/databricks/evidence/2027-01-02/b-c-d-log.md), [BLK-001](../../docs/en/blocker-tracker.md#blk-001-uc-credential-vending-does-not-authorise-s3-ap-reads)).
>
> The two products differ in what a user can set. Snowflake has a stage property that takes the access point ARN. On Databricks, no field naming an access point was found on the External Location creation screen, in the Databricks CLI `external-locations create` options, or on the External Location documentation page (checked 2027-01-02; other Databricks pages were not read). Neither configuration is described in the vendor documentation that was read: the Snowflake path is a tested configuration, not a documented one, and the Databricks path is not readable in these tests. Choose by where your governance and compute already live, and test in your own environment.

> **Note (Databricks via standard-S3 staging)**: the statements above concern reading an FSx for ONTAP S3 Access Point directly. With Databricks, copying the files to a general purpose S3 bucket and registering that bucket in Unity Catalog made `ai_query` (image), `ai_parse_document`, `FILE EXTERNAL`, `ai_classify`, `ai_analyze_sentiment`, `ai_gen` and Genie work (re-measured 2027-01-02; Serverless SQL warehouse in us-west-2, bucket in ap-northeast-1). One model name from the earlier test, `databricks-claude-3-7-sonnet`, was not in this workspace's model list and failed. In the Genie test, one question asked three times returned the same SQL each time, and its total did not match the expected all-rows total (other wordings were not tried). See the [standard-S3 PoC](../../docs/en/databricks-standard-s3-unstructured-poc.md). Reading in place (Snowflake External Table) and processing after staging to standard S3 (either engine) suit different requirements.

### Customer Qualification Questions

Use these questions to determine the right architecture pattern:

1. **Data residency**: Must the data remain on FSx for ONTAP, or can it be copied to Snowflake-managed storage?
   - Stay on FSx → External Table pattern
   - Can copy → COPY INTO for maximum performance

2. **AI/ML requirements**: Do you need text AI (summarize, translate, OCR) or Vision AI (image analysis)?
   - Text AI only → External Table (direct, no copy)
   - Vision AI needed → Hybrid pattern (External Table + COPY FILES for images)

3. **Query performance**: Is sub-second query response required, or is seconds-level acceptable?
   - Sub-second → COPY INTO internal table (micro-partitions, clustering)
   - Seconds acceptable → External Table (S3 AP latency)

4. **Compliance constraints**: Are there regulatory requirements (HIPAA, SOX, GDPR) that restrict data movement?
   - Yes → External Table + SnapLock + FPolicy audit (data never leaves FSx)
   - No → Choose based on performance/cost trade-off

5. **Multi-protocol access**: Do NFS/SMB users need to access the same data that Snowflake queries?
   - Yes → External Table (zero-copy, multi-protocol)
   - No → Either pattern works

## Alternative Paths and Support Status

| Path | Where the data is stored | Copy | Support status |
|---|---|---|---|
| FSx for ONTAP → AWS DataSync (or another copy tool) → standard Amazon S3 → Snowflake external stage | Standard Amazon S3 | Yes | Standard Amazon S3 is a documented Snowflake target. The copy tool follows its own documentation |
| FSx for ONTAP S3 Access Points → external stage with `AWS_ACCESS_POINT_ARN` (this directory) | FSx for ONTAP | No (read at query time) | Not described in Snowflake's documentation. Results in this directory are observations |
| ONTAP S3 → S3-compatible external stage or external volume | ONTAP S3 | No | Snowflake's list names StorageGRID for NetApp. No list naming ONTAP S3 was found on 2026-12-25. Whether a customer can run ONTAP S3 on FSx for ONTAP is not confirmed: NetApp documents S3 for FSx for ONTAP from ONTAP 9.11, and a NetApp KB item treats the `amazon-fsx` S3 servers as Amazon-managed |

Requirements Snowflake lists for an S3-compatible endpoint ([documentation](https://docs.snowflake.com/en/user-guide/data-load-s3-compatible-storage), read 2026-12-25): the endpoint passes the public test suite, the storage vendor supports it for Snowflake, Snowflake's cloud can reach it, requests use virtual-hosted style over HTTPS with a valid TLS certificate, and the endpoint has no port number. Endpoints other than Cloudflare R2 are enabled by contacting Snowflake Support.

### Server-side copy between standard S3 and S3 Access Points

AWS added server-side copy between S3 general purpose buckets and S3 Access Points for Amazon FSx in November 2026 (`CopyObject` and `UploadPartCopy`, same Region only). Before that, moving objects meant downloading and uploading each one from a server you run ([What's New](https://aws.amazon.com/about-aws/whats-new/2026/11/s3-access-points-server-side-copy-fsx/)). The destination access point accepts only SSE-FSX encryption and the `FSX_ONTAP` storage class, and uploads are limited to 50 GiB per object ([compatibility table](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)). Measurements of the copy itself are in [an earlier article](https://dev.to/aws-builders/server-side-copy-between-fsx-for-ontap-s3-access-points-and-s3-buckets-eight-s3-storage-classes-3048).

Results by direction in this verification (ap-northeast-1):

| Direction | Result in this verification |
|---|---|
| S3 general purpose bucket to S3 Access Points | `CopyObject` succeeded, read back with the same size and content (2027-01-02, one 39-byte object; [log](../../verification-pack/snowflake/evidence/2027-01-02/x4-copy-bucket-to-ap-log.md)) |
| S3 Access Points to S3 general purpose bucket | Not run in this verification. An earlier record from another verification ([Japanese note](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/data-utilization/notes/access-point-to-bucket-copy-denied.md)) shows success up to 2026-12-08 and `403 AccessDenied` from 2026-12-21 |

![Server-side copy from a general purpose bucket to S3 Access Points succeeded on 2027-01-02, and the opposite direction was not run in this verification](../../docs/images/s3ap-copy-directions-en.svg)

Figure: server-side copy by direction

Why it matters for a data lake that uses Snowflake:

- **Feeding the documented path without a relay.** Snowflake documents standard Amazon S3 as an external stage and external volume target. According to AWS, copying selected files from the volume to a bucket needs no EC2 or Lambda relay and no DataSync task, and the copy happens inside AWS.
- **Getting features the access point lacks.** The access point has no S3 event notifications, Object Lock or lifecycle rules. A copy into a standard bucket makes those available, and bucket notifications are what Snowpipe auto-ingest needs. This was not run end to end.
- **Returning results to NAS users.** Snowflake can write to a standard bucket (unload to the access point is not usable, see above). A server-side copy from the bucket to the access point then places the files on the volume for NFS and SMB users. The Snowflake unload to a standard bucket was not run.
- **Not a replication or sync feature.** Only content is copied: owner and modification time are not kept, and there is no schedule or change detection.

AWS documents `CopyObject` and `UploadPartCopy` in both directions between a general purpose bucket and an access point attached to an FSx for ONTAP volume, in the same Region ([compatibility table](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html), read 2027-01-02). This README does not report results by copy direction.

#### Example: archive and ingest with checks and approval

A published example puts both directions to use: an article ([Japanese](https://hakobiya.hatenablog.com/entry/fsxn-s3ap-archive-verify-delete), [English](https://dev.to/aws-builders/archiveless-archive-and-ingest-between-fsx-for-ontap-and-s3-with-checks-and-approval-as-reusable-3n2i)) and its reusable code, [archive-verify-delete](https://github.com/Yoshiki0705/FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns/blob/main/solutions/data-lifecycle/archive-verify-delete/README.en.md). The figures below come from that article, not from a re-run in this repository.

- **Idea.** Files that stay for years and are rarely opened are copied from the volume to an S3 Glacier storage class, checked against the source, and removed from the volume only after a person approves. The ingest process goes the other way: it copies bucket objects to the volume as files and removes nothing. Both go through S3 Access Points.
- **Implementation.** AWS Step Functions state machines run the copy, the integrity check and the approval. An Amazon DynamoDB table records which file sits under which key, and an AWS Lambda function records the approval. A file is removed only when its copy passes the check and a person approves.
- **Verification** (ap-northeast-1, 2026-11-24 to 2026-12-09, each step once unless noted). Six restored files, one of them 5.5 GiB, matched the SHA-256 values taken before the copy (2026-11-26). Rewriting the copy before approval, or rewriting the source during the wait, stopped the removal. The copy from an access point to a bucket in another Region (Osaka) returned `AccessDenied`, and the copy from a bucket in the volume's Region (Tokyo) to that Osaka bucket succeeded. The article's copy from an access point to a bucket predates the `403 AccessDenied` in the table above (2026-12-21).

## Data Location by Feature

| Feature | Where the data is stored | Copy |
|---|---|---|
| External Table, SELECT on the stage | FSx for ONTAP | No. The data read by a query is transferred to Snowflake compute |
| `AI_*` functions on table columns, `AI_PARSE_DOCUMENT`, `AI_COMPLETE` with `TO_FILE` | FSx for ONTAP | No (read only). `CORTEX_ENABLED_CROSS_REGION` can send inference to another region |
| `COPY INTO` a table, Cortex Search, Dynamic Table | Snowflake | Yes |
| `COPY FILES` to an internal stage | Snowflake | Yes |
| Managed Iceberg Table | Standard Amazon S3 (external volume) | Yes. Not stored on FSx for ONTAP |
| Unload, Iceberg on an access point external volume | — | Not usable (see above) |

## Overview

Integrate Amazon FSx for NetApp ONTAP (FSx for ONTAP) S3 Access Points with Snowflake
External Stages, using them as the storage layer for External Tables and Iceberg Tables.

## Architecture

```
┌───────────────────────────────────────────────────────────────────────┐
│                              AWS Account                              │
│                                                                       │
│  ┌─────────────────┐     ┌──────────────────┐     ┌───────────────┐   │
│  │ FSx for ONTAP   │     │ FSx for ONTAP    │     │ IAM Role      │   │
│  │ (NFS Volume)    │◀───▶│ S3 Access Point  │◀────│ (Snowflake    │   │
│  │                 │     │ (Internet origin)│     │  AssumeRole)  │   │
│  └─────────────────┘     └─────────┬────────┘     └─────────┬─────┘   │
│                                    │                        │         │
└────────────────────────────────────┼────────────────────────┼─────────┘
                                     │ S3 API                 │ STS
                                     ▼                        ▼
                          ┌────────────────────────────────────────────┐
                          │  Snowflake (SaaS — ap-northeast-1)         │
                          │                                            │
                          │  Storage Integration → External Stage      │
                          │       → External Table / Iceberg Table     │
                          │       → COPY INTO (Task-scheduled)         │
                          └────────────────────────────────────────────┘
```

**Key Architecture Points:**
- FSx for ONTAP S3 Access Point is created via `aws fsx create-and-attach-s3-access-point` (not CloudFormation `AWS::S3::AccessPoint`)
- Network Origin is **Internet** (Snowflake is SaaS, so VPC-scoped is not usable)
- IAM Role trust policy requires two-phase setup (Snowflake AWS Account ID + External ID)

## FSx for ONTAP S3 Access Point — Supported S3 Operations

| Operation | Supported | Notes |
|-----------|-----------|-------|
| ListObjectsV2 | ✅ | 1.3-1.4x native S3 up to 5,000 objects, 0.7x at 10,000 and 20,000 (see the latency note above). The earlier "tens of seconds to minutes" did not reproduce |
| GetObject | ✅ | |
| PutObject | ✅ | A single request up to 5 GiB; whole objects up to 50 GiB via multipart upload |
| DeleteObject | ✅ | |
| HeadObject | ✅ | |
| **Pre-signed URL** | ✅ | AWS lists Presign as supported (read 2026-12-25). `GET_PRESIGNED_URL()` also worked |
| **TO_FILE / FILE data type** | ✅ (2027-01-02) | `AI_COMPLETE` with `TO_FILE` and `AI_PARSE_DOCUMENT` read files on the stage directly. In 2026-05 the legacy functions returned "Remote file not found" |
| **AI_PARSE_DOCUMENT** | ✅ (2027-01-02) | The legacy `SNOWFLAKE.CORTEX.PARSE_DOCUMENT` is blocked on new accounts |
| S3 Event Notifications | ❌ | `GetBucketNotificationConfiguration` is not supported. FPolicy does not see writes made through an access point (see the note in the ingestion section) |
| Object Versioning | ❌ | |

> ℹ **Pre-signed URLs**: AWS's API support table lists `Presign` as Supported (read 2027-01-01 and 2027-01-02; earlier versions said "Not supported"), and `GET_PRESIGNED_URL()` was confirmed working. A presigned URL is a path outside Snowflake query governance. It works until it expires with the signer's permissions, so control who can sign and the URL lifetime. Use `BUILD_SCOPED_FILE_URL` where access must stay under Snowflake privileges.

> ⚠️ **TO_FILE**: in 2026-05, `TO_FILE()` with the legacy functions returned "Remote file not found" on this stage, and the workaround was `COPY FILES` to an internal stage with SNOWFLAKE_SSE encryption. On 2027-01-02, `AI_COMPLETE` with `TO_FILE('@stage', path)` read the PNG directly with two models, and `AI_PARSE_DOCUMENT` read the PDF directly, on a WINDOWS-type and a UNIX-type access point. On a stage **without** `AWS_ACCESS_POINT_ARN`, the same calls returned error 100112, `Remote file '...' was not found ... The required credentials may be missing or invalid`, while `LIST` and the Directory Table still worked. The error text of the 2026-05 failure therefore matches what a stage without the ARN produces today. Whether the 2026-05 stage lacked the ARN, or the service changed in between, is not known. Snowflake's release notes list two related changes without mentioning access points: `AI_COMPLETE` with documents on external stages (2026-04-02) and `AI_EXTRACT` / `AI_PARSE_DOCUMENT` on encrypted stages (2026-08-20). The current documentation says most functions that process media files need a stage with server-side encryption, and the stage used here had no `ENCRYPTION` setting ([Cortex AI Functions: Multimodal](https://docs.snowflake.com/en/user-guide/snowflake-cortex/ai-multimodal), read 2027-01-02). Logs: [../../verification-pack/snowflake/evidence/2027-01-02/x-additional-log.md](../../verification-pack/snowflake/evidence/2027-01-02/x-additional-log.md), [../../verification-pack/snowflake/evidence/2027-01-02/release-notes-research.md](../../verification-pack/snowflake/evidence/2027-01-02/release-notes-research.md).

## Data Format Support

| Format | Read | Write | Table Type |
|--------|------|-------|------------|
| Parquet | ✅ | ✅ | External Table / Iceberg |
| CSV | ✅ | ✅ | External Table |
| JSON | ✅ | ✅ | External Table |
| ORC | ✅ | ❌ | External Table |
| Avro | ✅ | ❌ | External Table |
| Iceberg | ✅ | ✅ | Iceberg Table |

## Internal Table vs External Table — Design Guide

Understanding the difference between internal (managed) tables and external tables is critical for architecture decisions when integrating FSx for ONTAP with Snowflake.

> **Key concepts**: [External Stage](https://docs.snowflake.com/en/user-guide/data-load-s3-create-stage) (S3/cloud storage) | [Internal Stage](https://docs.snowflake.com/en/user-guide/data-load-local-file-system-create-stage) (Snowflake-managed) | [External Table](https://docs.snowflake.com/en/user-guide/tables-external) (reads from stage) | [COPY INTO](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table) (loads to internal table)
>
> For analytics and AI/ML-specific implications (which Cortex functions work on each pattern), see the [Analytics & AI Demo Guide](docs/en/ai-demo-guide.md#cortex-ai-comprehensive-compatibility-matrix).

### Comparison Matrix

| Aspect | External Table (on FSx for ONTAP S3 AP) | Internal Table (COPY INTO) |
|---|---|---|
| **Data location** | Stored on FSx for ONTAP. Read at query time and processed in Snowflake compute | Copied into Snowflake-managed storage |
| **Data ownership** | Customer owns and manages data lifecycle | Snowflake manages storage lifecycle |
| **DROP TABLE behavior** | Data NOT deleted (only metadata removed) | Data IS deleted from Snowflake storage |
| **Multi-protocol access** | Same data via NFS/SMB/S3 AP simultaneously | Only accessible via Snowflake |
| **Data freshness** | New or deleted files appear after a REFRESH (no `AUTO_REFRESH`) | Stale until next COPY INTO / Snowpipe |
| **Query performance** | Slower (S3 API latency, no micro-partitions) | Faster (optimized micro-partitions, pruning) |
| **Governance (Tags, Masking, Row Access)** | Tags and a masking policy ran on an External Table column (Enterprise, 2027-01-02). A row access policy cannot attach to a virtual column (error 003557) and ran through a view | ✅ Full support |
| **Time Travel** | ❌ Not available | ✅ Available (up to 90 days) |
| **Clustering / Optimization** | ❌ Not available | ✅ AUTO_CLUSTERING, OPTIMIZE |
| **Cortex AI (text functions)** | ✅ Direct (SUMMARIZE, TRANSLATE, etc.) | ✅ Direct |
| **Cortex AI (Vision/TO_FILE)** | ✅ Ran directly on 2027-01-02 (blocked in 2026-05 with the legacy functions) | ✅ Works on internal stage |
| **ONTAP features preserved** | ✅ Snapshot, FlexClone, Dedup, FPolicy | ❌ Data is outside ONTAP |
| **Storage cost** | FSx for ONTAP only (no Snowflake storage) | FSx + Snowflake storage (duplicate) |
| **Compliance (data residency)** | Stored on FSx. Read data is transferred to Snowflake compute for each query, and `CORTEX_ENABLED_CROSS_REGION` can send inference to another region | ⚠️ Data in Snowflake-managed storage |

### When to Use External Table (Zero-Copy Pattern)

```
FSx for ONTAP ──S3 AP──▶ Snowflake External Table ──▶ Query / Governance / AI
     │
     └── Same data accessible via NFS/SMB (no copy)
```

**Choose External Table when:**
- Data must remain on FSx for ONTAP (compliance, data residency, multi-protocol access)
- Real-time access to current file state is required
- ONTAP features (Snapshot, FlexClone, FPolicy, SnapLock) must be preserved
- Storage cost optimization is a priority (avoid duplicate storage)
- Data is read-heavy with infrequent updates
- Multiple consumers (NFS users, Snowflake, Athena, etc.) need the same data

**Limitations:**
- No Time Travel, no clustering, no micro-partition optimization
- Query performance depends on FSx for ONTAP S3 AP latency and file layout
- New files appear after a REFRESH (`AUTO_REFRESH` is not available). Use a scheduled Task

### When to Use Internal Table (COPY INTO Pattern)

```
FSx for ONTAP ──S3 AP──▶ COPY INTO ──▶ Snowflake Internal Table ──▶ Query / AI / Time Travel
                                              │
                                              └── Optimized micro-partitions, full Snowflake features
```

**Choose Internal Table when:**
- Maximum query performance is required (micro-partitions, pruning, clustering)
- Time Travel (point-in-time queries, UNDROP) is needed
- Data transformation (ELT) is part of the pipeline
- Snowflake-native features (streams, tasks, dynamic tables) are needed
- Data can tolerate staleness between COPY INTO runs

> **Observed 2027-01-02**: `COPY INTO` from an external stage with `AWS_ACCESS_POINT_ARN` into a Managed Iceberg Table on a standard Amazon S3 external volume worked. Athena read the same rows through a Glue table. A Dynamic Table cannot select from an External Table (`EXTERNAL_TABLE not supported`), so it goes through a standard table. Databricks read the Parquet data file on 2027-01-02 but not the table on the three paths tried then; on 2027-01-03 it read a Snowflake Managed Iceberg table through Snowflake catalog federation, where Snowflake masking and row access policies were not applied and Unity Catalog row filters and column masks were ([evidence](../../verification-pack/snowflake/evidence/2027-01-03/iceberg-federation-log.md)). EMR was not tried. None of these is a configuration that Snowflake states it supports.

**Limitations:**
- Data is duplicated (FSx + Snowflake storage cost)
- Data freshness depends on COPY INTO frequency
- ONTAP features (Snapshot, FlexClone) no longer apply to the copy
- Data residency shifts to Snowflake-managed storage

### Hybrid Pattern (Recommended for AI/ML Workloads)

```
FSx for ONTAP
     │
     ├── External Table (structured data) ──▶ Text AI (SUMMARIZE, TRANSLATE, SENTIMENT)
     │                                        Governance (Tags, Masking, Row Policy)
     │
     └── COPY FILES → Internal Stage ──▶ Vision AI (COMPLETE multimodal)
                                          Document AI (when TO_FILE is needed)
```

**Best practice**: Use External Tables for governed read access and AI reads on the stage. Use COPY FILES to an internal stage only if `TO_FILE` fails in your account or you need a derived copy.

### Decision Flowchart

```
Q: Does the data need to stay on FSx for ONTAP?
├── YES → External Table on a stage with AWS_ACCESS_POINT_ARN
│         Q: Do you need AI on images or PDFs?
│         ├── YES → AI_COMPLETE / AI_PARSE_DOCUMENT with TO_FILE on that stage
│         │         (ran 2027-01-02; COPY FILES to an internal stage only if TO_FILE fails in your account)
│         └── NO → External Table is sufficient (text AI works directly)
│
└── NO → COPY INTO internal table
          Q: Do you need real-time freshness?
          ├── YES → Snowpipe (if S3 bucket) or scheduled COPY INTO (if FSx for ONTAP S3 AP)
          └── NO → Batch COPY INTO on schedule
          Q: Do you need automatic enrichment?
          └── YES → Dynamic Table on the internal table (it cannot select from an External Table)
          Q: Do other engines need to read the data?
          └── YES → Managed Iceberg Table on a standard S3 external volume
                    (Athena read it through Glue; Databricks read it through catalog federation on 2027-01-03)
          Q: Do you share data with partners or suppliers?
          └── YES → Snowflake Data Sharing
```

### Cost Comparison

| Pattern | FSx Storage | Snowflake Storage | Snowflake Compute | Total Cost |
|---|---|---|---|---|
| External Table only | ✅ (existing) | None | Query time only | 💰 Minimal |
| COPY INTO (full) | ✅ (existing) | + full copy | Query + COPY time | 💰💰💰 Highest |
| Hybrid (External + selective COPY) | ✅ (existing) | + images only | Query + selective COPY | 💰💰 Moderate |

### Industry-Specific Recommendations

| Industry | Recommended Pattern | Rationale | PoC Success Criteria |
|---|---|---|---|
| **Manufacturing** | External Table + PARSE_DOCUMENT (OCR) | Data stays on FSx; inspection images processed in place | OCR extracts text from 10+ inspection images in <10s each |
| **Financial Services** | Hybrid (External Table + COPY INTO for Cortex Search) | Compliance requires data on FSx; RAG needs internal table | Cortex Search returns relevant compliance docs in <500ms |
| **Healthcare** | External Table + SnapLock | PHI must not leave controlled storage; immutable audit | SELECT on External Table succeeds with governance tags applied |
| **Media / Entertainment** | External Table + COPY FILES (Vision AI) | Large media files stay on FSx; selective staging for AI | Vision AI describes image content correctly via staging path |
| **Cross-Industry Analytics** | COPY INTO (full) | Maximum query performance; data duplication acceptable | COPY INTO completes in <10s for representative dataset |

### AI Readiness Score

| Pattern | Governance | Performance | AI Capability | Cost | Operational Simplicity | Overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **External Table only** | ★★★★☆ | ★★☆☆☆ | ★★★★☆ (text AI direct) | ★★★★★ | ★★★★☆ | **4.0** |
| **COPY INTO (full)** | ★★★★★ | ★★★★★ | ★★★★★ (all AI) | ★★☆☆☆ | ★★★☆☆ | **3.8** |
| **Hybrid (External + COPY for Vision)** | ★★★★☆ | ★★★☆☆ | ★★★★★ (all AI) | ★★★★☆ | ★★★☆☆ | **3.8** |

- **Governance**: Tag-based masking, row policies, audit trail
- **Performance**: Query latency, optimization features
- **AI Capability**: How many Cortex functions work without workaround
- **Cost**: Storage efficiency (avoid duplication)
- **Operational Simplicity**: Setup and maintenance effort

> **Scoring methodology**: Each dimension is rated by the author from results in this repository. This is not an official AWS or Snowflake assessment. The scores come from one test environment and have not been re-scored since the 2027-01-02 re-test (Snowflake Enterprise, ap-northeast-1).

> **How to use this score**: Use Overall score as a starting point for pattern selection. Scores ≥ 4.0 indicate strong fit for governed production workloads. Scores 3.5–3.9 indicate viable paths with trade-offs. Scores < 3.0 indicate PoC-only paths.

**When to choose which:**
- Choose **External Table only** (4.0) when data must stay on FSx and text-based AI is sufficient
- Choose **COPY INTO (full)** (3.8) when maximum performance, Time Travel, and Vision AI are required
- Choose **Hybrid** (3.8) when both data residency and full AI capability are needed

### References

- [Snowflake External Tables](https://docs.snowflake.com/en/user-guide/tables-external)
- [COPY INTO table](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table)
- [COPY FILES](https://docs.snowflake.com/en/sql-reference/sql/copy-files)
- [Directory Tables](https://docs.snowflake.com/en/user-guide/data-load-dirtables)
- [Time Travel](https://docs.snowflake.com/en/user-guide/data-time-travel)

## Unstructured Data Support

| Format | Access Method | Use Case |
|--------|--------------|----------|
| Images (JPEG, PNG, TIFF) | GET_PRESIGNED_URL / BUILD_SCOPED_FILE_URL | Thumbnail generation, ML inference, quality inspection |
| Video (MP4, MOV) | GET_PRESIGNED_URL | Streaming, frame extraction |
| Documents (PDF, DOCX) | GET_PRESIGNED_URL / Snowpark File Access | Text extraction, RAG, document processing |
| Audio (WAV, MP3) | GET_PRESIGNED_URL | Transcription, speech analytics |
| Binary / Archives | GET_PRESIGNED_URL | Download, transfer |

**How to access unstructured data:**
1. **Directory Table** — Catalog all files with metadata (path, size, last_modified)
2. **GET_PRESIGNED_URL()** — Generate time-limited download URLs for applications
3. **BUILD_SCOPED_FILE_URL()** — Generate Snowflake-proxied secure URLs
4. **Snowpark File Access** — Process files directly in UDFs/UDTFs (requires validation)

```sql
-- Enable Directory Table for file catalog
ALTER STAGE fsxn_stage SET DIRECTORY = (ENABLE = TRUE);
ALTER STAGE fsxn_stage REFRESH;

-- Query file catalog
SELECT RELATIVE_PATH, SIZE, LAST_MODIFIED FROM DIRECTORY(@fsxn_stage);

-- Generate download URL (valid for 1 hour)
SELECT GET_PRESIGNED_URL(@fsxn_stage, 'images/photo001.jpg', 3600);
```

> **Note**: AUTO_REFRESH is not available because FSx for ONTAP S3 AP does not support S3 Event Notifications. Use `ALTER STAGE REFRESH` manually or on a schedule (via Snowflake Task).

## ONTAP Value for Snowflake

| ONTAP Feature | Snowflake Benefit | Reference |
|---|---|---|
| **FlexCache** | Cache data across regions/sites for low-latency Snowflake access; reduce WAN bandwidth | [FlexCache docs](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html) |
| **SnapLock / Tamperproof Snapshot** | Immutable data protection for compliance — admin cannot delete during retention period | [SnapLock on FSx](https://netapp.com/blog/snaplock-on-amazon-fsx-ontap/) |
| **ARP/AI** | AI-powered ransomware detection; auto-snapshot before damage spreads to analytics data | [ARP on FSx](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/ARP.html) |
| **FlexClone** | Instant staging environment with production data (zero-copy) | [FlexClone docs](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/managing-volumes.html) |
| **Snapshot** | Recover data beyond Snowflake Time Travel retention; version control for data pipelines | [Snapshot docs](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/snapshots-ontap.html) |
| **FabricPool** | Auto-tier historical partitions to S3 (transparent to Snowflake queries) | [FabricPool docs](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/fabricpool.html) |
| **Storage Efficiency** | Up to 65% savings via deduplication + compression + compaction on file data | [Storage efficiency](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/storage-efficiency.html) |
| **SnapMirror** | Cross-region data availability for Snowflake replication and DR | [SnapMirror docs](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/scheduled-replication.html) |
| **Multi-protocol** | NFS (ingest) + SMB (Windows users) + S3 AP (Snowflake) — same data, no copy | [Multi-protocol](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/supported-fsx-clients.html) |
| **FPolicy** | File-change events for NFS and SMB writes (a 0.3 s notification was measured in the AWS-side check). Writes made through an S3 access point raised no FPolicy event in the same session | [FPolicy docs](https://docs.netapp.com/us-en/ontap/nas-audit/fpolicy-config-types-concept.html) |

## Governance & AI/ML Guides

| Guide | Description |
|---|---|
| [Analytics & AI Demo Guide](docs/en/ai-demo-guide.md) | Analytics & AI capabilities (Cortex AI, OCR, Vision), industry use cases, ONTAP value |
| [Internal Table Ingestion Guide](docs/en/internal-table-ingestion-guide.md) | When COPY INTO is required — feature availability matrix (External vs Internal Table), ingestion patterns, dual management challenges |
| [Cortex Search, ML Boundary and PoC Questions](docs/en/cortex-search-and-readiness-notes.md) | Cortex Search SQL on loaded data, ML boundary, discovery questions, stop conditions |
| [Governance: Tags & Data Protection](docs/en/ai-demo-guide.md#governance-tags--data-protection) | Tag-based masking, row access policies, edition requirements |
| [Governance: File-Level Access Control](docs/en/ai-demo-guide.md#file-level-access-control-ontap-native-layer) | ONTAP dual-layer auth, FPolicy, per-consumer S3 AP isolation |
| [Integration: ONTAP × Snowflake Tags](docs/en/ai-demo-guide.md#integration-ontap-file-level-control--snowflake-tag-governance) | Combined governance matrix, design patterns, flow diagram |

## Snowpipe & Ingestion Formats

### Snowpipe Supported Formats

| Format | Snowpipe | COPY INTO | External Table | Notes |
|---|:---:|:---:|:---:|---|
| CSV | ✅ | ✅ | ✅ | Delimiter, header, encoding options |
| JSON | ✅ | ✅ | ✅ | Nested, semi-structured |
| Parquet | ✅ | ✅ | ✅ | Column pruning, predicate pushdown |
| Avro | ✅ | ✅ | ✅ | Schema evolution supported |
| ORC | ✅ | ✅ | ✅ | Read-only |
| XML | ✅ | ✅ | ✅ | Native support |

**Formats NOT directly supported by Snowpipe/COPY INTO (require alternative):**

| Format | Alternative Method | Considerations |
|---|---|---|
| Images (JPEG, PNG, TIFF) | Directory Table + GET_PRESIGNED_URL / PARSE_DOCUMENT (OCR) | Use Cortex AI for text extraction; Vision AI via COPY FILES workaround |
| Video (MP4, MOV) | Directory Table + GET_PRESIGNED_URL → external processing | Stream via CloudFront or process frames externally |
| Audio (WAV, MP3) | Directory Table + GET_PRESIGNED_URL → transcription service | Use external ASR (Bedrock, Whisper) or future AI_TRANSCRIBE |
| Documents (PDF, DOCX) | PARSE_DOCUMENT (direct on stage) | OCR/LAYOUT mode extracts text directly from FSx for ONTAP S3 AP |
| Binary / Archives | GET_PRESIGNED_URL → external processing | Download and process outside Snowflake |
| Database exports | Custom parsing via Snowpark UDF | Parse SQL/dump format into structured data |

### Data Ingestion Alternatives for FSx for ONTAP (When Snowpipe Is Unavailable)

Since FSx for ONTAP S3 AP does not support S3 Event Notifications, standard Snowpipe auto-ingest is not available. Use these alternatives:

| Method | Description | Latency | Complexity | Reference |
|---|---|---|---|---|
| **FPolicy → Lambda → SNS → Snowpipe** | FPolicy detects NFS and SMB file changes → Lambda sends an SNS notification → Snowpipe REST API triggers load. Design only: the AWS-side part was checked, the Snowflake side was not run end to end, and files written through an access point never trigger it | Not measured end to end | Medium | [FPolicy docs](https://docs.netapp.com/us-en/ontap/nas-audit/fpolicy-config-types-concept.html) |
| **Snowflake Task + COPY INTO** | Scheduled Task runs COPY INTO from stage at intervals | Minutes (configurable) | Low | [Tasks docs](https://docs.snowflake.com/en/user-guide/tasks-intro) |
| **Snowflake Task + ALTER STAGE REFRESH** | Scheduled Task refreshes Directory Table metadata | Minutes | Low | [Tasks docs](https://docs.snowflake.com/en/user-guide/tasks-intro) |
| **External function + Lambda** | Snowflake calls Lambda to check for new files | On-demand | Medium | [External functions](https://docs.snowflake.com/en/sql-reference/external-functions) |
| **AWS Glue → Snowflake** | Glue reads FSx for ONTAP S3 AP → writes to Snowflake via connector | Minutes | Medium | [Glue + FSx tutorial](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/tutorial-transform-data-with-glue.html) |
| **Snowpipe REST API (manual trigger)** | Application calls Snowpipe REST API with file list | Seconds | Low | [Snowpipe REST](https://docs.snowflake.com/en/user-guide/data-load-snowpipe-rest-overview) |

> **FPolicy throughput note**: FPolicy introduces minimal latency on the NFS/SMB I/O path (typically <1ms per operation for passthrough mode). However, under high-frequency file write workloads (thousands of files/second), validate throughput impact on the FSx for ONTAP file system before production deployment.

**Pattern to start with:** the Task-based pattern below. It was run on 2027-01-02 (a new file became visible after 59 seconds with a 1-minute schedule). The FPolicy pattern applies only when NFS or SMB clients write the files.

**Task-based pattern (no FPolicy):**
```
Snowflake Task (for example every minute) ──▶ COPY INTO from @fsxn_stage
                                      │
                                      └── Tracks loaded files automatically (COPY history)
```

## Quick Start

```bash
# 1. Create FSx for ONTAP S3 Access Point (prerequisite)
aws fsx create-and-attach-s3-access-point \
  --name snowflake-ap --type ONTAP \
  --ontap-configuration 'VolumeId=fsvol-xxx,FileSystemIdentity={Type=UNIX,UnixUser={Name=root}}'

# 2. Deploy IAM Role via CloudFormation
cp params.example.json params.json  # Edit: set S3AccessPointArn
./deploy.sh

# 3. Run SQL scripts in Snowflake (01 → 09)
```

## Files

| File | Description |
|------|-------------|
| `template.yaml` | CloudFormation: IAM Role for Snowflake Storage Integration |
| `deploy.sh` | Deployment script (Phase 1 + Phase 2) |
| `params.example.json` | Parameter template |
| `scripts/update_trust_policy.sh` | Phase 2: Update trust with Snowflake info |
| `scripts/configure_fpolicy.py` | ONTAP FPolicy configuration |
| `sql/01-10` | Snowflake SQL setup scripts |
| `docs/ja/` | Japanese documentation |
| `docs/en/` | English documentation |
| `tests/` | Integration tests |

## Known Limitations

> ⚠️ **Important premise**: Snowflake does NOT officially document FSx for ONTAP S3 Access Points as a supported External Stage storage backend. Our validation confirms that read and governance operations work when `AWS_ACCESS_POINT_ARN` is configured, but this is NOT an officially supported configuration by Snowflake. Consult Snowflake Support before production use.

The following limitations are observed when using FSx for ONTAP S3 AP as a Snowflake External Stage:

1. **FSx for ONTAP S3 AP listing latency**: measured at 1.3-1.4x native S3 for up to 5,000 objects (2026-08-05) and 0.7x at 10,000 and 20,000 objects (2026-09-14), so listing is not a practical constraint at that scale. Behaviour above 20,000 objects per directory is unmeasured — consolidate files and partition the key space for large datasets. The earlier "tens of seconds to minutes" and "30-80x" claims did not reproduce ([evidence](../../verification-pack/s3ap-list-latency/evidence/2026-08-05/benchmark-result.yaml))
2. **Pre-signed URL**: AWS's API support table lists `Presign` as Supported (read 2027-01-01 and 2027-01-02; earlier versions said "Not supported"). `GET_PRESIGNED_URL()` generated working URLs. The URL works until it expires with the signer's permissions, so control who can sign and the URL lifetime. A presigned URL bypasses Snowflake query governance
3. **S3 Event Notifications not supported (FSx for ONTAP S3 AP limitation)**: FSx for ONTAP S3 AP does not support S3 Event Notifications, so Snowpipe auto-ingest trigger is not possible (use FPolicy + Lambda as alternative)
4. **Max upload size**: 50 GiB (Multipart Upload supported)
5. **AUTO_REFRESH unavailable**: Depends on S3 Event Notifications which are not supported. Use manual `ALTER STAGE REFRESH` or schedule via Snowflake Task
6. **TO_FILE / FILE data type**: in 2026-05 the legacy functions returned "Remote file not found" on this stage. On 2027-01-02 `AI_COMPLETE` and `AI_PARSE_DOCUMENT` read a stage that carries `AWS_ACCESS_POINT_ARN` directly, and returned the same error on a stage without it. See the note in the operations section
7. **External volume on the access point**: `SYSTEM$VERIFY_EXTERNAL_VOLUME` fails with `GS read after write validation failed: MD5 mismatch` and leaves a 21-byte test object. AWS documents that the ETag is not an MD5 digest, and that conditional writes are not supported. That the ETag is the cause is not confirmed ([log](../../verification-pack/snowflake/evidence/2027-01-02/e-iceberg-log.md))
