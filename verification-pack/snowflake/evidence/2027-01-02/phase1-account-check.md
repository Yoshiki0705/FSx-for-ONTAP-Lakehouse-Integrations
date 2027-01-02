# フェーズ 1: 検証アカウントの確認（読み取りのみ）

実施日時: 2027-01-02 15:50 JST 頃。接続: Snowflake CLI 3.36.0、キーペア認証、ロール `KIRO_VERIFY_ROLE`。識別子は伏せている。

## 環境条件

| 項目 | 値 |
|---|---|
| Snowflake のリージョン | AWS_AP_NORTHEAST_1 |
| Snowflake のバージョン | 10.44.109 |
| アカウント | 試用アカウント（2027-01-02 に新規作成。エディションは未取得） |
| 検証用ウェアハウス | X-Small、自動停止 60 秒、リソースモニター（上限 10 クレジット、75% で通知、100% で停止） |
| ユーザー | `KIRO_SVC`（TYPE = SERVICE、キーペア認証）、ネットワークポリシーなし |

## 実行した SQL と結果

| SQL | 結果 |
|---|---|
| `snow connection test` | Status OK |
| `SELECT CURRENT_ACCOUNT_NAME(), CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE()` | 新アカウント、AWS_AP_NORTHEAST_1、KIRO_VERIFY_ROLE、KIRO_VERIFY_WH |
| `SHOW GRANTS TO ROLE KIRO_VERIFY_ROLE` | CREATE DATABASE（アカウント）、USAGE と OPERATE（ウェアハウス）の 3 件のみ |
| `SHOW PARAMETERS LIKE 'NETWORK_POLICY' IN USER KIRO_SVC` | 値なし |
| `SHOW PARAMETERS LIKE 'NETWORK_POLICY' IN ACCOUNT` | 値なし |
| `SHOW PARAMETERS LIKE 'CORTEX_MODELS_ALLOWLIST' IN ACCOUNT` | ALL（既定値） |
| `SYSTEM$BEHAVIOR_CHANGE_BUNDLE_STATUS('2026_07')` / `('2026_08')` | ENABLED / DISABLED |
| `SHOW GRANTS TO ROLE PUBLIC` | USE AI FUNCTIONS（アカウント）と `SNOWFLAKE.CORTEX_USER`（データベースロール） |
| `SHOW GRANTS TO APPLICATION ROLE SNOWFLAKE.PUBLIC` | `CORTEX-MODEL-ROLE-ALL` への USAGE |
| `SELECT * FROM SNOWFLAKE.TRUST_CENTER.FINDINGS` | エラー 002003。スキーマが存在しないか権限がない（KIRO_VERIFY_ROLE に Trust Center の閲覧権限がない） |
| `SHOW USERS` | KIRO_SVC と YOSHIKI の 2 件。メール列は、このロールでは読めない |

## 出典（取得日 2026-12-25、Snowflake 公式）

- [CREATE STORAGE INTEGRATION](https://docs.snowflake.com/en/sql-reference/sql/create-storage-integration)
- [CREATE EXTERNAL VOLUME](https://docs.snowflake.com/en/sql-reference/sql/create-external-volume)
- [CREATE EXTERNAL TABLE](https://docs.snowflake.com/en/sql-reference/sql/create-external-table)
- [CREATE ICEBERG TABLE (Snowflake-managed)](https://docs.snowflake.com/en/sql-reference/sql/create-iceberg-table-snowflake)
- [CREATE CORTEX SEARCH SERVICE](https://docs.snowflake.com/en/sql-reference/sql/create-cortex-search)
- [CREATE DYNAMIC TABLE](https://docs.snowflake.com/en/sql-reference/sql/create-dynamic-table)
- [Privileges and model access for Cortex AI Functions](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-privileges-and-access)
- [CORTEX_MODELS_ALLOWLIST no longer controls model access（2026_07 バンドル）](https://docs.snowflake.com/en/release-notes/bcr-bundles/2026_07/bcr-2378)
- [Legacy SNOWFLAKE.CORTEX functions removed in inactive accounts（2026_08 バンドル）](https://docs.snowflake.com/en/release-notes/bcr-bundles/2026_08/bcr-2432)
