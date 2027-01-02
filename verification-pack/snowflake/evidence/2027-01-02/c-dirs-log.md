# 論点 C と鮮度: 多階層ディレクトリと External Table の更新（実行ログ）

実施: 2027-01-02。ステージは ARN あり（ST_arn）。HEAD は AWS CLI で Access Point の別名に対して実行。

```

### SELECT COUNT(*) AS n_noarn FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_noarn
exit=0 duration=2.6s
SELECT COUNT(*) AS n_noarn FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_noarn
+---------+
| N_NOARN |
|---------|
| 0       |
+---------+


### SELECT COUNT(*) AS n_arn FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn
exit=0 duration=2.1s
SELECT COUNT(*) AS n_arn FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn
+-------+
| N_ARN |
|-------|
| 5     |
+-------+


### SELECT COUNT(*) AS dir_arn FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn)
exit=0 duration=1.7s
SELECT COUNT(*) AS dir_arn FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn)
+---------+
| DIR_ARN |
|---------|
| 5       |
+---------+


### SELECT COUNT(*) AS dir_noarn FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn)
exit=0 duration=1.8s
SELECT COUNT(*) AS dir_noarn FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_noarn)
+-----------+
| DIR_NOARN |
|-----------|
| 5         |
+-----------+


### SELECT $1 AS id, METADATA$FILENAME AS f FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/dir001/ (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV') ORDER BY 1
exit=0 duration=2.5s
SELECT $1 AS id, METADATA$FILENAME AS f FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/dir001/ (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV') ORDER BY 1
+-----------------------------------------------+
| ID | F                                        |
|----+------------------------------------------|
| 4  | snowflake-readme-verify/dir001/a.csv     |
| 5  | snowflake-readme-verify/dir001/a.csv     |
| 6  | snowflake-readme-verify/dir001/sub/b.csv |
| 7  | snowflake-readme-verify/dir001/sub/b.csv |
| 8  | snowflake-readme-verify/dir001/sub/b.csv |
+-----------------------------------------------+


### SELECT METADATA$FILENAME AS f, COUNT(*) AS n FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV', PATTERN=>'.*sub/.*[.]csv') GROUP BY 1
exit=0 duration=2.0s
SELECT METADATA$FILENAME AS f, COUNT(*) AS n FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV', PATTERN=>'.*sub/.*[.]csv') GROUP BY 1
+----------------------------------------------+
| F                                        | N |
|------------------------------------------+---|
| snowflake-readme-verify/dir001/sub/b.csv | 3 |
+----------------------------------------------+


### COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.T_arn FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/dir001/ FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=0 duration=2.9s
COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.T_arn FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/dir001/ FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
+-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| file                                                                                                          | status | rows_parsed | rows_loaded | error_limit | errors_seen | first_error | first_error_line | first_error_character | first_error_column_name |
|---------------------------------------------------------------------------------------------------------------+--------+-------------+-------------+-------------+-------------+-------------+------------------+-----------------------+-------------------------|
| s3://<AP_ALIAS>/snowflake-readme-verify/dir001/a.csv     | LOADED | 2           | 2           | 1           | 0           | None        | None             | None                  | None               

### SELECT COUNT(*) AS t_arn_rows FROM FSXN_S3AP_REVERIFY_DB.BRONZE.T_arn
exit=0 duration=1.8s
SELECT COUNT(*) AS t_arn_rows FROM FSXN_S3AP_REVERIFY_DB.BRONZE.T_arn
+------------+
| T_ARN_ROWS |
|------------|
| 8          |
+------------+


### CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_part (region STRING AS (SPLIT_PART(SPLIT_PART(METADATA$FILENAME,'region=',2),'/',1)), id INT AS (VALUE:id::INT)) PARTITION BY (region) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/parquet/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=PARQUET)
exit=0 duration=2.5s
CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_part (region STRING AS (SPLIT_PART(SPLIT_PART(METADATA$FILENAME,'region=',2),'/',1)), id INT AS (VALUE:id::INT)) PARTITION BY (region) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/parquet/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=PARQUET)
+-------------------------------------+
| status                              |
|-------------------------------------|
| Table ET_PART successfully created. |
+-------------------------------------+


### SELECT region, COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_part GROUP BY 1 ORDER BY 1
exit=0 duration=2.5s
SELECT region, COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_part GROUP BY 1 ORDER BY 1
+------------+
| REGION | N |
|--------+---|
| osaka  | 2 |
| tokyo  | 3 |
+------------+


### SELECT COUNT(*) AS n_tokyo FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_part WHERE region='tokyo'
exit=0 duration=2.8s
SELECT COUNT(*) AS n_tokyo FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_part WHERE region='tokyo'
+---------+
| N_TOKYO |
|---------|
| 3       |
+---------+

"8994579f63b6a63058617c6d5037a72b-1"

### SELECT COUNT(*) AS et_before_refresh FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn
exit=0 duration=1.8s
SELECT COUNT(*) AS et_before_refresh FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn
+-------------------+
| ET_BEFORE_REFRESH |
|-------------------|
| 5                 |
+-------------------+


### ALTER EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn REFRESH
exit=0 duration=2.1s
ALTER EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn REFRESH
+------------------------------------------------------------------------------------------+
| file                                    | status         | description                   |
|-----------------------------------------+----------------+-------------------------------|
| snowflake-readme-verify/dir001/late.csv | REGISTERED_NEW | File registered successfully. |
+------------------------------------------------------------------------------------------+


### SELECT COUNT(*) AS et_after_refresh FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn
exit=0 duration=1.9s
SELECT COUNT(*) AS et_after_refresh FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_arn
+------------------+
| ET_AFTER_REFRESH |
|------------------|
| 6                |
+------------------+


### SELECT COUNT(*) AS dir_before_refresh FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn)
exit=0 duration=1.8s
SELECT COUNT(*) AS dir_before_refresh FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn)
+--------------------+
| DIR_BEFORE_REFRESH |
|--------------------|
| 5                  |
+--------------------+


### ALTER STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn REFRESH
exit=0 duration=2.0s
ALTER STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn REFRESH
+------------------------------------------------------------------------------------------+
| file                                    | status         | description                   |
|-----------------------------------------+----------------+-------------------------------|
| snowflake-readme-verify/dir001/late.csv | REGISTERED_NEW | File registered successfully. |
+------------------------------------------------------------------------------------------+


### SELECT COUNT(*) AS dir_after_refresh FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn)
exit=0 duration=1.7s
SELECT COUNT(*) AS dir_after_refresh FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn)
+-------------------+
| DIR_AFTER_REFRESH |
|-------------------|
| 6                 |
+-------------------+

HEAD snowflake-readme-verify/dir001 exit=254  aws: [ERROR]: An error occurred (404) when calling the HeadObject operation: Not Found 
HEAD snowflake-readme-verify/dir001/ exit=254  aws: [ERROR]: An error occurred (404) when calling the HeadObject operation: Not Found 
HEAD snowflake-readme-verify/dir001/sub/ exit=254  aws: [ERROR]: An error occurred (404) when calling the HeadObject operation: Not Found 
```
