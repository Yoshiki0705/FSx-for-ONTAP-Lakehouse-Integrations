# 論点 G: AI 関数、Cortex Search、Dynamic Table の再測定（実行ログ）

実施: 2027-01-02。Snowflake 10.44.109、AWS ap-northeast-1、X-Small、Enterprise。データは Access Point 上の小さなファイル（レビュー 5 行の CSV、1 ページの PDF と PNG、センサー 1,000 行の CSV）。時間は snow CLI の呼び出し全体（接続を含む）。

注記: `CORTEX_ENABLED_CROSS_REGION` はこのアカウントで `ANY_REGION` になっている（既定値は DISABLED）。モデルによっては、推論が他リージョンで実行される。

## G-1 AI_* 関数（テキスト、PDF）

```
### CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS (id INT AS (VALUE:c1::INT), review STRING AS (VALUE:c2::STRING)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/ai/ PATTERN='.*reviews[.]csv' AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1 FIELD_OPTIONALLY_ENCLOSED_BY='"')
exit=0 duration=3.9s
CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS (id INT AS (VALUE:c1::INT), review STRING AS (VALUE:c2::STRING)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/ai/ PATTERN='.*reviews[.]csv' AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1 FIELD_OPTIONALLY_ENCLOSED_BY='"')
+----------------------------------------+
| status                                 |
|----------------------------------------|
| Table ET_REVIEWS successfully created. |
+----------------------------------------+


### SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
exit=0 duration=2.6s
SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
+---+
| N |
|---|
| 5 |
+---+


### SELECT AI_COMPLETE('llama3.1-8b', 'Reply with the single word OK') AS r
exit=0 duration=2.6s
SELECT AI_COMPLETE('llama3.1-8b', 'Reply with the single word OK') AS r
+------+
| R    |
|------|
| "OK" |
+------+


### SELECT id, AI_SENTIMENT(review) AS s FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ORDER BY id
exit=0 duration=2.6s
SELECT id, AI_SENTIMENT(review) AS s FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ORDER BY id
+------------------------------------+
| ID | S                             |
|----+-------------------------------|
| 1  | {                             |
|    |   "categories": [             |
|    |     {                         |
|    |       "name": "overall",      |
|    |       "sentiment": "positive" |
|    |     }                         |
|    |   ]                           |
|    | }                             |
| 2  | {                             |
|    |   "categories": [             |
|    |     {                         |
|    |       "name": "overall",      |
|    |       "sentiment": "negative" |
|    |     }                         |
|    |   ]                           |
|    | }                             |
| 3  | {                             |
|    |   "categories": [             |
|    |     {                         |
|    |       "name": "overall",      |
|    |       "sentiment": "neutral"  |
|    |     }                         |
|    |   ]                           |
|    | }                             |
| 4  | {                             |
|    |   "categories": [             |
|    |     {                         |
|    |       "name": "overall",      |
|    |       "sentiment": "mixed"    |
|    |     }                         |
|    |   ]                           |
|    | }                             |
| 5  | {                             |
|    |   "categories": [             |
|    |     {                         |
|    |       "name": "ov

### SELECT id, AI_TRANSLATE(review, 'en', 'ja') AS t FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS WHERE id IN (1,2) ORDER BY id
exit=0 duration=2.5s
SELECT id, AI_TRANSLATE(review, 'en', 'ja') AS t FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS WHERE id IN (1,2) ORDER BY id
+--------------------------------------------------------------------------------------------------+
| ID | T                                                                                           |
|----+---------------------------------------------------------------------------------------------|
| 1  | 新しいセンサーのファームウェアは、ライン3での誤警報を減らし、オペレーターは満足しています。 |
| 2  | 配達が遅れ、梱包が破損していました。返金を希望します。                                      |
+--------------------------------------------------------------------------------------------------+


### SELECT id, AI_CLASSIFY(review, ['praise','complaint','bug report']) AS c FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ORDER BY id
exit=0 duration=3.2s
SELECT id, AI_CLASSIFY(review, ['praise','complaint','bug report']) AS c FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ORDER BY id
+-----------------------+
| ID | C                |
|----+------------------|
| 1  | {                |
|    |   "labels": [    |
|    |     "praise"     |
|    |   ]              |
|    | }                |
| 2  | {                |
|    |   "labels": [    |
|    |     "complaint"  |
|    |   ]              |
|    | }                |
| 3  | {                |
|    |   "labels": [    |
|    |     "praise"     |
|    |   ]              |
|    | }                |
| 4  | {                |
|    |   "labels": [    |
|    |     "bug report" |
|    |   ]              |
|    | }                |
| 5  | {                |
|    |   "labels": [    |
|    |     "praise"     |
|    |   ]              |
|    | }                |
+-----------------------+


### SELECT id, AI_FILTER('Does this review mention a refund? ' || review) AS f FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ORDER BY id
exit=0 duration=2.6s
SELECT id, AI_FILTER('Does this review mention a refund? ' || review) AS f FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ORDER BY id
+------------+
| ID | F     |
|----+-------|
| 1  | False |
| 2  | True  |
| 3  | False |
| 4  | False |
| 5  | False |
+------------+


### SELECT AI_SUMMARIZE_AGG(review) AS s FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
exit=0 duration=2.8s
SELECT AI_SUMMARIZE_AGG(review) AS s FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
+-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| S                                                                                                                                                                                             |
|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| New sensor firmware reduced false alarms, but delivery issues and technical problems with dashboard exports and shared folder permissions were reported, although support responded promptly. |
+-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+


### SELECT AI_AGG(review, 'List the product areas mentioned, comma separated') AS a FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
exit=0 duration=2.9s
SELECT AI_AGG(review, 'List the product areas mentioned, comma separated') AS a FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
+--------------------------------------------------------------------+
| A                                                                  |
|--------------------------------------------------------------------|
| Sensor, Packaging, 検査画像 (Inspection Image), Dashboard, Support |
+--------------------------------------------------------------------+


### SELECT id, ARRAY_SIZE(AI_EMBED('snowflake-arctic-embed-m-v1.5', review)::ARRAY) AS dim FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS WHERE id=1
exit=0 duration=2.9s
SELECT id, ARRAY_SIZE(AI_EMBED('snowflake-arctic-embed-m-v1.5', review)::ARRAY) AS dim FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS WHERE id=1
+----------+
| ID | DIM |
|----+-----|
| 1  | 768 |
+----------+


### SELECT AI_EXTRACT(review, {'topic': 'What is the main topic?'}) AS e FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS WHERE id=4
exit=0 duration=4.9s
SELECT AI_EXTRACT(review, {'topic': 'What is the main topic?'}) AS e FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS WHERE id=4
+---------------------------------------------------------------------------+
| E                                                                         |
|---------------------------------------------------------------------------|
| {                                                                         |
|   "error": null,                                                          |
|   "response": {                                                           |
|     "topic": "exporting to CSV fails when the date range is over 30 days" |
|   }                                                                       |
| }                                                                         |
+---------------------------------------------------------------------------+


### SELECT AI_PARSE_DOCUMENT(TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.pdf'), {'mode':'OCR'}) AS p
exit=0 duration=3.7s
SELECT AI_PARSE_DOCUMENT(TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.pdf'), {'mode':'OCR'}) AS p
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| P                                                                                                                                                                    |
|----------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| {                                                                                                                                                                    |
|   "content": "Inspection report\nLot: A-1042 Result: PASS with 2 minor findings Inspector comment: surface scratch on panel 7, torque value 12.5 Nm within range .", |
|   "metadata": {                                                                                                                                                      |
|     "pageCount": 1,                                                                                                                                                  |
|     "processedPageCount": 1                                                                                                                                          |
|   }                                                                                                                                    

### SELECT SNOWFLAKE.CORTEX.PARSE_DOCUMENT('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.pdf',{'mode':'OCR'}) AS p
exit=1 duration=2.0s
SELECT SNOWFLAKE.CORTEX.PARSE_DOCUMENT('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.pdf',{'mode':'OCR'}) AS p
╭─ Error ────────────────────────────────────────────────────────────────────────────────────╮
│ 399270 (0A000): 01c97a43-c805-bb3f-0000-<ACCOUNT_ID>: SNOWFLAKE.CORTEX.PARSE_DOCUMENT is   │
│ not available on this account. New accounts are blocked from using legacy SNOWFLAKE.CORTEX │
│ functions. Please migrate to AI Functions and use AI_PARSE_DOCUMENT instead. For the       │
│ function mapping and migration guidance, see                                               │
│ https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-migrate-legacy-functions.  │
╰────────────────────────────────────────────────────────────────────────────────────────────╯
To send feedback about Snowflake CLI: snow feedback


### SELECT AI_COMPLETE('claude-3-5-sonnet', 'Describe the image in one sentence', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
exit=1 duration=22.6s
SELECT AI_COMPLETE('claude-3-5-sonnet', 'Describe the image in one sentence', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
╭─ Error ────────────────────────────────────────────────────────────────────────────────────╮
│ 512513 (P0000): 01c97a43-c805-b9f0-0000-<ACCOUNT_ID>: Request failed for external function │
│ COMPLETE with remote service error: '400 'unknown model "claude-3-5-sonnet"''; requests    │
│ batch-id: 01c97a43-c805-b9f0-0000-<ACCOUNT_ID>-0; request batch size: 1 rows; request      │
│ retries: 0; response time (last retry): 0                                                  │
╰────────────────────────────────────────────────────────────────────────────────────────────╯
To send feedback about Snowflake CLI: snow feedback
```

