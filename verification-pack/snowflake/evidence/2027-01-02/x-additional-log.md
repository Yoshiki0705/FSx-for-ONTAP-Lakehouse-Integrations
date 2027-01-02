# 追加検証: クロスリージョン推論の無効化、UNIX 型 Access Point

実施: 2027-01-02。Snowflake 10.44.109（Enterprise、AWS ap-northeast-1）。

## X-1 `CORTEX_ENABLED_CROSS_REGION = DISABLED`（実施後に `ANY_REGION` へ戻し、読み戻しで確認）

```
### SHOW PARAMETERS LIKE 'CORTEX_ENABLED_CROSS_REGION' IN ACCOUNT
exit=0 duration=3.3s
SHOW PARAMETERS LIKE 'CORTEX_ENABLED_CROSS_REGION' IN ACCOUNT
+-----------------------------------------------------------------------------------------------------------------------------------------------------+
| key                         | value    | default  | level   | description                                                                  | type   |
|-----------------------------+----------+----------+---------+------------------------------------------------------------------------------+--------|
| CORTEX_ENABLED_CROSS_REGION | DISABLED | DISABLED | ACCOUNT | Comma separated list of allowed cortex cross regions. Order does not matter. | STRING |
+-----------------------------------------------------------------------------------------------------------------------------------------------------+


### SELECT AI_COMPLETE('llama3.1-8b', 'Reply with the single word OK') AS r
exit=0 duration=2.3s
SELECT AI_COMPLETE('llama3.1-8b', 'Reply with the single word OK') AS r
+------+
| R    |
|------|
| "OK" |
+------+


### SELECT AI_COMPLETE('claude-sonnet-4-5', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
exit=1 duration=4.1s
SELECT AI_COMPLETE('claude-sonnet-4-5', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
  Error  
  512513 (P0000): <QUERY_ID><ACCOUNT_ID>: Request failed for external function  
  COMPLETE with remote service error: '400 'The model you requested is unavailable in your    
  region. To access it, enable cross region inference. For more information, see              
  https://docs.snowflake.com/en/user-guide/snowflake-cortex/cross-region-inference.'';        
  requests batch-id:                                      

### SELECT AI_COMPLETE('pixtral-large', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
exit=1 duration=2.8s
SELECT AI_COMPLETE('pixtral-large', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
  Error  
  512513 (P0000): <QUERY_ID>: Request failed for external function  
  COMPLETE with remote service error: '400 'The model you requested is unavailable in your    
  region. To access it, enable cross region inference with AWS_EU, AWS_US, ANY_REGION. For    
  more information, see                                                                       
  https://docs.snowflake.com/en/user-guide/snowflake-cortex/cr

### SELECT AI_COMPLETE('llama4-maverick', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
exit=1 duration=2.4s
SELECT AI_COMPLETE('llama4-maverick', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.png')) AS v
  Error  
  100351 (P0000): <QUERY_ID><ACCOUNT_ID>: Request failed for external function  
  _COMPLETE_WITH_PROMPT_HISTORY_LLM$V1 with remote service error: 400 '"The model             
  llama4-maverick has been in legacy state, please use other models."                         
  '; requests batch-id: <QUERY_ID><ACCOUNT_ID>:1:2:0:0; request batch size: 1   
  rows; request retries: 0; response time (last retry): 13.4

### SELECT AI_PARSE_DOCUMENT(TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.pdf'), {'mode':'OCR'}) AS p
exit=0 duration=2.8s
SELECT AI_PARSE_DOCUMENT(TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn','ai/report.pdf'), {'mode':'OCR'}) AS p
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| P                                                                                                                                                                    |
|----------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| {                                                                                                                                                                    |
|   "content": "Inspection report\nLot: A-1042 Result: PASS with 2 minor findings Inspector comment: surface scra

### SELECT id, AI_SENTIMENT(review) AS s FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS WHERE id=1
exit=0 duration=2.5s
SELECT id, AI_SENTIMENT(review) AS s FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS WHERE id=1
+------------------------------------+
| ID | S                             |
|----+-------------------------------|
| 1  | {                             |
|    |   "categories": [             |
|    |     {                         |
|    |       "name": "overall",      |
|    |       "sentiment": "negative" |
|    |     }                         |
|    |   ]                           |
|    | }                             |
+------------------------------------+
```

要約: `llama3.1-8b`、`AI_PARSE_DOCUMENT`、`AI_SENTIMENT` は成功。`claude-sonnet-4-5` と `pixtral-large` は「The model you requested is unavailable in your region. To access it, enable cross region inference」で失敗。`llama4-maverick` は「has been in legacy state」で失敗。`AI_SENTIMENT` の `id=1` の結果が、`ANY_REGION` の実行（positive）と `DISABLED` の実行（negative）で異なった。

## X-2 UNIX 型（root）の Access Point

