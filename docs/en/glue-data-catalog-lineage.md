# AWS Glue Data Catalog Lineage with FSx for ONTAP S3 Access Points
🌐 [日本語](../ja/glue-data-catalog-lineage.md)

## Summary

AWS Glue Data Catalog Lineage (announced 2026-11-29) records which datasets a job or a `CreateTable` call read and wrote, and returns the graph through `GetLineageNode`. This page records what happens when the dataset sits behind an Amazon FSx for NetApp ONTAP (FSx for ONTAP) S3 Access Points alias.

Measured in `ap-northeast-1` on 2026-12-24 (see [Measurement conditions](#measurement-conditions)):

1. A Glue table whose `Location` is `s3://<access point alias>/data/` got lineage. `GetLineageNode` returned a dataset node for the S3 location (source identifier `s3://<alias>/data`), a job node `glue_manual.<database>.<table>`, and a dataset node for the table with its schema. A second table on a plain S3 location string returned the same three-node shape.
2. `PostLineageEvent` accepted an OpenLineage event that names the alias as the input dataset (HTTP 200, no error). The event attached to the same S3 location node that `CreateTable` had created.
3. Athena engine v3, Athena with the DuckDB engine and a Glue 6.1 job were not run. The step that creates the S3 buckets was blocked by a guard in the working environment, so there was no results location for Athena and no output location for the job. What this page says about those engines comes from the documentation only.

The graph shows that a table was defined over an access point alias. It does not show that the data lives on an FSx for ONTAP volume: the node carries the alias string, not the file system, SVM or volume.

## Who this is for

You serve data from FSx for ONTAP through S3 Access Points to Glue, Athena, EMR or Spark, and you want to know whether the new lineage feature shows those flows, which engines emit lineage, and what appears on the graph.

## Documented behavior

This section comes from the AWS documentation listed in [Sources](#sources), read on 2026-12-24. None of it was exercised except what the next sections report.

| Item | Documented behavior |
|---|---|
| Automatic capture | Amazon EMR (emr-spark-8.2.0 and later), AWS Glue ETL (6.1 and later), Amazon SageMaker AI, and tables created in the Data Catalog |
| Reads only | A query that only reads data (for example `SELECT`) is not captured |
| Not in the support matrix | Amazon Athena and Amazon Redshift are not listed as lineage sources |
| `CreateTable` | Lineage from the table's S3 or DynamoDB location to the table, with a job node `glue_manual.<database>.<table>`. Lineage is recorded again only when an update changes the location or columns |
| Third-party sources | Snowflake and Databricks Unity Catalog through AWS Glue crawlers; open-source Spark, Airflow and dbt through the OpenLineage transport; your own code through `PostLineageEvent` |
| Federated tables, resource links | No lineage |
| Delivery | Asynchronous and best effort. The documentation says not to use lineage as a compliance audit log; use AWS CloudTrail and AWS Lake Formation audit logs |
| Deleting a table | Does not remove its lineage |
| Scope | One lineage graph per account per Region. Cross-account lineage is not supported |
| Permissions | `glue:PostLineageEvent` for senders, `glue:GetLineageNode` for readers. Lake Formation permissions do not grant access to lineage |
| System table | Optional export of events to `aws-catalog.lineage.events` (S3 Tables). It is an account-wide setting and was not turned on in this run |
| Price | I did not find a separate lineage price on the pages listed in Sources. Not confirmed |

## Measurement conditions

| Item | Value |
|---|---|
| Date and Region | 2026-12-24, ap-northeast-1 |
| Storage | One new FSx for ONTAP volume on an existing file system and SVM, and an internet-origin S3 Access Point with file system user UNIX `root` |
| Data | One Snappy Parquet file, 10,000 rows, 7 columns, uploaded through the alias with `PutObject` |
| Glue table | External table, Parquet SerDe, `Location = s3://<alias>/data/` |
| Control | A second table with the same definition and `Location = s3://dd26g-ctrl-<epoch>/data/`, where that bucket was not created (see below) |
| Client | boto3 1.45.8 (`get_lineage_node`, `post_lineage_event`). AWS CLI 2.38.3 did not have these operations |
| Identifier forms | `GetLineageNode` accepts a table ARN, a node ID, or a source identifier |

The control is weaker than planned. The control bucket could not be created, so the control table is a Glue metadata entry whose `Location` is only a string. `CreateTable` does not read the location, so the control still shows whether the lineage side depends on the location being an access point alias. It shows nothing about reading data from that bucket.

## Measured on FSx for ONTAP S3 Access Points

Node IDs are masked (`<node-s3>`, `<node-job-manual>`, `<node-job-event>`, `<node-table>`). They are not needed to reproduce the result.

### CreateTable on an access point alias

Lookups made one to two minutes after `CreateTable` returned `EntityNotFoundException` for the table ARN, `aws://glue/<account>/<db>/<table>`, `glue_manual.<db>.<table>`, `<db>.<table>`, and `s3://<alias>/data/`. A later lookup (in the same minute as the `PostLineageEvent` call below) resolved the table ARN. For the control table the ARN resolved on the third poll at a 30-second interval, so between 60 and 90 seconds after creation. The exact time for the access point table was not measured.

`GetLineageNode` for the table ARN returned:

| Field | Value |
|---|---|
| `TypeName` | `DatasetLineageNode` |
| `Name` | `table/<database>/<table>` |
| `UpstreamNodes` | `<node-job-manual>` and `<node-job-event>` |
| Forms | `DatasetSchema` with the 7 columns; `DatasetLifecycleStateChange` = `CREATE` |

`GetLineageNode` for `<node-job-manual>` returned `SourceIdentifier` = `glue_manual.<database>.<table>`, a `Description` of "Created by" followed by the ARN of the calling principal (an assumed role), and `UpstreamNodes` = `<node-s3>`. `GetLineageNode` for `<node-s3>` returned `SourceIdentifier` = `s3://<alias>/data` (no trailing slash), `Name` = `data`, and an empty Dataset form `{}`. The node holds the alias string only. The control table produced the same shapes, with `SourceIdentifier` = `s3://dd26g-ctrl-<epoch>/data`.

### PostLineageEvent naming the alias

A `COMPLETE` run event with job `dd26g` / `ap_alias_probe`, input namespace `s3://<alias>` and name `data`, and output namespace `arn:aws:glue:ap-northeast-1:<account>` and name `table/<database>/<table>` returned HTTP 200 with no body. After the event, `<node-s3>` listed both job nodes as downstream and the table node listed both as upstream. The event used the namespace and name format that the documentation gives for S3 datasets, so it joined the node `CreateTable` had made and no second node appeared. The alias was not rejected or rewritten.

### After deleting the tables

I deleted both tables and called `GetLineageNode` on the table node again. It still resolved with the same upstream nodes, which matches the documented behavior that deleting a table keeps its lineage. Nodes created by a test run therefore stay in the account and Region. I found no operation that deletes them.

## What was not run

Reasons use one of two labels: blocked in the environment, or out of scope.

| Item | Reason | What to read instead |
|---|---|---|
| Athena engine v3 CTAS from the access point table | Blocked in the environment: creating the bucket for the Athena results location was refused by a guard | The support matrix does not list Athena, so no lineage is expected. Not observed |
| Athena with the DuckDB engine | Blocked in the environment: same reason | Same as above |
| Glue 6.1 job that reads the alias and writes a bucket | Blocked in the environment: no output bucket | Reads through an alias from Glue 4.0 are in the [glue-etl evidence record](../../verification-pack/glue-etl/evidence/2026-05-23/evidence-record.yaml). Lineage needs 6.1 or later, and no Spark lineage event was captured in this run |
| System table `aws-catalog.lineage.events` | Out of scope: account-wide setting | Documentation only |
| Snowflake and Databricks crawlers | Out of scope | Next section |

Because the Athena and Glue job steps did not run, this page makes no claim that either produces or lacks lineage against an access point. The only negative expectation, Athena producing none, comes from the documentation's support matrix.

Search note: `PostLineageEvent` and `GetLineageNode` have no match in the 15 sibling repositories searched; they cover reads and writes through access points, not lineage. <!-- spoke-checked: aws-service -->

## Third-party catalog connection (documentation research only)

Not run in this work. The AWS pages describe two paths:

- **Snowflake**: a crawler on a `SNOWFLAKE` connection reads query and access history (Enterprise Edition or higher). The first run collects the last 7 days. Temporary tables and lineage from Python, Java or Scala code are not captured.
- **Databricks Unity Catalog**: a crawler on a `DATABRICKS` connection reads `system.access.table_lineage` and `system.access.column_lineage` through a SQL warehouse. The first run collects the last 7 days. Later runs stop two hours before the current time.

For a lakehouse on FSx for ONTAP S3 Access Points, these crawlers send what Snowflake or Databricks recorded. If a table there is backed by an external location on an access point, the node name is whatever those systems record. I did not check what that looks like.

## Reproduction steps

1. Create an internet-origin S3 Access Point on a test volume and upload a Parquet file under `data/`.
2. Create a Glue database and a table with `Location = s3://<alias>/data/`. Create a second table on an ordinary S3 location.
3. Call `GetLineageNode` with the table ARN (`arn:aws:glue:<region>:<account>:table/<db>/<table>`). Retry for a few minutes, because the graph is built asynchronously.
4. Follow `UpstreamNodes` from the table to the `glue_manual.<db>.<table>` job node, then to the S3 dataset node.
5. Optionally call `PostLineageEvent` with an OpenLineage run event and check that the S3 node gets a second downstream job.
6. Delete the tables, the database, the access point and the volume. Lineage nodes remain.

Permissions used: `glue:GetLineageNode`, `glue:PostLineageEvent`, and the Glue table calls.

## Sources

Read on 2026-12-24.

- [How lineage capture works](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-how-it-works.html)
- [Data lineage support matrix](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-support-matrix.html)
- [Lineage for AWS Glue Data Catalog tables and crawlers](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-crawlers-mv.html)
- [Lineage for AWS Glue ETL jobs](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-glue-etl.html)
- [Querying lineage with the lineage APIs](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-query-api.html)
- [Publishing data lineage programmatically](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-publish-api.html)
- [Considerations](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-considerations.html)
- [Troubleshooting data lineage](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-troubleshooting.html)
- [Lineage from Snowflake](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-snowflake.html)
- [Lineage from Databricks Unity Catalog](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-databricks.html)
- [GetLineageNode API reference](https://docs.aws.amazon.com/glue/latest/webapi/API_GetLineageNode.html)

Evidence record: [`evidence-record.yaml`](../../verification-pack/glue-lineage/evidence/2026-12-24/evidence-record.yaml)