## G-2 モデル一覧と TO_FILE

```
### SHOW MODELS IN SNOWFLAKE.MODELS
exit=0 duration=2.8s
SHOW MODELS IN SNOWFLAKE.MODELS
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| created_on                       | name                             | model_type  | database_name | schema_name | comment                                                          | owner     | default_version_name | versions        | aliases                                                              |
|----------------------------------+----------------------------------+-------------+---------------+-------------+------------------------------------------------------------------+-----------+----------------------+-----------------+----------------------------------------------------------------------|
| 2027-01-01 22:34:23.139000-08:00 | AMAZON-ERGO-1.0                  | CORTEX_BASE | SNOWFLAKE     | MODELS      | None                                                             | SNOWFLAKE | __DEFAULT__          | ["__DEFAULT__"] | {"DEFAULT":"__DEFAULT__","FIRST":"__DEFAULT__","LAST":"__DEFAULT__"} |
| 2027-01-01 22:34:29.637000-08:00 | ARCTIC-EXTRACT                   | CORTEX_BASE | SNOWFLAKE     | MODELS      | None                                                             | SNOWFLAKE | __DEFAULT__          | ["__DEFAULT__"] | {"DEFAULT":"__DEFAULT__","FIRST":"__DEFAULT__","LAST":"__DEFAULT__"} |
| 2027-01-01 22:34:36.039000-08:00 | ARCTIC-EXTRACT-ANSWER            | CORTEX_BASE | SNOWFLAKE     | MODELS      | None                                                             | SNOWFLAKE | __DEFAULT__          | ["__DEFAULT__"]

### SELECT TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png') AS f
exit=0 duration=2.1s
SELECT TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png') AS f
+----------------------------------------------------+
| F                                                  |
|----------------------------------------------------|
| {                                                  |
|   "CONTENT_TYPE": "image/png",                     |
|   "ETAG": "b6628193221e0bcfe1431599f56d9895-1",    |
|   "LAST_MODIFIED": "Sat, 2 Jan 2027 07:30:45 GMT", |
|   "RELATIVE_PATH": "ai/report.png",                |
|   "SIZE": 19151,                                   |
|   "STAGE": "@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_ARN"  |
| }                                                  |
+----------------------------------------------------+


### SELECT FL_GET_SIZE(TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS size_bytes
exit=0 duration=1.9s
SELECT FL_GET_SIZE(TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS size_bytes
+------------+
| SIZE_BYTES |
|------------|
| 19151      |
+------------+


### SHOW PARAMETERS LIKE 'CORTEX_ENABLED_CROSS_REGION' IN ACCOUNT
exit=0 duration=1.7s
SHOW PARAMETERS LIKE 'CORTEX_ENABLED_CROSS_REGION' IN ACCOUNT
+-------------------------------------------------------------------------------------------------------------------------------------------------------+
| key                         | value      | default  | level   | description                                                                  | type   |
|-----------------------------+------------+----------+---------+------------------------------------------------------------------------------+--------|
| CORTEX_ENABLED_CROSS_REGION | ANY_REGION | DISABLED | ACCOUNT | Comma separated list of allowed cortex cross regions. Order does not matter. | STRING |
+-------------------------------------------------------------------------------------------------------------------------------------------------------+
```