1. `snowflaketest` ボリューム（セキュリティスタイル NTFS）にアタッチした UNIX 型 AP: ステージの作成が `Access Denied (403)`。自分の管理者権限の `ListObjectsV2` も `AccessDenied`。IAM ロールと AP ポリシーは正しく、ファイルシステム側の認可で拒否された。
2. 同じ SVM に、UNIX スタイルの 1 GiB のボリュームを作成し、UNIX 型（root）の AP をアタッチして、WINDOWS 型と同じ操作を実行した。

```
### CREATE STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn URL='s3://<AP_ALIAS>/snowflake-readme-verify/' STORAGE_INTEGRATION=FSXN_S3AP_REVERIFY_UNIX  DIRECTORY=(ENABLE=TRUE)
exit=0 duration=4.0s
CREATE STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn URL='s3://<AP_ALIAS>/snowflake-readme-verify/' STORAGE_INTEGRATION=FSXN_S3AP_REVERIFY_UNIX  DIRECTORY=(ENABLE=TRUE)
+-------------------------------------------+
| status                                    |
|-------------------------------------------|
| Stage area UX_NOARN successfully created. |
+-------------------------------------------+


### SELECT COUNT(*) AS listed FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn)
exit=0 duration=2.5s
SELECT COUNT(*) AS listed FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn)
+--------+
| LISTED |
|--------|
| 8      |
+--------+


### ALTER STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn REFRESH
exit=0 duration=2.4s
ALTER STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn REFRESH
No data



### SELECT $1,$2,$3 FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn/root.csv (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=1 duration=3.4s
SELECT $1,$2,$3 FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn/root.csv (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
  Error  
  100089 (42501): <QUERY_ID><ACCOUNT_ID>: Failed to access remote file: access  
  denied. Please check your credentials                                                       
 
To send feedback about Snowflake CLI: snow feedback


### COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.TU_noarn FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=1 duration=3.1s
COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.TU_noarn FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
  Error  
  100089 (42501): <QUERY_ID><ACCOUNT_ID>: Failed to access remote file: access  
  denied. Please check your credentials                                                       
 
To send feedback about Snowflake CLI: snow feedback


### CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.EU_noarn (id INT AS (VALUE:c1::INT)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn/dir001/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
exit=0 duration=2.6s
CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.EU_noarn (id INT AS (VALUE:c1::INT)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn/dir001/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
+--------------------------------------+
| status                               |
|--------------------------------------|
| Table EU_NOARN successfully created. |
+--------------------------------------+


### SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.EU_noarn
exit=0 duration=3.6s
SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.EU_noarn
+---+
| N |
|---|
| 0 |
+---+


### CREATE STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn URL='s3://<AP_ALIAS>/snowflake-readme-verify/' STORAGE_INTEGRATION=FSXN_S3AP_REVERIFY_UNIX AWS_ACCESS_POINT_ARN = 'arn:aws:s3:ap-northeast-1:<ACCOUNT_ID>:accesspoint/snowflake-reverify-unix2' DIRECTORY=(ENABLE=TRUE)
exit=0 duration=3.3s
CREATE STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn URL='s3://<AP_ALIAS>/snowflake-readme-verify/' STORAGE_INTEGRATION=FSXN_S3AP_REVERIFY_UNIX AWS_ACCESS_POINT_ARN = 'arn:aws:s3:ap-northeast-1:<ACCOUNT_ID>:accesspoint/snowflake-reverify-unix2' DIRECTORY=(ENABLE=TRUE)
+-----------------------------------------+
| status                                  |
|-----------------------------------------|
| Stage area UX_ARN successfully created. |
+-----------------------------------------+


### SELECT COUNT(*) AS listed FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn)
exit=0 duration=2.4s
SELECT COUNT(*) AS listed FROM DIRECTORY(@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn)
+--------+
| LISTED |
|--------|
| 8      |
+--------+


### ALTER STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn REFRESH
exit=0 duration=3.1s
ALTER STAGE FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn REFRESH
No data



### SELECT $1,$2,$3 FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn/root.csv (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=0 duration=2.6s
SELECT $1,$2,$3 FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn/root.csv (FILE_FORMAT=>'FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
+--------------+
| $1 | $2 | $3 |
|----+----+----|
| 1  | a  | 10 |
| 2  | b  | 20 |
| 3  | c  | 30 |
+--------------+


### COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.TU_arn FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
exit=0 duration=2.9s
COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.TU_arn FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn/root.csv FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
+-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| file                                                                                                  | status | rows_parsed | rows_loaded | error_limit | errors_seen | first_error | first_error_line | first_error_character | first_error_column_name |
|-------------------------------------------------------------------------------------------------------+--------+-------------+-------------+-------------+-------------+-------------+------------------+-----------------------+-------------------------|
| s3://<AP_ALIAS>/snowflake-readme-verify/root.csv | LOADED | 3           | 3           | 1           | 0           | None        | None             | None                  | None                    |
+--------------------------------------------------------------------------------------------------------------------------

### CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.EU_arn (id INT AS (VALUE:c1::INT)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn/dir001/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
exit=0 duration=2.5s
CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.EU_arn (id INT AS (VALUE:c1::INT)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn/dir001/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
+------------------------------------+
| status                             |
|------------------------------------|
| Table EU_ARN successfully created. |
+------------------------------------+


### SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.EU_arn
exit=0 duration=2.7s
SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.EU_arn
+---+
| N |
|---|
| 5 |
+---+


### SELECT AI_PARSE_DOCUMENT(TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn','ai/report.pdf'), {'mode':'OCR'}) AS p
exit=0 duration=5.0s
SELECT AI_PARSE_DOCUMENT(TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn','ai/report.pdf'), {'mode':'OCR'}) AS p
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| P                                                                                                                                                                    |
|----------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| {                                                                                                                                                                    |
|   "content": "Inspection report\nLot: A-1042 Result: PASS with 2 minor findings Inspector comment: surface scratch on panel 7, torque value 12.5 Nm within range .", |
|   "metadata": {                                                                                                                                                      |
|     "pageCount": 1,                                                                                                                                                  |
|     

### SELECT AI_COMPLETE('claude-sonnet-4-5', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn','ai/report.png')) AS v
exit=0 duration=4.6s
SELECT AI_COMPLETE('claude-sonnet-4-5', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_arn','ai/report.png')) AS v
+----------+
| V        |
|----------|
| "A-104Z" |
+----------+


### SELECT AI_COMPLETE('claude-sonnet-4-5', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn','ai/report.png')) AS v
exit=1 duration=2.4s
SELECT AI_COMPLETE('claude-sonnet-4-5', 'Read the text in the image and reply with the lot number only', TO_FILE('@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn','ai/report.png')) AS v
  Error  
  100112 (22000): <QUERY_ID><ACCOUNT_ID>: Remote file                           
  '@FSXN_S3AP_REVERIFY_DB.BRONZE.UX_noarn/ai/report.png' was not found. There are several     
  potential causes. The file might not exist. The required credentials may be missing or      
  invalid. If you are running a copy command, please make sure files are not deleted when     
  they are being loaded or files are not being loaded into two different tables concurrently  
  with auto purge option.                                                                     
 �
```

