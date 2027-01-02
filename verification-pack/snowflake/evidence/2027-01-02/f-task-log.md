# 論点 F: Task による取り込み（実行ログ）
実施: 2027-01-02。Task を 2 つ（`ALTER EXTERNAL TABLE ... REFRESH` と `COPY INTO`）、スケジュールは 1 分。ウェアハウスは X-Small。
注記: 末尾の `TASK_HISTORY` の取得クエリは構文エラー（002004）で、結果に使っていない。

## 計測ログ

```
CREATE TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.T_TASK (id INT, name STRING, amount INT)
+------------------------------------+
| status                             |
|------------------------------------|
| Table T_TASK successfully created. |
+------------------------------------+
CREATE EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_TASK (id INT AS (VALUE:c1::INT)) LOCATION=@FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/taskdir/ AUTO_REFRESH=FALSE REFRESH_ON_CREATE=TRUE FILE_FORMAT=(TYPE=CSV SKIP_HEADER=1)
+-------------------------------------+
| status                              |
|-------------------------------------|
| Table ET_TASK successfully created. |
+-------------------------------------+
CREATE TASK FSXN_S3AP_REVERIFY_DB.BRONZE.TASK_REFRESH WAREHOUSE=KIRO_VERIFY_WH SCHEDULE='1 MINUTE' AS ALTER EXTERNAL TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_TASK REFRESH
+-----------------------------------------+
| status                                  |
|-----------------------------------------|
| Task TASK_REFRESH successfully created. |
+-----------------------------------------+
CREATE TASK FSXN_S3AP_REVERIFY_DB.BRONZE.TASK_COPY WAREHOUSE=KIRO_VERIFY_WH SCHEDULE='1 MINUTE' AS COPY INTO FSXN_S3AP_REVERIFY_DB.BRONZE.T_TASK FROM @FSXN_S3AP_REVERIFY_DB.BRONZE.ST_arn/taskdir/ FILE_FORMAT=(FORMAT_NAME='FSXN_S3AP_REVERIFY_DB.BRONZE.FF_CSV')
+--------------------------------------+
| status                               |
|--------------------------------------|
| Task TASK_COPY successfully created. |
+--------------------------------------+
ALTER TASK FSXN_S3AP_REVERIFY_DB.BRONZE.TASK_REFRESH RESUME
+----------------------------------+
| status                           |
|----------------------------------|
| Statement executed successfully. |
+----------------------------------+
ALTER TASK FSXN_S3AP_REVERIFY_DB.BRONZE.TASK_COPY RESUME
+----------------------------------+
| status                           |
|----------------------------------|
| Statement executed successfully. |
+----------------------------------+
put f1 at t=0
t=20s external_table_rows=0 task_copy_table_rows=0
t=39s external_table_rows=0 task_copy_table_rows=0
t=59s external_table_rows=1 task_copy_table_rows=1
first_visible: external_table=59s copy_table=59s
ALTER TASK FSXN_S3AP_REVERIFY_DB.BRONZE.TASK_REFRESH SUSPEND
+----------------------------------+
| status                           |
|----------------------------------|
| Statement executed successfully. |
+----------------------------------+
ALTER TASK FSXN_S3AP_REVERIFY_DB.BRONZE.TASK_COPY SUSPEND
+----------------------------------+
| status                           |
|----------------------------------|
| Statement executed successfully. |
+----------------------------------+
SELECT NAME, STATE, SCHEDULED_TIME, COMPLETED_TIME FROM TABLE(FSXN_S3AP_REVERIFY_DB.BRONZE.TASK_HISTORY(RESULT_LIMIT=>20)) ORDER BY SCHEDULED_TIME
╭─ Error ────────────────────────────────────────────────────────────────────────────────────╮
│ 002004 (42601): 01c97a3d-c805-bb3f-0000-0006287634e5: SQL compilation error:               │
│ Invalid identifier FSXN_S3AP_REVERIFY_DB.BRONZE.TASK_HISTORY                               │
╰────────────────────────────────────────────────────────────────────────────────────────────╯
To send feedback about Snowflake CLI: snow feedback
```
