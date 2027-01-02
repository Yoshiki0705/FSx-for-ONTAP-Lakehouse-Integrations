# 論点 B: AWS_ACCESS_POINT_ARN の有無（実行ログ）

実施: 2027-01-02。ステージ ST_noarn は ARN なし、ST_arn は ARN あり。実行者は KIRO_SVC（ロール KIRO_VERIFY_ROLE）、ウェアハウス X-Small。

```

### USE WAREHOUSE KIRO_VERIFY_WH; SELECT CURRENT_TIMESTAMP()
exit=0 duration=2.3s
USE WAREHOUSE KIRO_VERIFY_WH;
+----------------------------------+
| status                           |
|----------------------------------|
| Statement executed successfully. |
+----------------------------------+
SELECT CURRENT_TIMESTAMP()
+----------------------------------+
| CURRENT_TIMESTAMP()              |
|----------------------------------|
| 2027-01-01 23:05:30.862000-08:00 |
+----------------------------------+


### CREATE FILE FORMAT FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV TYPE=CSV SKIP_HEADER=1
exit=0 duration=1.8s
CREATE FILE FORMAT FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV TYPE=CSV SKIP_HEADER=1
+------------------------------------------+
| status                                   |
|------------------------------------------|
| File format FF_CSV successfully created. |
+------------------------------------------+


### CREATE FILE FORMAT FSXN_S3AP_REVERIFY_DB.BRONZE.FF_PQ TYPE=PARQUET
exit=0 duration=2.0s
CREATE FILE FORMAT FSXN_S3AP_REVERIFY_DB.BRONZE.FF_PQ TYPE=PARQUET
+-----------------------------------------+
| status                                  |
|-----------------------------------------|
| File format FF_PQ successfully created. |
+-----------------------------------------+


### CREATE STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn URL='s3://<AP_ALIAS>/snowflake-readme-verify/' STORAGE_INTEGRATION=FSXN_S3AP_REVERIFY  DIRECTORY=(ENABLE=TRUE)
exit=0 duration=3.8s
CREATE STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn URL='s3://<AP_ALIAS>/snowflake-readme-verify/' STORAGE_INTEGRATION=FSXN_S3AP_REVERIFY  DIRECTORY=(ENABLE=TRUE)
+-------------------------------------------+
| status                                    |
|-------------------------------------------|
| Stage area ST_NOARN successfully created. |
+-------------------------------------------+


### LIST @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn
exit=0 duration=3.4s
LIST @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn
+--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| name                                                                                                                        | size | md5                                | last_modified                |
|-----------------------------------------------------------------------------------------------------------------------------+------+------------------------------------+------------------------------|
| s3://<AP_ALIAS>/snowflake-readme-verify/dir001/a.csv                   | 29   | f55145fdc24f82d579eabff8143b2625-1 | Sat, 2 Jan 2027 07:05:09 GMT |
| s3://<AP_ALIAS>/snowflake-readme-verify/dir001/sub/b.csv               | 36   | 379d4856cf2bc1fdb311889326a9806e-1 | Sat, 2 Jan 2027 07:05:10 GMT |
| s3://<AP_ALIAS>/snowflake-readme-verify/parquet/region=osaka/d.parquet | 797  | 32762c8c0360b4d68f2b4e9b0d0b55ca-1 | Sat, 2 Jan 2027 07:05:11 GMT |
| s3://<AP_ALIAS>/snowflake-readme-verify/parquet/region=tokyo/d.parquet | 809  | e92e7cb163b2e51f7fef1c137aa32d2d-1 | Sat, 2 Jan 2027 07:05:10 GMT |
| s3://<AP_ALIAS>

### SELECT $1,$2,$3 FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn/root.csv (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=1 duration=2.7s
SELECT $1,$2,$3 FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn/root.csv (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
╭─ Error ────────────────────────────────────────────────────────────────────────────────────╮
│ 100089 (42501): 01c97a29-c805-bb3f-0000-0006287633f9: Failed to access remote file: access │
│ denied. Please check your credentials                                                      │
╰────────────────────────────────────────────────────────────────────────────────────────────╯
To send feedback about Snowflake CLI: snow feedback


### SELECT * FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn/parquet/region=tokyo/d.parquet (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_PQ')
exit=1 duration=2.3s
SELECT * FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn/parquet/region=tokyo/d.parquet (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_PQ')
╭─ Error ────────────────────────────────────────────────────────────────────────────────────╮
│ 100089 (42501): 01c97a29-c805-bb3f-0000-0006287633fd: Failed to access remote file: access │
│ denied. Please check your credentials                                                      │
╰────────────────────────────────────────────────────────────────────────────────────────────╯
To send feedback about Snowflake CLI: snow feedback


### CREATE TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.T_noarn (id INT, name STRING, amount INT)
exit=0 duration=1.9s
CREATE TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.T_noarn (id INT, name STRING, amount INT)
+-------------------------------------+
| status                              |
|-------------------------------------|
| Table T_NOARN successfully created. |
+-------------------------------------+


### COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.T_noarn FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=1 duration=3.3s
COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.T_noarn FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
╭─ Error ────────────────────────────────────────────────────────────────────────────────────╮
│ 100089 (42501): 01c97a29-c805-b9f0-0000-00062876442d: Failed to access remote file: access │
│ denied. Please check your credentials                                                      │
╰────────────────────────────────────────────────────────────────────────────────────────────╯
To send feedback about Snowflake CLI: snow feedback


### CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_noarn (id INT AS (VALUE:c1::INT), name STRING AS (VALUE:c2::STRING)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn/dir001/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
exit=0 duration=2.6s
CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_noarn (id INT AS (VALUE:c1::INT), name STRING AS (VALUE:c2::STRING)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn/dir001/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
+--------------------------------------+
| status                               |
|--------------------------------------|
| Table ET_NOARN successfully created. |
+--------------------------------------+


### SELECT * FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_noarn
exit=0 duration=2.4s
SELECT * FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_noarn
No data



### ALTER STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn REFRESH
exit=0 duration=2.2s
ALTER STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn REFRESH
No data



### SELECT RELATIVE_PATH, SIZE FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn)
exit=0 duration=2.0s
SELECT RELATIVE_PATH, SIZE FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn)
+---------------------------------------+
| RELATIVE_PATH                  | SIZE |
|--------------------------------+------|
| dir001/a.csv                   | 29   |
| dir001/sub/b.csv               | 36   |
| parquet/region=osaka/d.parquet | 797  |
| parquet/region=tokyo/d.parquet | 809  |
| root.csv                       | 36   |
+---------------------------------------+


### CREATE STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn URL='s3://<AP_ALIAS>/snowflake-readme-verify/' STORAGE_INTEGRATION=FSXN_S3AP_REVERIFY AWS_ACCESS_POINT_ARN = 'arn:aws:s3:ap-northeast-1:<ACCOUNT_ID>:accesspoint/<AP_NAME>' DIRECTORY=(ENABLE=TRUE)
exit=0 duration=2.8s
CREATE STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn URL='s3://<AP_ALIAS>/snowflake-readme-verify/' STORAGE_INTEGRATION=FSXN_S3AP_REVERIFY AWS_ACCESS_POINT_ARN = 'arn:aws:s3:ap-northeast-1:<ACCOUNT_ID>:accesspoint/<AP_NAME>' DIRECTORY=(ENABLE=TRUE)
+-----------------------------------------+
| status                                  |
|-----------------------------------------|
| Stage area ST_ARN successfully created. |
+-----------------------------------------+


### LIST @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn
exit=0 duration=1.9s
LIST @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn
+--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| name                                                                                                                        | size | md5                                | last_modified                |
|-----------------------------------------------------------------------------------------------------------------------------+------+------------------------------------+------------------------------|
| s3://<AP_ALIAS>/snowflake-readme-verify/dir001/a.csv                   | 29   | f55145fdc24f82d579eabff8143b2625-1 | Sat, 2 Jan 2027 07:05:09 GMT |
| s3://<AP_ALIAS>/snowflake-readme-verify/dir001/sub/b.csv               | 36   | 379d4856cf2bc1fdb311889326a9806e-1 | Sat, 2 Jan 2027 07:05:10 GMT |
| s3://<AP_ALIAS>/snowflake-readme-verify/parquet/region=osaka/d.parquet | 797  | 32762c8c0360b4d68f2b4e9b0d0b55ca-1 | Sat, 2 Jan 2027 07:05:11 GMT |
| s3://<AP_ALIAS>/snowflake-readme-verify/parquet/region=tokyo/d.parquet | 809  | e92e7cb163b2e51f7fef1c137aa32d2d-1 | Sat, 2 Jan 2027 07:05:10 GMT |
| s3://<AP_ALIAS>

### SELECT $1,$2,$3 FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/root.csv (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=0 duration=2.9s
SELECT $1,$2,$3 FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/root.csv (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
+--------------+
| $1 | $2 | $3 |
|----+----+----|
| 1  | a  | 10 |
| 2  | b  | 20 |
| 3  | c  | 30 |
+--------------+


### SELECT * FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/parquet/region=tokyo/d.parquet (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_PQ')
exit=0 duration=2.3s
SELECT * FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/parquet/region=tokyo/d.parquet (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_PQ')
+------------------+
| $1               |
|------------------|
| {                |
|   "amount": 100, |
|   "id": 1        |
| }                |
| {                |
|   "amount": 200, |
|   "id": 2        |
| }                |
| {                |
|   "amount": 300, |
|   "id": 3        |
| }                |
+------------------+


### CREATE TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.T_arn (id INT, name STRING, amount INT)
exit=0 duration=1.9s
CREATE TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.T_arn (id INT, name STRING, amount INT)
+-----------------------------------+
| status                            |
|-----------------------------------|
| Table T_ARN successfully created. |
+-----------------------------------+


### COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.T_arn FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=0 duration=2.8s
COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.T_arn FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
+-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| file                                                                                                  | status | rows_parsed | rows_loaded | error_limit | errors_seen | first_error | first_error_line | first_error_character | first_error_column_name |
|-------------------------------------------------------------------------------------------------------+--------+-------------+-------------+-------------+-------------+-------------+------------------+-----------------------+-------------------------|
| s3://<AP_ALIAS>/snowflake-readme-verify/root.csv | LOADED | 3           | 3           | 1           | 0           | None        | None             | None                  | None                    |
+-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+


### CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn (id INT AS (VALUE:c1::INT), name STRING AS (VALUE:c2::STRING)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/dir001/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
exit=0 duration=2.2s
CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn (id INT AS (VALUE:c1::INT), name STRING AS (VALUE:c2::STRING)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/dir001/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
+------------------------------------+
| status                             |
|------------------------------------|
| Table ET_ARN successfully created. |
+------------------------------------+


### SELECT * FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn
exit=0 duration=2.3s
SELECT * FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn
+--------------------------+
| VALUE        | ID | NAME |
|--------------+----+------|
| {            | 4  | d    |
|   "c1": "4", |    |      |
|   "c2": "d", |    |      |
|   "c3": "40" |    |      |
| }            |    |      |
| {            | 5  | e    |
|   "c1": "5", |    |      |
|   "c2": "e", |    |      |
|   "c3": "50" |    |      |
| }            |    |      |
| {            | 6  | f    |
|   "c1": "6", |    |      |
|   "c2": "f", |    |      |
|   "c3": "60" |    |      |
| }            |    |      |
| {            | 7  | g    |
|   "c1": "7", |    |      |
|   "c2": "g", |    |      |
|   "c3": "70" |    |      |
| }            |    |      |
| {            | 8  | h    |
|   "c1": "8", |    |      |
|   "c2": "h", |    |      |
|   "c3": "80" |    |      |
| }            |    |      |
+--------------------------+


### ALTER STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn REFRESH
exit=0 duration=1.9s
ALTER STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn REFRESH
No data



### SELECT RELATIVE_PATH, SIZE FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn)
exit=0 duration=1.9s
SELECT RELATIVE_PATH, SIZE FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn)
+---------------------------------------+
| RELATIVE_PATH                  | SIZE |
|--------------------------------+------|
| dir001/a.csv                   | 29   |
| dir001/sub/b.csv               | 36   |
| parquet/region=osaka/d.parquet | 797  |
| parquet/region=tokyo/d.parquet | 809  |
| root.csv                       | 36   |
+---------------------------------------+

```
