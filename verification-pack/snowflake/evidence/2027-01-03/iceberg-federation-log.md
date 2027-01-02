# Snowflake の Managed Iceberg テーブルを、外部のエンジンから読む（2027-01-03）

実施日: 2027-01-03（日本時間）。識別子（アカウント ID、バケット名、Snowflake のアカウント名、ワークスペースの URL、メールアドレス）は伏せている。各手順は 1 回ずつ実行した。

この記録は、次の 2 点を確かめたもの。

- Databricks の Unity Catalog から、Snowflake の Managed Iceberg テーブルを、両社が文書化している経路（カタログのフェデレーション）で読めるか。2027-01-02 の記録（[e-iceberg-log.md](../2027-01-02/e-iceberg-log.md) と Databricks 側の [b-c-d-log.md](../../../databricks/evidence/2027-01-02/b-c-d-log.md)）では、Glue に手作業で登録したテーブル定義を使い、テーブルとして読めなかった。
- Snowflake でテーブルに付けたマスキングポリシーと行アクセスポリシーが、外部のエンジンの読み取りでどう扱われるか（`docs/en/unverified-inventory.md` の UNV-004）。

手順と画面は [runbook.md](runbook.md) にある。

## 環境条件

| 項目 | 値 |
|---|---|
| Snowflake | Enterprise エディションの試用アカウント、AWS ap-northeast-1、バージョン 10.44.109、ウェアハウスは X-Small（クレジットの上限 5 のリソースモニター付き） |
| Databricks | 試用アカウント（AWS）。Unity Catalog のメタストアは us-west-2。SQL Warehouse はサーバーレス（Pro、チャネル CURRENT）。Databricks CLI v1.34.0 |
| 保存先 | ap-northeast-1 の汎用バケット 1 つ。FSx for ONTAP の S3 Access Points は使っていない（Access Point を外部ボリュームにすると、2027-01-02 に `SYSTEM$VERIFY_EXTERNAL_VOLUME` が失敗している） |
| 外部エンジン（2 つ目） | PyIceberg 0.12.0（Python 3.12、macOS） |
| データ | 合成データ。`ORDERS_ICE` 5 行（ポリシーなし）、`CUSTOMERS_ICE` 6 行（メールアドレスは `example.com`） |

## 1. Snowflake の準備と、Snowflake の中での対照

外部ボリュームは、汎用バケットの `iceberg/` 接頭辞を指す。IAM ロールの信頼ポリシーを Snowflake の IAM ユーザーと外部 ID で更新した後、`SYSTEM$VERIFY_EXTERNAL_VOLUME` は `success: true` を返した。

```sql
CREATE ICEBERG TABLE orders_ice (order_id INT, site STRING, amount NUMBER(10,0))
  CATALOG = 'SNOWFLAKE' EXTERNAL_VOLUME = 'ICE_EV' BASE_LOCATION = 'orders_ice';
CREATE ICEBERG TABLE customers_ice (customer_id INT, region STRING, email STRING, amount NUMBER(10,0))
  CATALOG = 'SNOWFLAKE' EXTERNAL_VOLUME = 'ICE_EV' BASE_LOCATION = 'customers_ice';

CREATE MASKING POLICY email_mask AS (v STRING) RETURNS STRING ->
  CASE WHEN CURRENT_ROLE() = 'ICE_ADMIN' THEN v ELSE '***MASKED***' END;
CREATE ROW ACCESS POLICY region_rap AS (r STRING) RETURNS BOOLEAN ->
  CURRENT_ROLE() = 'ICE_ADMIN' OR r = 'tokyo';
ALTER ICEBERG TABLE customers_ice MODIFY COLUMN email SET MASKING POLICY email_mask;
ALTER ICEBERG TABLE customers_ice ADD ROW ACCESS POLICY region_rap ON (region);
```

読み取り用のロール `ICE_READER` には、データベースとスキーマの USAGE、2 つのテーブルの SELECT、外部ボリュームの USAGE を付けた。

| ロール | `CUSTOMERS_ICE` の SELECT の結果 |
|---|---|
| `ICE_ADMIN`（所有者） | 6 行。メールアドレスはそのまま |
| `ICE_READER` | 3 行（region が tokyo の行）。メールアドレスは `***MASKED***` |

`ORDERS_ICE` は 5 行、amount の合計 400（tokyo 320、osaka 80）。

## 2. Databricks からのカタログのフェデレーションでの読み取り

