🌐 [English](../en/cortex-search-and-readiness-notes.md) | **日本語**

# FSx for ONTAP S3 Access Points を使う Snowflake の Cortex Search、ML の境界、PoC の質問

このページは、記事 [Snowflake and FSx for ONTAP S3 Access Points](https://dev.to/aws-builders/snowflake-and-fsx-for-ontap-s3-access-points-from-access-denied-to-working-external-tables-9k8) を短くしたときに本文から外した内容の置き場です。対象は、Amazon FSx for NetApp ONTAP のデータを S3 Access Points 経由で Snowflake から読む場合です。設計上の指針であり、法務・コンプライアンス・規制上の判断ではありません。Snowflake と他のプラットフォームの比較も含みません。

Snowflake は、FSx for ONTAP S3 Access Points を検証済みの External Stage 向けストレージとして挙げていません。以下の挙動は [`verification-pack/snowflake/`](../../../../verification-pack/snowflake/) に記録した環境（2026-05 〜 2026-08、東京リージョン）で観測したもので、このページの作成時（2026-12-23）に再実行はしていません。

## COPY INTO で読み込んだデータに対する Cortex Search

Cortex Search サービスはソースクエリが内部テーブルを読む必要があるため、External Stage のデータは先に `COPY INTO` で読み込みます。この要件は [内部テーブル取り込みガイド](internal-table-ingestion-guide.md) の機能マトリクスにも記録しています。実行した手順は次のとおりです。

```sql
-- 1. External Stage（AWS_ACCESS_POINT_ARN 付き）から内部テーブルへ読み込む
COPY INTO sensor_documents FROM @fsxn_stage_with_arn/sensor-data/
  FILE_FORMAT = (TYPE = PARQUET);

-- 2. 読み込んだテーブルに Cortex Search サービスを作成する
CREATE OR REPLACE CORTEX SEARCH SERVICE sensor_search_service
  ON text_column
  WAREHOUSE = COMPUTE_WH
  TARGET_LAG = '1 hour'
  AS (SELECT * FROM sensor_documents);

-- 3. 検索する
SELECT PARSE_JSON(
  SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
    'sensor_search_service',
    '{"query": "high temperature anomaly", "columns": ["text_column"], "limit": 5}'
  )
);
```

- **データセットと結果**: アクセスポイントから読み込んだ IoT センサー値 1,000 行。クエリは 198 ms で結果を返しました。公開時（2026-05）の 1 回の観測で、実行記録は残っていません。このデータセットの規模の目安であり、サービスレベルの数値ではありません
- **構文の出典**: `CREATE CORTEX SEARCH SERVICE` の形は [Snowflake のリファレンス](https://docs.snowflake.com/en/sql-reference/sql/create-cortex-search) に従っています。同ページは `ON`、`WAREHOUSE`、`TARGET_LAG`、`AS <query>` を挙げています。サービスを作成するロールには、`SNOWFLAKE.CORTEX_USER` または `SNOWFLAKE.CORTEX_EMBED_USER` データベースロールを含め、同ページが挙げる権限が必要です。オプションは追加されていくので、最新の一覧は同ページで確認してください
- **データの置き場所の変化**: `COPY INTO` の後、読み込んだコピーは Snowflake に保存され、ONTAP のスナップショット、FlexClone、ファイル権限の外に出ます。コピーを誰が承認したか、どのプレフィックスを読み込んだかを記録してください
- **未測定**: 1,000 行を超える規模での挙動と、お使いのエディションとリージョンで機能のリリース状態が要件を満たすか。現在の提供状況は [Cortex Search の概要](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-search/cortex-search-overview) で確認してください

## External Stage から読んだデータを使う場合の ML の境界

External Table や `COPY INTO` で読んでも、それだけでは後段の ML や GenAI のワークフローがガバナンスの下に入りません。そのデータを ML や GenAI に使うときは、次を行います。

- 派生データセットは、ガバナンスされた Snowflake テーブルに登録する
- 学習データのリネージを、Snowflake 内で取得するか外部のトラッカーで管理するかを記録する
- 元のパス（ステージ名、アクセスポイントのエイリアス、プレフィックス、時刻）を記録する
- Snowpark ML のワークロードには、必要なロール権限だけを与える
- Cortex 関数を使うときは、入力データの機密度が関数とリージョンに適しているかを確認する

## Snowflake PoC の事前確認の質問

1. ワークロードは読み取り専用の分析か、書き戻しがあるか
2. Snowflake のタグ、Row Access Policy、マスキングが必要か
3. リアルタイムのファイル検知（Snowpipe）が必要か、定期的な REFRESH で足りるか
4. ファイルは構造化（Parquet、CSV、JSON）か、非構造化（画像、文書）か
5. 規制対象のデータ（例: PHI、PII、金融）か。該当するなら、署名付き URL のガバナンスを確認する（[互換性マトリクス](../../../../docs/ja/compatibility-matrix.md) の Q2 を参照）
6. Iceberg テーブル形式が必要か。アクセスポイント経由の書き込みには制限があり、AWS の互換性ページは条件付き書き込みを未対応としている（2026-12-23 に確認）
7. 想定のファイル数と平均サイズはいくらか。`LIST` と `REFRESH` の時間に影響するが、ここでは測定していない
8. Snowflake アカウントはファイルシステムと同じ AWS リージョンか。S3 Access Points は同一リージョンで使う（[Discovery Questions](../../../../poc-templates/templates/ja/discovery-questions.md) の質問 17 を参照）

## 直接アクセス PoC を止める条件

次のいずれかに当てはまる場合は、PoC を止めて別の経路（内部テーブルへの `COPY INTO`、標準 S3 へのステージングなど）を選びます。

- `AWS_ACCESS_POINT_ARN` を設定し、IAM、アクセスポイント、ファイルシステムの権限が正しいと確認した後も、ステージへの `SELECT` が AccessDenied になる
- ワークロードが Iceberg テーブルへの書き込みを必要とする（AWS の互換性ページによると、アクセスポイント経由の条件付き書き込みは未対応。2026-12-23 に確認）
- データの所有者がアクセス経路を承認しない
- `ReadTimeout` が発生する。先に SVM の DNS と Active Directory の設定を確認する（[S3 Access Points のネットワーク](../../../../docs/ja/fsx-ontap-s3ap-networking.md) を参照）
