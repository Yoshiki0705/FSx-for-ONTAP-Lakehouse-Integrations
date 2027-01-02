# 作成したリソース（2027-01-03）

識別子は伏せている。削除は、作成と逆の順に行い、削除のあとで読み戻して確かめる。

| 場所 | 種類 | 名前 | 用途 | 削除の状態 |
|---|---|---|---|---|
| AWS（ap-northeast-1） | S3 汎用バケット | `fsxn-iceberg-fed-<suffix>` | Iceberg テーブルの保存先と、Databricks の外部カタログの保存先 | 削除済み（2027-01-03） |
| AWS | IAM ロール | `fsxn-iceberg-fed-snowflake` | Snowflake の外部ボリューム | 削除済み（2027-01-03） |
| AWS | IAM ロール | `fsxn-iceberg-fed-databricks` | Databricks のストレージ資格情報 | 削除済み（2027-01-03） |
| Snowflake | リソースモニター、ウェアハウス | `ICE_RM`、`ICE_WH` | X-Small、クレジットの上限 5 | 削除済み（2027-01-03） |
| Snowflake | ロール、ユーザー | `ICE_ADMIN`、`ICE_READER`、`FSXN_ICEBERG`、`FSXN_ICE_READER` | 作成用と読み取り用。鍵ペア認証 | 削除済み（2027-01-03） |
| Snowflake | 外部ボリューム、データベース | `ICE_EV`、`ICE_DB`（Iceberg テーブル 2 つ、ポリシー 2 つ） | 検証の対象 | 削除済み（2027-01-03） |
| Databricks | ストレージ資格情報、外部ロケーション | `fsxn_ice_fed_cred`、`fsxn_ice_data`、`fsxn_ice_meta` | バケットへのアクセス | 削除済み（2027-01-03） |
| Databricks | 接続、外部カタログ | `fsxn_sf_ice`、`fsxn_sf_ice_cat` | Snowflake へのフェデレーション | 削除済み（2027-01-03） |
| Snowflake | ビュー | `CUSTOMERS_V` | JDBC 経由の読み取りの確認 | 削除済み（2027-01-03、データベースと一緒に） |
| Databricks | スキーマと関数 | `workspace.fsxn_ice_gov`（`tokyo_only`、`mask_email`） | 行フィルターと列マスク | 削除済み（2027-01-03） |
| 作業端末 | 鍵ペア、キーチェーンの項目、CLI の設定、Spark の依存ライブラリのキャッシュ | 鍵 2 組 | 認証と Spark の実行 | 削除済み（2027-01-03） |

読み戻しの結果: Databricks の外部カタログと接続は `does not exist`、外部ロケーションとストレージ資格情報は一覧に 0 件。Snowflake のロール、ウェアハウス、リソースモニター、ユーザーは `SHOW ... LIKE` で 0 件（対照の `SHOW ROLES LIKE 'ACCOUNTADMIN'` は 1 件）、鍵ペアのログインは `390144 JWT token is invalid`。S3 のバケットは `head-bucket` で 404、IAM ロール 2 つは `NoSuchEntity`。キーチェーンの項目は `find-generic-password` で見つからない（終了コード 44）。