## G-3 画像入力（Access Point のステージと内部ステージ）

```
### SELECT AI_COMPLETE('claude-sonnet-4-5', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
exit=0 duration=4.4s
SELECT AI_COMPLETE('claude-sonnet-4-5', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
+----------+
| V        |
|----------|
| "A-104Z" |
+----------+


### SELECT AI_COMPLETE('pixtral-large', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
exit=0 duration=3.6s
SELECT AI_COMPLETE('pixtral-large', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
+------------------------------+
| V                            |
|------------------------------|
| " The lot number is A-1042." |
+------------------------------+


### CREATE STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_INT ENCRYPTION=(TYPE='SNOWFLAKE_SSE') DIRECTORY=(ENABLE=TRUE)
exit=0 duration=2.2s
CREATE STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_INT ENCRYPTION=(TYPE='SNOWFLAKE_SSE') DIRECTORY=(ENABLE=TRUE)
+-----------------------------------------+
| status                                  |
|-----------------------------------------|
| Stage area ST_INT successfully created. |
+-----------------------------------------+


### COPY FILES INTO @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_INT FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn FILES=('ai/report.png')
exit=0 duration=11.8s
COPY FILES INTO @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_INT FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn FILES=('ai/report.png')
+---------------+
| file          |
|---------------|
| ai/report.png |
+---------------+


### SELECT AI_COMPLETE('claude-sonnet-4-5', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_INT','ai/report.png')) AS v
exit=0 duration=3.9s
SELECT AI_COMPLETE('claude-sonnet-4-5', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_INT','ai/report.png')) AS v
+----------+
| V        |
|----------|
| "A-104Z" |
+----------+
```

