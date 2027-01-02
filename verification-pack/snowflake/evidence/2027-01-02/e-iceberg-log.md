# 論点 E: Iceberg と外部ボリューム（実行ログ）
実施: 2027-01-02。Snowflake 10.44.109、AWS ap-northeast-1。

## E-1 標準 S3 の外部ボリューム: SYSTEM$VERIFY_EXTERNAL_VOLUME（成功）

```
success: true
writeResult: PASSED
readResult: PASSED
listResult: PASSED
deleteResult: PASSED
awsRoleArnValidationResult: PASSED
```

## E-2 標準 S3 に Managed Iceberg を作成してロード

```
### CREATE ICEBERG TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.IT_MANAGED (id INT, name STRING, amount INT) CATALOG='SNOWFLAKE' EXTERNAL_VOLUME='EV_REVERIFY_S3' BASE_LOCATION='it_managed/'
exit=0 duration=3.2s
CREATE ICEBERG TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.IT_MANAGED (id INT, name STRING, amount INT) CATALOG='SNOWFLAKE' EXTERNAL_VOLUME='EV_REVERIFY_S3' BASE_LOCATION='it_managed/'
+----------------------------------------+
| status                                 |
|----------------------------------------|
| Table IT_MANAGED successfully created. |
+----------------------------------------+


### COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.IT_MANAGED FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=0 duration=3.7s
COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.IT_MANAGED FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
+-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| file                                                                                                  | status | rows_parsed | rows_loaded | error_limit | errors_seen | first_error | first_error_line | first_error_character | first_error_column_name |
|-------------------------------------------------------------------------------------------------------+--------+-------------+-------------+-------------+-------------+-------------+------------------+-----------------------+-------------------------|
| s3://<AP_ALIAS>/snowflake-readme-verify/root.csv | LOADED | 3           | 3           | 1           | 0           | None        | None             | None                  | None                    |
+-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+


### SELECT COUNT(*) AS n, SUM(amount) AS s FROM FSXN_S3AP_REVERIFY_DB.BRONZE.IT_MANAGED
exit=0 duration=2.6s
SELECT COUNT(*) AS n, SUM(amount) AS s FROM FSXN_S3AP_REVERIFY_DB.BRONZE.IT_MANAGED
+--------+
| N | S  |
|---+----|
| 3 | 60 |
+--------+


### SELECT SYSTEM$GET_ICEBERG_TABLE_INFORMATION('FSXN_S3AP_REVERIFY_DB.BRONZE.IT_MANAGED')
exit=0 duration=1.9s
SELECT SYSTEM$GET_ICEBERG_TABLE_INFORMATION('FSXN_S3AP_REVERIFY_DB.BRONZE.IT_MANAGED')
+--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| SYSTEM$GET_ICEBERG_TABLE_INFORMATION('FSXN_S3AP_REVERIFY_DB.BRONZE.IT_MANAGED')                                                                                                      |
|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| {"metadataLocation":"s3://<BUCKET>/iceberg/it_managed.QYHCU1Gr/metadata/00001-2f68e70c-55f3-4caf-addc-6a9ec011e17c.metadata.json","status":"success"} |
+--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
```

## E-3 バケット内のオブジェクト（Iceberg の実体）

```
iceberg/it_managed.<SUFFIX>/data/23/snow_..._002.parquet
iceberg/it_managed.<SUFFIX>/metadata/00000-....metadata.json
iceberg/it_managed.<SUFFIX>/metadata/00001-....metadata.json
iceberg/it_managed.<SUFFIX>/metadata/...-m0.avro
iceberg/it_managed.<SUFFIX>/metadata/snap-....avro
```

## E-4 外部エンジンでの読み取り（Athena engine version 3）

```
Glue にデータベース snowflake_reverify とテーブル it_managed を登録（table_type=ICEBERG、metadata_location は E-2 の値）。
SELECT COUNT(*) AS n, SUM(amount) AS s FROM snowflake_reverify.it_managed
state: SUCCEEDED
result: n=3, s=60（Snowflake の SELECT と一致）
Databricks からの読み取りは未実施（Databricks のワークスペースがない）。
```