[Databricks のドキュメント](https://docs.databricks.com/aws/en/query-federation/snowflake-catalog-federation)（2027-01-03 に全文を確認）の手順に従った。

1. ストレージ資格情報（IAM ロール）。検証は READ、LIST、PATH_EXISTS が PASS。
2. 外部ロケーションを 2 つ。テーブルの場所（`iceberg/`、読み取り専用）と、外部カタログの保存先（`dbx-meta/`）。
3. Snowflake への接続（`TYPE snowflake`）。認証は PEM の秘密鍵（暗号化なし。Snowflake JDBC は暗号化した鍵に対応しない、とドキュメントにある）。ロールは `ICE_READER`、ウェアハウスは `ICE_WH`。
4. 外部カタログ。

```sql
CREATE FOREIGN CATALOG fsxn_sf_ice_cat USING CONNECTION fsxn_sf_ice
  OPTIONS (database 'ICE_DB',
           authorized_paths 's3://<bucket>/iceberg/',
           storage_root 's3://<bucket>/dbx-meta/');
```

作成の直後、`SHOW TABLES IN fsxn_sf_ice_cat.lake` は 0 件だった。`REFRESH FOREIGN CATALOG fsxn_sf_ice_cat`（81 秒）の後、2 つのテーブルが出た。

| クエリ | 結果 |
|---|---|
| `SELECT site, COUNT(*), SUM(amount) FROM fsxn_sf_ice_cat.lake.orders_ice GROUP BY site` | osaka 2 件 80、tokyo 3 件 320（Snowflake の値と一致） |
| `SELECT customer_id, region, email FROM fsxn_sf_ice_cat.lake.customers_ice` | **6 行。メールアドレスはマスクされない** |
| `DESCRIBE TABLE EXTENDED`（2 つのテーブル） | `Provider: iceberg`、`Type: EXTERNAL`。Catalog Explorer の表示は Type `Foreign`、Data source `Iceberg` |

`Provider: iceberg` は、ドキュメントの「カタログのフェデレーションで読んだテーブルは Iceberg と表示され、JDBC へ退避したテーブルは Snowflake と表示される」に当たる。

### Snowflake 側のクエリ履歴

`INFORMATION_SCHEMA.QUERY_HISTORY_BY_USER` で `FSXN_ICE_READER`（接続に使ったユーザー）の直近 20 分を読んだ。記録されていたのは次の種類だけで、`CUSTOMERS_ICE` のデータに対する SELECT はなかった。

- `DESC TABLE "LAKE"."CUSTOMERS_ICE"`、`SHOW ICEBERG TABLES IN SCHEMA "LAKE" ...`
- `SELECT SYSTEM$GET_ICEBERG_TABLE_INFORMATION(?)`（メタデータの場所の取得）
- `DESC EXTERNAL VOLUME "ICE_EV"`

Databricks は、メタデータの場所を Snowflake から受け取り、データファイルを自分のストレージ資格情報で直接読んでいる。Snowflake のポリシーは評価されていない。Snowflake のドキュメントも、保存先へ直接アクセスできる利用者には Snowflake がデータの保護を強制できない、と書いている（[Scan Plan API の Considerations](https://docs.snowflake.com/en/user-guide/tables-iceberg-enforce-access-policies-scan-plan-api)）。

### Unity Catalog の行フィルターと列マスク

外部カタログのテーブルに、Unity Catalog の行フィルターと列マスクを付けた。関数は `workspace.fsxn_ice_gov` に置いた。

```sql
CREATE FUNCTION workspace.fsxn_ice_gov.tokyo_only(r STRING) RETURN r = 'tokyo';
CREATE FUNCTION workspace.fsxn_ice_gov.mask_email(e STRING) RETURN '***MASKED***';
ALTER TABLE fsxn_sf_ice_cat.lake.customers_ice SET ROW FILTER workspace.fsxn_ice_gov.tokyo_only ON (region);
ALTER TABLE fsxn_sf_ice_cat.lake.customers_ice ALTER COLUMN email SET MASK workspace.fsxn_ice_gov.mask_email;
```

その後の `SELECT` は 3 行（customer_id 1、2、6、region は tokyo）、メールアドレスは `***MASKED***` を返した。Snowflake で `ICE_READER` が見る結果と同じ。Catalog Explorer の Policies タブは ABAC のポリシーだけを一覧し、テーブルに直接付けた行フィルターは表示しなかった（列マスクは Overview の Columns に表示された）。

## 3. PyIceberg からの Horizon Catalog の Iceberg REST での読み取り

[Snowflake のドキュメント](https://docs.snowflake.com/en/user-guide/tables-iceberg-access-using-external-query-engine-snowflake-horizon)（2027-01-03 に確認）の手順で、鍵ペアの JWT（`snow connection generate-jwt`）をアクセストークンに交換し、スコープは `session:role:ICE_READER` にした。カタログの URI は `https://<account>.snowflakecomputing.com/polaris/api/catalog`、`warehouse` はデータベース名 `ICE_DB`。

| テーブル | 条件 | 結果 |
|---|---|---|
| `LAKE.ORDERS_ICE` | vended credentials | 5 行を読めた |
| `LAKE.CUSTOMERS_ICE` | vended credentials | `loadTable` が `403 ForbiddenException: Authorization failed` |
| `LAKE.CUSTOMERS_ICE` | `scan-planning-mode = server` | 同じ 403（`loadTable` で失敗し、スキャン計画の要求まで進まない） |
| `LAKE.CUSTOMERS_ICE` | `X-Iceberg-Access-Delegation` なし | 同じ 403 |

`/v1/config` は、`POST .../tables/{table}/plan` などスキャン計画の endpoint を返した。同じ 403 は、DuckDB の Iceberg 拡張の公開 Issue にも報告されている（[duckdb-iceberg #977](https://github.com/duckdb/duckdb-iceberg/issues/977)）。Snowflake がポリシーを外部エンジンで強制する方法として挙げているのは、Iceberg 1.11 以降の Spark による Scan Plan API と、Snowflake Connector for Spark の 2 つ（[ドキュメント](https://docs.snowflake.com/en/user-guide/tables-iceberg-query-using-external-query-engine-snowflake-horizon-enforce-access-policies)）。Spark の結果は「4.」にある。

## 4. Spark（Iceberg 1.11.0）からの Scan Plan API での読み取り

ローカルの Spark 3.5.10（OpenJDK 21、`local[2]`）に `iceberg-spark-runtime-3.5_2.12:1.11.0` と `iceberg-aws-bundle:1.11.0` を入れ、Snowflake のドキュメントの設定（REST カタログ、トークン、`scope = session:role:ICE_READER`、vended credentials）で読んだ。

| 設定 | `LAKE.ORDERS_ICE`（ポリシーなし） | `LAKE.CUSTOMERS_ICE`（ポリシー付き） |
|---|---|---|
| ドキュメントの設定のまま | 読めた（osaka 2 件 80、tokyo 3 件 320） | `ForbiddenException: Forbidden: Authorization failed` |
| `scan-planning-mode = server` を追加 | `RESTException: ... code: 405 ... HTTP 405 Method Not Allowed` | 同じ 403 |

Snowflake のドキュメントは、Iceberg 1.11 以降の Spark で Scan Plan API がポリシーを強制すると書いているが、この環境では、ポリシー付きのテーブルを読めなかった。原因は特定できていない。確かめたのは、読み取り用のロールに外部ボリュームの USAGE、テーブルの SELECT、データベースとスキーマの USAGE があることと、`/v1/config` がスキャン計画の endpoint を返すことまで。

## 5. Databricks からの Snowflake のビューの読み取り

Databricks のドキュメントは、ビューは常に JDBC で Snowflake へ問い合わせると書いている。`CUSTOMERS_ICE` を元にしたビュー `CUSTOMERS_V` を作り、`ICE_READER` に SELECT を付けた。`REFRESH FOREIGN SCHEMA fsxn_sf_ice_cat.lake` の後、ビューは外部カタログに出た。

| 項目 | 結果 |
|---|---|
| `SELECT customer_id, region, email FROM fsxn_sf_ice_cat.lake.customers_v` | 3 行（tokyo）、メールアドレスは `***MASKED***` |
| `DESCRIBE TABLE EXTENDED` | `Type: FOREIGN`、`Provider: snowflake` |
| Snowflake のクエリ履歴 | `FSXN_ICE_READER` が、ウェアハウス `ICE_WH` で、ビューへの SELECT（Databricks が組み立てた副問い合わせの形）を実行していた |

ビュー経由では、クエリは Snowflake のコンピュートで実行され、Snowflake のポリシーが接続のロールで評価される。

## 結果のまとめ

| 読み手 | 経路 | ポリシーなしのテーブル | ポリシー付きのテーブル |
|---|---|---|---|
| Snowflake（`ICE_READER`） | Snowflake の SQL | 5 行 | 3 行、マスクあり |
| Databricks | カタログのフェデレーション（ストレージを直接読む） | 5 行、値が一致 | 6 行、マスクなし（Snowflake のポリシーは評価されない） |
| Databricks | 同上 + Unity Catalog の行フィルターと列マスク | 未実施 | 3 行、マスクあり |
| Databricks | Snowflake のビュー（JDBC、Snowflake のコンピュート） | 未実施 | 3 行、マスクあり |
| PyIceberg 0.12.0 | Horizon Catalog の Iceberg REST | 5 行 | 403 で拒否（データは返らない） |
| Spark 3.5.10 + Iceberg 1.11.0 | Horizon Catalog の Iceberg REST（ドキュメントの設定） | 5 行 | 403 で拒否（原因は未特定） |

## この記録から言えないこと

- Spark の Scan Plan API でポリシー付きのテーブルが読めなかった原因。
- 大きなテーブル、分割したテーブル、スキーマの変更、書き込み（理由: 範囲外）。
- FSx for ONTAP の S3 Access Points の上の Iceberg（理由: 範囲外。Access Point を外部ボリュームにする段階で失敗する）。

## 作成したリソースと削除

[created-resources.md](created-resources.md) に一覧と削除の状態を書く。