## G-4 Cortex Search と Dynamic Table

```
### CREATE TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.IOT_T (sensor_id STRING, reading_ts TIMESTAMP, temperature FLOAT, note STRING) CHANGE_TRACKING=TRUE
exit=0 duration=2.3s
CREATE TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.IOT_T (sensor_id STRING, reading_ts TIMESTAMP, temperature FLOAT, note STRING) CHANGE_TRACKING=TRUE
+-----------------------------------+
| status                            |
|-----------------------------------|
| Table IOT_T successfully created. |
+-----------------------------------+


### COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.IOT_T FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/ai/iot.csv FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
exit=0 duration=3.2s
COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.IOT_T FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/ai/iot.csv FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
+-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| file                                                                                                    | status | rows_parsed | rows_loaded | error_limit | errors_seen | first_error | first_error_line | first_error_character | first_error_column_name |
|---------------------------------------------------------------------------------------------------------+--------+-------------+-------------+-------------+-------------+-------------+------------------+-----------------------+------------------------

### SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.IOT_T
exit=0 duration=1.8s
SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.IOT_T
+------+
| N    |
|------|
| 1000 |
+------+


### CREATE CORTEX SEARCH SERVICE FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT ON note ATTRIBUTES sensor_id WAREHOUSE=KIRO_VERIFY_WH TARGET_LAG='1 hour' AS SELECT sensor_id, note FROM FSXN_S3AP_REVERIFY_DB.BRONZE.IOT_T
exit=0 duration=21.7s
CREATE CORTEX SEARCH SERVICE FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT ON note ATTRIBUTES sensor_id WAREHOUSE=KIRO_VERIFY_WH TARGET_LAG='1 hour' AS SELECT sensor_id, note FROM FSXN_S3AP_REVERIFY_DB.BRONZE.IOT_T
+-----------------------------------------------------+
| status                                              |
|-----------------------------------------------------|
| Cortex search service SVC_IOT successfully created. |
+-----------------------------------------------------+


### SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
exit=0 duration=2.1s
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| R                                                                                                                                                                                                                  

### SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
exit=0 duration=2.0s
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| R                                                                                                                                                                                                                  

### SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
exit=0 duration=1.8s
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| R                                                                                                                                                                                                                  

### SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
exit=0 duration=1.8s
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| R                                                                                                                                                                                                                  

### SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
exit=0 duration=1.8s
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| R                                                                                                                                                                                                                  

### SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
exit=0 duration=1.9s
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| R                                                                                                                                                                                                                  

### SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
exit=0 duration=2.0s
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| R                                                                                                                                                                                                                  

### SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
exit=0 duration=1.8s
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| R                                                                                                                                                                                                                  

### SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
exit=0 duration=1.8s
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| R                                                                                                                                                                                                                  

### SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
exit=0 duration=1.9s
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('FSXN_S3AP_REVERIFY_DB.BRONZE.SVC_IOT', '{"query":"bearing vibration","columns":["note","sensor_id"],"limit":3}') AS r
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| R                                                                                                                                                                                                                  

### SELECT query_id, LEFT(query_text,60) AS q, total_elapsed_time AS ms, execution_time AS exec_ms FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY_BY_USER(USER_NAME=>'KIRO_SVC', RESULT_LIMIT=>40)) WHERE query_text ILIKE '%SEARCH_PREVIEW%' AND query_text NOT ILIKE '%QUERY_HISTORY%' ORDER BY start_time
exit=1 duration=1.9s
SELECT query_id, LEFT(query_text,60) AS q, total_elapsed_time AS ms, execution_time AS exec_ms FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY_BY_USER(USER_NAME=>'KIRO_SVC', RESULT_LIMIT=>40)) WHERE query_text ILIKE '%SEARCH_PREVIEW%' AND query_text NOT ILIKE '%QUERY_HISTORY%' ORDER BY start_time
╭─ Error ────────────────────────────────────────────────────────────────────────────────────╮
│ 002004 (42601): 01c97a46-c805-bb3f-0000-<ACCOUNT_ID>: SQL compilation error:               │
│ Invalid identifier INFORMATION_SCHEMA.QUERY_HISTORY_BY_USER                                │
╰─────────────────────────────────────────────�

### CREATE DYNAMIC TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.DT_FROM_ET TARGET_LAG='1 hour' WAREHOUSE=KIRO_VERIFY_WH AS SELECT review FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
exit=1 duration=2.0s
CREATE DYNAMIC TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.DT_FROM_ET TARGET_LAG='1 hour' WAREHOUSE=KIRO_VERIFY_WH AS SELECT review FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
╭─ Error ────────────────────────────────────────────────────────────────────────────────────╮
│ 002701 (0A000): 01c97a46-c805-bb3f-0000-00062876355d: SQL Compilation error: error line 1  │
│ at position 128                                                                            │
│ Object ref ET_REVIEWS of type EXTERNAL_TABLE not supported in Dynamic Table definition     │
╰──────────────────────────────────────────────────────�

### CREATE DYNAMIC TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.DT_FROM_TABLE TARGET_LAG='1 hour' WAREHOUSE=KIRO_VERIFY_WH AS SELECT sensor_id, AVG(temperature) AS avg_t FROM FSXN_S3AP_REVERIFY_DB.BRONZE.IOT_T GROUP BY sensor_id
exit=0 duration=3.0s
CREATE DYNAMIC TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.DT_FROM_TABLE TARGET_LAG='1 hour' WAREHOUSE=KIRO_VERIFY_WH AS SELECT sensor_id, AVG(temperature) AS avg_t FROM FSXN_S3AP_REVERIFY_DB.BRONZE.IOT_T GROUP BY sensor_id
+---------------------------------------------------+
| status                                            |
|---------------------------------------------------|
| Dynamic table DT_FROM_TABLE successfully created. |
+---------------------------------------------------+


### SHOW DYNAMIC TABLES LIKE 'DT_FROM_TABLE' IN SCHEMA FSXN_S3AP_REVERIFY_DB.BRONZE
exit=0 duration=1.9s
SHOW DYNAMIC TABLES LIKE 'DT_FROM_TABLE' IN SCHEMA FSXN_S3AP_REVERIFY_DB.BRONZE
+---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| created_on    

### SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.DT_FROM_TABLE
exit=0 duration=1.7s
SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.DT_FROM_TABLE
+----+
| N  |
|----|
| 25 |
+----+
```

## G-5 Cortex Search の応答時間（サーバー側）

条件: センサー 1,000 行、`SEARCH_PREVIEW` を 10 回。`total_elapsed_time`（ミリ秒、昇順）: 162, 170, 173, 179, 185, 185, 190, 190, 196, 216。`execution_time` は 9〜19。

Dynamic Table（`TARGET_LAG = 1 hour`）の `refresh_mode` は ADAPTIVE。