## E-5 Access Point を外部ボリュームにした書き込み: SYSTEM$VERIFY_EXTERNAL_VOLUME（失敗）

```
success: false
awsRoleArnValidationResult: PASSED
writeResult / readResult / listResult / deleteResult: FAILED with exception message SnowflakeInternalException{signature=GS read after write validation failed: MD5 mismatch, internalMsg=[INTERNAL_ERROR: GS read after write validation failed: MD5 mismatch(...StorageUtil:validateMd5AndLength) - MD5 for file: snowflake-readme-verify/iceberg/verify_<N>_... in location: <AP_ALIAS> does not match expected value.
```

## E-6 Access Point 上の外部ボリュームで Iceberg テーブルを作成

```
### CREATE ICEBERG TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.IT_ON_AP (id INT, name STRING, amount INT) CATALOG='SNOWFLAKE' EXTERNAL_VOLUME='EV_REVERIFY_AP' BASE_LOCATION='it_on_ap/'
exit=1 duration=3.8s
CREATE ICEBERG TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.IT_ON_AP (id INT, name STRING, amount INT) CATALOG='SNOWFLAKE' EXTERNAL_VOLUME='EV_REVERIFY_AP' BASE_LOCATION='it_on_ap/'
  Error  
  393927 (42601): 01c97a3a-c805-b9f0-0000-0006287644d9: A test file creation on the external  
  volume EV_REVERIFY_AP active storage location ap1 failed with the message                   
  'SnowflakeInternalException{signature=GS read after write validation failed: MD5 mismatch,  
  internalMsg=[INTERNAL_ERROR: GS read after write validation failed: MD5                     
  mismatch(com.snowflake.common.cloud.storage.StorageUtil:validateMd5AndLength:7255) - MD5    
  for file: snowflake-readme-verify/iceberg/verify_<ACCOUNT_ID>2_439760958 in location:       
  <AP_ALIAS> does not match expected     
  value. expectedMD5=2fcfba2fae72deca40ad00c3d0ee46a8                                         
  resultMD5=66bc0fd322a38174d39a6b85af0aa079-1], userMsg=Processing aborted due to error      
  370001:4081654449; incident 3883833., reporter=unknown, dumpFile= file://null,              
  isAborting=true, isVerbose=false}'. Please ensure the external volume has privileges to     
  write files to the active storage location. If read-only access is intended, set            
  ALLOW_WRITES=false on the external volume.                                                  
 

### COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.IT_ON_AP FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=1 duration=2.4s
COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.IT_ON_AP FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
  Error  
  001757 (42601): 01c97a3a-c805-bb3f-0000-0006287634b1: SQL compilation error:                
  Table 'FSXN_S3AP_REVERIFY_DB.BRONZE.IT_ON_AP' does not exist                                
 
To send feedback about Snowflake CLI: snow feedback


### INSERT INTO FSXN_S3AP_REVERIFY_DB.BRONZE.IT_ON_AP VALUES (1,'x',1)
exit=1 duration=1.9s
INSERT INTO FSXN_S3AP_REVERIFY_DB.BRONZE.IT_ON_AP VALUES (1,'x',1)
  Error  
  002003 (42S02): 01c97a3a-c805-bb3f-0000-0006287634b5: SQL compilation error:                
  Table 'FSXN_S3AP_REVERIFY_DB.BRONZE.IT_ON_AP' does not exist or not authorized. Your        
  primary role KIRO_VERIFY_ROLE or one of your secondary roles must have at least one         
  privilege granted on TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.IT_ON_AP.                           
 
To send feedback about Snowflake CLI: snow feedback
```

## E-7 残ったオブジェクト

検証のたびに、Access Point の `snowflake-readme-verify/iceberg/` に 21 バイトの `verify_<N>_...` が 1 件ずつ残った（2 回の試行で 2 件）。
