# 手順書: Snowflake の Managed Iceberg テーブルを Databricks から読み、ポリシーの扱いを確かめる

Snowflake が汎用 S3 バケットに書いた Managed Iceberg テーブルを、Databricks の Unity Catalog から、カタログのフェデレーションで読む手順です。あわせて、Snowflake でテーブルに付けたマスキングポリシーと行アクセスポリシーが、Databricks の読み取りでどう扱われるかを確かめます。結果の記録は [iceberg-federation-log.md](iceberg-federation-log.md) にあります。

画面の識別子（アカウント名、ホスト名、メールアドレス）は灰色の矩形で伏せています。`<bucket>`、`<account>` は自分の値に置き換えてください。

## 前提

- Snowflake: Enterprise エディション以上（マスキングポリシーと行アクセスポリシーに必要）。`ACCOUNTADMIN` で初期設定を行える
- Databricks: Unity Catalog が有効なワークスペース。SQL Warehouse はサーバーレスか Pro（2025.16 以降）。メタストアの管理者か、`CREATE CONNECTION` と `CREATE CATALOG` の権限
- AWS: 汎用 S3 バケット 1 つと、IAM ロール 2 つ（Snowflake の外部ボリューム用、Databricks のストレージ資格情報用）

## 手順 1. Snowflake の外部ボリュームと Iceberg テーブルの作成

1. IAM ロールを作り、バケットの `iceberg/` 接頭辞に対する読み書きを許可します。
2. 外部ボリュームを作ります。

   ```sql
   CREATE EXTERNAL VOLUME ice_ev STORAGE_LOCATIONS = ((
     NAME = 's3-tokyo' STORAGE_PROVIDER = 'S3'
     STORAGE_BASE_URL = 's3://<bucket>/iceberg/'
     STORAGE_AWS_ROLE_ARN = 'arn:aws:iam::<account>:role/<snowflake-role>'))
     ALLOW_WRITES = TRUE;
   DESC EXTERNAL VOLUME ice_ev;   -- STORAGE_AWS_IAM_USER_ARN と STORAGE_AWS_EXTERNAL_ID を控える
   ```

3. IAM ロールの信頼ポリシーを、控えた IAM ユーザーと外部 ID で書き換え、`SELECT SYSTEM$VERIFY_EXTERNAL_VOLUME('ice_ev');` が `"success":true` を返すことを確かめます。
4. `CATALOG = 'SNOWFLAKE'` で Iceberg テーブルを作り、データを入れます（SQL は記録の「1.」にあります）。

Snowsight の Catalog explorer で、テーブルの Object type が「Iceberg table」と表示されます。

![Snowsight の Catalog explorer で CUSTOMERS_ICE を開き、右のパネルの Object type が Iceberg table、行数が 6 と表示されている](../../../../docs/images/iceberg-federation/sf-iceberg-table-overview.png)

図 1: Snowsight で見た Iceberg テーブル。右のパネルの Object type と Rows で、Iceberg テーブルとして作られたことと行数を確かめます。

## 手順 2. ポリシーの付与と Snowflake の中での確認

マスキングポリシーと行アクセスポリシーを `CUSTOMERS_ICE` に付け、読み取り用のロールで SELECT します。読み取り用のロールには、データベースとスキーマの USAGE、テーブルの SELECT、外部ボリュームの USAGE を付けます。

```text
ICE_READER で SELECT customer_id, region, email FROM ICE_DB.LAKE.customers_ice
| CUSTOMER_ID | REGION | EMAIL        |
| 1           | tokyo  | ***MASKED*** |
| 2           | tokyo  | ***MASKED*** |
| 6           | tokyo  | ***MASKED*** |
```

この結果が、手順 5 で比べる基準です。

## 手順 3. Databricks のストレージ資格情報と外部ロケーションの作成

1. ストレージ資格情報を作ります（`databricks storage-credentials create`、または Catalog Explorer の External data > Credentials）。応答の `unity_catalog_iam_arn` と `external_id` を控え、IAM ロールの信頼ポリシーに、この 2 つとロール自身の ARN（自分を引き受ける設定）を書きます。
2. 外部ロケーションを 2 つ作ります。
   - テーブルの場所: `s3://<bucket>/iceberg/`（読み取り専用でよい）
   - 外部カタログの保存先: `s3://<bucket>/dbx-meta/`（Databricks がメタデータを書くので、書き込みを許可する）

## 手順 4. Snowflake への接続と外部カタログの作成

