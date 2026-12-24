# DuckDB 統合

🌐 [English](../../README.md) | **日本語**

> **検証ステータス: ✅ 機能検証済み (2026-05-23)**
>
> DuckDB 1.4.4 + httpfs で FSx for ONTAP S3 AP（internet-origin）上のローカル検証完了。
> - 読み取り: 10K 行 628ms、5M 行 779ms
> - 集計: GROUP BY 1.2s、Window 関数 1.0s
> - 書き戻し: COPY TO Parquet 304ms

## 概要

DuckDB を使用した FSx for ONTAP データの軽量インプロセス分析。サーバー不要。
Lambda にデプロイしてサーバーレス従量課金クエリ、またはローカル/EC2 で実行可能。

## アーキテクチャ

```
Lambda (arm64, Python 3.12)          ローカル / EC2
    │                                    │
    └── DuckDB (インプロセス)              └── DuckDB (インプロセス)
            │                                    │
            └── httpfs 拡張                       └── httpfs 拡張
                    │                                    │
                    └── S3 AP ──→ FSx for ONTAP          └── S3 AP ──→ FSx for ONTAP
```

## 主な特徴

- **インフラ不要**: DuckDB はインプロセスで動作（データベースサーバー不要）
- **Lambda デプロイ**: サーバーレス、従量課金、arm64 Graviton
- **Parquet プッシュダウン**: 述語・射影プッシュダウンで最小限のデータ転送
- **書き戻し**: 結果を FSx for ONTAP に Parquet/CSV で書き込み
- **サブ秒クエリ**: ウォーム Lambda で 200-500ms

## 非構造化データ対応

| フォーマット | 対応 | アクセス方法 | ユースケース |
|------------|:---:|------------|------------|
| 画像 (JPEG, PNG, TIFF) | ⚠️ | httpfs バイナリ読み取り（Lambda） | メタデータ抽出、ファイル一覧 |
| 動画 (MP4, MOV) | ⚠️ | httpfs バイナリ読み取り（Lambda） | ファイルカタログ、サイズ追跡 |
| ドキュメント (PDF, DOCX) | ⚠️ | httpfs バイナリ読み取り（Lambda） | ファイル一覧、パイプライントリガー |
| 音声 (WAV, MP3) | ⚠️ | httpfs バイナリ読み取り（Lambda） | ファイルカタログ、メタデータクエリ |
| バイナリ / アーカイブ | ⚠️ | httpfs バイナリ読み取り（Lambda） | ダウンロード、カスタム処理 |

DuckDB は構造化データ（Parquet, CSV, JSON）のクエリエンジンですが、httpfs 経由でバイナリファイルの読み取りが可能です。ビルトインのファイルカタログや非構造化データ処理機能はありません。

**非構造化データワークフローのパターン:**
1. **ファイルカタログクエリ** — S3 AP 上のファイル一覧をメタデータテーブルとしてクエリ
2. **メタデータ抽出** — Parquet メタデータ（行数、スキーマ）を DuckDB で高速に取得
3. **パイプライン連携** — DuckDB でファイルパスを抽出し、Lambda/Bedrock で非構造化処理

```sql
-- S3 AP 上のファイル一覧をクエリ（glob パターン）
SELECT filename, size
FROM glob('s3://<ap-alias>/documents/*.pdf');

-- メタデータテーブルから処理対象を抽出
SELECT file_path, file_size, last_modified
FROM file_catalog
WHERE file_type = 'image/jpeg' AND processed = false;
```

**FSx for ONTAP 上の非構造化データの推奨代替手段:**
- **AWS Lambda** でサーバーレスファイル処理（[AWS チュートリアル](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/tutorial-process-files-with-lambda.html)）
- **Amazon Bedrock** でドキュメント RAG（[AWS チュートリアル](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/tutorial-build-rag-with-bedrock.html)）
- **Snowflake**（Directory Table + GET_PRESIGNED_URL）でファイルカタログとセキュア URL 生成

## re:Invent 2026 以降の AWS 上の DuckDB
2026-12-01 の発表です（[DuckDB ブログ](https://duckdb.org/2026/12/01/duckdb-scales.html)、[AWS の記事](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4)）。Amazon Athena powered by DuckDB と、DuckDB 向けの Athena 拡張・Redshift 拡張はプレビューで、一般提供は 2027 年の予定です。Amazon EMR と Amazon Redshift のネイティブな DuckDB は、近日提供と発表されています。

2026-12-24 に `ap-northeast-1` で 1 回実行した結果です（144 KB の Parquet 1 ファイル、使い捨てのボリュームと Internet-origin のアクセスポイント、DuckDB 2.0.1）。詳細は[証跡](../../../../verification-pack/athena-duckdb/evidence/2026-12-24/evidence-record.yaml)にあります。

| 経路 | FSx for ONTAP の S3 Access Points に対して実行したもの | 結果 |
|---|---|---|
| DuckDB 2.0.1、`httpfs`、ローカル | `read_parquet`、`glob`、`COPY ... TO` | 通常の S3 バケットと同じ行 |
| Athena の DuckDB エンジン | Glue テーブルへの `SELECT`、`CREATE TABLE AS`、`INSERT INTO`、`COPY ... TO`、Iceberg の `CREATE`/`INSERT`/`UPDATE`/`DELETE` | 成功。書いたデータを Athena エンジンバージョン 3 が読めた |
| DuckDB 2.0.1 + Athena 拡張 | DuckDB ワークグループへの `ATTACH`、`SELECT`、`ATHENA_QUERY()`、`INSERT INTO` | 成功 |

経路の選び方です。

| 目的 | 使うもの | 制約 |
|---|---|---|
| インフラなし、クエリ単位の課金、アクセスポイント上の Glue テーブル | Athena の DuckDB エンジン | プレビュー。スキャン量 1 TB あたり 5 USD ではなく DPU 時間で課金（2026-12-24 時点の東京の料金表: 0.35 USD）。Delta Lake、Hudi、ORC、パーティションプロジェクション、Lake Formation 管理のロケーションは読めない（AWS ドキュメント） |
| ノートブックやノート PC から DuckDB SQL を使い、処理は Athena で行う | DuckDB + Athena 拡張 | DuckDB ワークグループが必要。Athena のテーブルとローカルのファイルを直接 JOIN すると、表全体を先に読む |
| データの読み取り先で動く関数 | Lambda 上の DuckDB（この統合） | このディレクトリのレイヤーは DuckDB 1.1.3 のまま。Python 3.12 の arm64 向け DuckDB 2.0.1 の wheel は PyPI にあるが、Lambda では実行していない |

今回は実行していないもの: DuckDB Scales（Athena のみ、プレビュー）、Redshift 拡張、DuckDB エンジンでの VPC-origin アクセスポイント。

## クイックスタート

```bash
# ローカルクエリ
pip install duckdb boto3
python notebooks/01_local_queries.py --ap-alias <your-ap-alias>

# Lambda デプロイ
./lambda/build_layer.sh
./deploy.sh
python scripts/validate_connectivity.py
```
