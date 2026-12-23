🌐 **English** | [日本語](../ja/cortex-search-and-readiness-notes.md)

# Snowflake Cortex Search, ML Boundary and PoC Questions for FSx for ONTAP S3 Access Points

This page keeps material that was moved out of the article [Snowflake and FSx for ONTAP S3 Access Points](https://dev.to/aws-builders/snowflake-and-fsx-for-ontap-s3-access-points-from-access-denied-to-working-external-tables-9k8) when it was shortened. It covers Amazon FSx for NetApp ONTAP data read through S3 Access Points from Snowflake. It is design guidance, not a legal, compliance or regulatory judgment, and it does not compare Snowflake with other platforms.

Snowflake does not list FSx for ONTAP S3 Access Points as a verified External Stage storage target. The behavior below was observed in the environment recorded under [`verification-pack/snowflake/`](../../../../verification-pack/snowflake/) (2026-05 to 2026-08, Tokyo region) and was not re-run when this page was written (2026-12-23).

## Cortex Search over Data Loaded with COPY INTO

A Cortex Search service needs its source query to read an internal table, so data from an External Stage is loaded first with `COPY INTO`. The feature matrix in the [Internal Table Ingestion Guide](internal-table-ingestion-guide.md) records this requirement. The sequence that was run:

```sql
-- 1. Load data from the External Stage (with AWS_ACCESS_POINT_ARN) into an internal table
COPY INTO sensor_documents FROM @fsxn_stage_with_arn/sensor-data/
  FILE_FORMAT = (TYPE = PARQUET);

-- 2. Create the Cortex Search service on the loaded table
CREATE OR REPLACE CORTEX SEARCH SERVICE sensor_search_service
  ON text_column
  WAREHOUSE = COMPUTE_WH
  TARGET_LAG = '1 hour'
  AS (SELECT * FROM sensor_documents);

-- 3. Query it
SELECT PARSE_JSON(
  SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
    'sensor_search_service',
    '{"query": "high temperature anomaly", "columns": ["text_column"], "limit": 5}'
  )
);
```

- **Dataset and result.** 1,000 rows of IoT sensor readings loaded from the access point. The query returned results in 198 ms. This was a single observation at publication time (2026-05). No run record was kept, so it is a sizing reference for this dataset and not a service-level figure.
- **Syntax source.** The `CREATE CORTEX SEARCH SERVICE` form follows the [Snowflake reference](https://docs.snowflake.com/en/sql-reference/sql/create-cortex-search), which lists `ON`, `WAREHOUSE`, `TARGET_LAG` and `AS <query>`. The role that creates the service needs the privileges that page lists, including the `SNOWFLAKE.CORTEX_USER` or `SNOWFLAKE.CORTEX_EMBED_USER` database role. Check the same page for the current option list, because it adds options over time.
- **Data location changes.** After `COPY INTO`, the loaded copy is stored in Snowflake and is outside ONTAP's snapshots, FlexClone and file permissions. Record who approved the copy and which prefix was loaded.
- **Not measured.** Scale beyond the 1,000-row dataset, and whether the feature's release status in your edition and region meets your requirements. Check the [Cortex Search overview](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-search/cortex-search-overview) for current availability.

## ML Boundary When Data Is Read from the External Stage

Reading through an External Table or `COPY INTO` does not by itself put the downstream ML or GenAI workflow under governance. If that data feeds ML or GenAI:

- Register derived datasets in governed Snowflake tables.
- Record where training-data lineage is captured: inside Snowflake or in an external tracker.
- Record the source path (stage name, access point alias, prefix, timestamp).
- Give Snowpark ML workloads only the role privileges they need.
- When using Cortex functions, check that the sensitivity of the input data suits the function and region.

## Discovery Questions for a Snowflake PoC

1. Is the workload read-only analytics, or does it write back?
2. Are Snowflake tags, row access policies or masking required?
3. Is real-time file detection (Snowpipe) needed, or is a scheduled refresh enough?
4. Are the files structured (Parquet, CSV, JSON) or unstructured (images, documents)?
5. Is the data regulated (for example PHI, PII, financial)? If so, review how presigned URLs are governed (see [compatibility matrix](../../../../docs/en/compatibility-matrix.md), Q2).
6. Is the Iceberg table format needed? Writes through an access point are limited: the AWS compatibility page lists conditional writes as not supported (checked 2026-12-23).
7. What are the expected file count and average file size? These affect `LIST` and `REFRESH` time; no figure was measured here.
8. Is the Snowflake account in the same AWS Region as the file system? S3 Access Points are same-Region (see [Discovery Questions](../../../../poc-templates/templates/discovery-questions.md), question 17).

## Conditions for Stopping a Direct-Access PoC

Stop and choose another path (for example `COPY INTO` into an internal table, or staging to standard S3) when any of these holds:

- `SELECT` from the stage still fails with AccessDenied after `AWS_ACCESS_POINT_ARN` is set and the IAM, access point and file system permissions are proven correct.
- The workload needs Iceberg table writes (conditional writes are not supported through the access point, per the AWS compatibility page, checked 2026-12-23).
- The data owner does not approve the access path.
- A `ReadTimeout` occurs. Check SVM DNS and Active Directory configuration first; see [S3 Access Points networking](../../../../docs/en/fsx-ontap-s3ap-networking.md).