1. Snowflake の読み取り用ユーザーに、暗号化していない鍵ペアを登録します。Databricks のドキュメントは、Snowflake JDBC が暗号化した秘密鍵に対応しないと書いています。鍵は、先頭と末尾の行を除き、改行を取って 1 行にします。
2. 接続を作ります。種類は Snowflake、認証は PEM の秘密鍵、ロールは読み取り用のロールです。

![Databricks の Catalog Explorer の Connections で、種類が Snowflake の接続を開き、Snowflake role が ICE_READER、Snowflake warehouse が ICE_WH と表示されている](../../../../docs/images/iceberg-federation/dbx-snowflake-connection.png)

図 2: Databricks の接続の画面。Snowflake role と Snowflake warehouse を確かめます。秘密鍵そのものは表示されず、有効期限だけが出ます。

3. 外部カタログを作ります。`authorized_paths` はテーブルの場所、`storage_root` は外部カタログの保存先です。

   ```sql
   CREATE FOREIGN CATALOG fsxn_sf_ice_cat USING CONNECTION fsxn_sf_ice
     OPTIONS (database 'ICE_DB',
              authorized_paths 's3://<bucket>/iceberg/',
              storage_root 's3://<bucket>/dbx-meta/');
   REFRESH FOREIGN CATALOG fsxn_sf_ice_cat;
   ```

   作った直後はテーブルが出ないことがあります。この検証では `REFRESH FOREIGN CATALOG`（81 秒）の後に出ました。

## 手順 5. Databricks からの読み取りとポリシーの扱いの比較

1. `SELECT * FROM fsxn_sf_ice_cat.lake.orders_ice` を実行し、Snowflake と同じ値が返ることを確かめます。
2. Catalog Explorer でテーブルを開き、Type が Foreign、Data source が Iceberg であることを確かめます。Iceberg と表示されていれば、Databricks はストレージのファイルを直接読んでいます。Snowflake と表示される場合は、JDBC で Snowflake へ問い合わせています。
3. `SELECT customer_id, region, email FROM fsxn_sf_ice_cat.lake.customers_ice` を実行します。この検証では、6 行がマスクなしで返りました。Snowflake のポリシーは、Databricks がファイルを直接読む経路では評価されません。
4. Snowflake の `QUERY_HISTORY_BY_USER` で、接続のユーザーの履歴を読みます。メタデータの取得（`SYSTEM$GET_ICEBERG_TABLE_INFORMATION`）だけで、データの SELECT がないことを確かめます。
5. Unity Catalog の行フィルターと列マスクを、外部カタログのテーブルに付けます（SQL は記録の「2.」にあります）。

![Databricks の Catalog Explorer で外部カタログの customers_ice を開き、Columns の EMAIL に Column mask が表示され、About this table の Type が Foreign、Data source が Iceberg と表示されている](../../../../docs/images/iceberg-federation/dbx-federated-table-overview.png)

図 3: 外部カタログのテーブルの Overview。EMAIL の列に Column mask、下の About this table に Type（Foreign）と Data source（Iceberg）が出ます。

![Databricks の Catalog Explorer の Sample Data で、customers_ice の 3 行が表示され、REGION はすべて tokyo、EMAIL はすべて ***MASKED*** になっている](../../../../docs/images/iceberg-federation/dbx-federated-table-filtered.png)

図 4: 行フィルターと列マスクを付けた後の Sample Data。手順 2 の Snowflake の結果と同じ 3 行になります。

6. Snowflake のポリシーを Snowflake の側で評価させたい場合は、ポリシー付きのテーブルを元にしたビューを Snowflake に作り、接続のロールに SELECT を付けます。`REFRESH FOREIGN SCHEMA` の後、Databricks からビューを読むと、クエリは JDBC で Snowflake へ渡り、手順 2 と同じ 3 行が返ります。`DESCRIBE TABLE EXTENDED` の Provider は `snowflake` になります。

Catalog Explorer の Policies タブには、テーブルに直接付けた行フィルターは出ませんでした（ABAC のポリシーだけが一覧されます）。行フィルターの有無は、`DESCRIBE TABLE EXTENDED` か Sample Data の結果で確かめます。

## 後始末

作った順と逆に削除し、削除のあとで読み戻して消えたことを確かめます。

1. Databricks: 外部カタログ、行フィルターと列マスク用の関数とスキーマ、接続、外部ロケーション 2 つ、ストレージ資格情報
2. Snowflake: データベース（Iceberg テーブルとポリシーを含む）、外部ボリューム、ユーザー、ロール、ウェアハウス、リソースモニター
3. AWS: バケットの中身（Databricks の `dbx-meta/` を含む）、バケット、IAM ロール 2 つ