### X-2b ARN の有無による `TO_FILE` のエラー（WINDOWS 型の AP）

```
[ステージ ARN なし] AI_COMPLETE(... TO_FILE) / AI_PARSE_DOCUMENT(TO_FILE) / FL_GET_SIZE(TO_FILE): エラー 100112
  Remote file '@<ステージ>/ai/report.png' was not found. There are several potential causes. The file might not exist. The required credentials may be missing or invalid. ...
[ステージ ARN あり] 3 つとも成功（`A-104Z`、OCR の本文、19151 バイト）
```

## X-3 UNIX 型 AP の外部ボリューム

```
ap policy exit=0
create ev exit=0
verify exit=0
success false
writeResult "FAILED with exception message SnowflakeInternalException{signature=GS read after write validation failed: MD5 mismatch, internalMsg=[INTERNAL_ERROR: GS read after write validation failed: MD5 mismatch(com.snowflake.common.cloud.storage.StorageUtil:validateMd5AndLength:7255) - MD5 for file: snowflake-readme-verify/iceberg2/verif
readResult "FAILED with exception message SnowflakeInternalException{signature=GS read after write validation failed: MD5 mismatch, internalMsg=[INTERNAL_ERROR: GS read after write validation failed: MD5 mismatch(com.snowflake.common.cloud.storage.StorageUtil:validateMd5AndLength:7255) - MD5 for file: snowflake-readme-verify/iceberg2/verif
listResult "FAILED with exception message SnowflakeInternalException{signature=GS read after write validation failed: MD5 mismatch, internalMsg=[INTERNAL_ERROR: GS read after write validation failed: MD5 mismatch(com.snowflake.common.cloud.storage.StorageUtil:validateMd5AndLength:7255) - MD5 for file: snowflake-readme-verify/iceberg2/verif
deleteResult "FAILED with exception message SnowflakeInternalException{signature=GS read after write validation failed: MD5 mismatch, internalMsg=[INTERNAL_ERROR: GS read after write validation failed: MD5 mismatch(com.snowflake.common.cloud.storage.StorageUtil:validateMd5AndLength:7255) - MD5 for file: snowflake-readme-verify/iceberg2/verif
awsRoleArnValidationResult "PASSED"
```

## X-4 サーバーサイドコピー

AWS は、同じリージョン内で、汎用バケットと FSx for ONTAP のボリュームにアタッチした access point の間の両方向について、`CopyObject` と `UploadPartCopy` をドキュメントに記載している（[互換性の表](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)、2027-01-02 に確認）。この検証で実行したのは、汎用バケットから access point への `CopyObject` で、2027-01-02 に成功した。最初の実行の出力は保存していなかったため、同日に取り直した（[ログ](x4-copy-bucket-to-ap-log.md)）。access point から汎用バケットへの向きは、この検証の結果に含めない。別の検証の記録は[ノート](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/data-utilization/notes/access-point-to-bucket-copy-denied.md)にある。
