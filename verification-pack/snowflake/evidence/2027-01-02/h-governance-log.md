# External Table へのガバナンス機能の適用（実行ログ）

実施: 2027-01-02。Snowflake 10.44.109（Enterprise）。対象は `ET_REVIEWS`（Access Point 上の CSV を読む External Table）。

結果の要約: タグとマスキングポリシーは External Table の列に適用でき、マスキングの結果が返った。行アクセスポリシーは仮想列にアタッチできない（エラー 003557）。VARIANT 列（`VALUE`）には適用でき、ビューに適用すると 5 行のうち 3 行が返った。

```
### CREATE MASKING POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.MP_TEXT AS (v STRING) RETURNS STRING -> CASE WHEN CURRENT_ROLE()='ACCOUNTADMIN' THEN v ELSE '***' END
exit=0 duration=2.9s
CREATE MASKING POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.MP_TEXT AS (v STRING) RETURNS STRING -> CASE WHEN CURRENT_ROLE()='ACCOUNTADMIN' THEN v ELSE '***' END
+----------------------------------------------+
| status                                       |
|----------------------------------------------|
| Masking policy MP_TEXT successfully created. |
+----------------------------------------------+


### ALTER TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS MODIFY COLUMN review SET MASKING POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.MP_TEXT
exit=0 duration=2.0s
ALTER TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS MODIFY COLUMN review SET MASKING POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.MP_TEXT
+----------------------------------+
| status                           |
|----------------------------------|
| Statement executed successfully. |
+----------------------------------+


### SELECT id, review FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ORDER BY id LIMIT 2
exit=0 duration=2.9s
SELECT id, review FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ORDER BY id LIMIT 2
+-------------+
| ID | REVIEW |
|----+--------|
| 1  | ***    |
| 2  | ***    |
+-------------+


### CREATE ROW ACCESS POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.RAP_ID AS (i INT) RETURNS BOOLEAN -> i <= 3
exit=0 duration=1.9s
CREATE ROW ACCESS POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.RAP_ID AS (i INT) RETURNS BOOLEAN -> i <= 3
+-----------------------------------------------------+
| status                                              |
|-----------------------------------------------------|
| Row access policy 'RAP_ID' is successfully created. |
+-----------------------------------------------------+


### ALTER TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ADD ROW ACCESS POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.RAP_ID ON (id)
exit=1 duration=1.9s
ALTER TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ADD ROW ACCESS POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.RAP_ID ON (id)
╭─ Error ────────────────────────────────────────────────────────────────────────────────────╮
│ 003557 (0A000): 01c97a51-c805-bb3f-0000-0006287635c5: SQL compilation error: Row access    │
│ policy cannot be attached to a VIRTUAL_COLUMN column.                                      │
╰────────────────────────────────────────────────────────────────────────────────────────────╯
To send feedback about Snowflake CLI: snow feedback


### SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
exit=0 duration=1.8s
SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
+---+
| N |
|---|
| 5 |
+---+


### CREATE TAG FSXN_S3AP_REVERIFY_DB.BRONZE.TG_CLASS
exit=0 duration=1.9s
CREATE TAG FSXN_S3AP_REVERIFY_DB.BRONZE.TG_CLASS
+------------------------------------+
| status                             |
|------------------------------------|
| Tag TG_CLASS successfully created. |
+------------------------------------+


### ALTER TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS SET TAG FSXN_S3AP_REVERIFY_DB.BRONZE.TG_CLASS = 'internal'
exit=0 duration=1.9s
ALTER TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS SET TAG FSXN_S3AP_REVERIFY_DB.BRONZE.TG_CLASS = 'internal'
+----------------------------------+
| status                           |
|----------------------------------|
| Statement executed successfully. |
+----------------------------------+


### SELECT SYSTEM$GET_TAG('FSXN_S3AP_REVERIFY_DB.BRONZE.TG_CLASS','FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS','TABLE') AS tag_value
exit=0 duration=1.8s
SELECT SYSTEM$GET_TAG('FSXN_S3AP_REVERIFY_DB.BRONZE.TG_CLASS','FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS','TABLE') AS tag_value
+-----------+
| TAG_VALUE |
|-----------|
| internal  |
+-----------+


### CREATE ROW ACCESS POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.RAP_VAR AS (v VARIANT) RETURNS BOOLEAN -> TRUE
exit=0
CREATE ROW ACCESS POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.RAP_VAR AS (v VARIANT) RETURNS BOOLEAN -> TRUE
+------------------------------------------------------+
| status                                               |
|------------------------------------------------------|
| Row access policy 'RAP_VAR' is successfully created. |
+------------------------------------------------------+


### ALTER TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ADD ROW ACCESS POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.RAP_VAR ON (VALUE)
exit=0
ALTER TABLE FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS ADD ROW ACCESS POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.RAP_VAR ON (VALUE)
+----------------------------------+
| status                           |
|----------------------------------|
| Statement executed successfully. |
+----------------------------------+


### CREATE VIEW FSXN_S3AP_REVERIFY_DB.BRONZE.V_REVIEWS AS SELECT id, review FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
exit=0
CREATE VIEW FSXN_S3AP_REVERIFY_DB.BRONZE.V_REVIEWS AS SELECT id, review FROM FSXN_S3AP_REVERIFY_DB.BRONZE.ET_REVIEWS
+--------------------------------------+
| status                               |
|--------------------------------------|
| View V_REVIEWS successfully created. |
+--------------------------------------+


### ALTER VIEW FSXN_S3AP_REVERIFY_DB.BRONZE.V_REVIEWS ADD ROW ACCESS POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.RAP_ID ON (id)
exit=0
ALTER VIEW FSXN_S3AP_REVERIFY_DB.BRONZE.V_REVIEWS ADD ROW ACCESS POLICY FSXN_S3AP_REVERIFY_DB.BRONZE.RAP_ID ON (id)
+----------------------------------+
| status                           |
|----------------------------------|
| Statement executed successfully. |
+----------------------------------+


### SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.V_REVIEWS
exit=0
SELECT COUNT(*) AS n FROM FSXN_S3AP_REVERIFY_DB.BRONZE.V_REVIEWS
+---+
| N |
|---|
| 3 |
+---+
```
