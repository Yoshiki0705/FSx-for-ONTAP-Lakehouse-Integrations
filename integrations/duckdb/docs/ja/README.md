# DuckDB 統合

🌐 [English](../../README.md) | **日本語**

> **次に読むもの:** [DuckDB の設計と運用](../../../../docs/ja/duckdb-design-and-operations.md)は、経路の選択、NFS/SMB クライアントとのサイズ見積もり、アイデンティティ、テーブルのメンテナンス、費用の制御、対応手順を扱います。このページは、実行した内容の記録です。

## 概要

DuckDB を使用した FSx for ONTAP データの軽量インプロセス分析。サーバー不要。
Lambda にデプロイしてサーバーレス従量課金クエリ、またはローカル/EC2 で実行可能。

## DuckDB とは

DuckDB は、プロセス内で動く SQL の OLAP データベースです（「分析用の SQLite」）。アプリケーション（Python、Node.js、Java など）の中で動き、インフラは要りません。管理するデータベースサーバーも、用意するクラスターもありません。

![DuckDB のホームページ](../../../../docs/images/duckdb-homepage.png)
*DuckDB: プロセス内で動く SQL の OLAP データベース管理システム（[duckdb.org](https://duckdb.org)）*

**主な性質:**
- **インプロセス**: Lambda、ノート PC、任意の計算環境の中で動き、別のデータベースサーバーは不要
- **列指向**: 分析クエリ（集計、スキャン、JOIN）に最適化
- **Parquet**: DuckDB は HTTP の Range リクエストによる部分読み取りを文書化している。ここで読んだバイト数は測っていない
- **ロード不要**: ファイルがある場所のままクエリする。ただしバイトは、DuckDB を動かすプロセスまでネットワークを通る

![DuckDB Web Shell](../../../../docs/images/duckdb-web-shell.png)
*DuckDB Web Shell: [shell.duckdb.org](https://shell.duckdb.org) でブラウザから SQL を試せます*

**FSx for ONTAP で DuckDB を使う理由:**
- 分析用のインフラを用意せずに、FSx for ONTAP の S3 Access Points 上の Parquet/CSV/JSON をクエリできる
- Lambda に載せれば、呼び出し単位の課金のサーバーレス分析になる（待機中は関数の料金なし）
- 呼び出し元の IAM 認証情報をそのまま使い、アクセスはアクセスポイントポリシーとファイルシステムユーザーが決める（[設計と運用](../../../../docs/ja/duckdb-design-and-operations.md#アイデンティティとネットワーク)）
- 測定は小さなデータだけ（[検証ステータス](#検証ステータス)を参照）

![Why DuckDB](../../../../docs/images/duckdb-why-duckdb.png)
*DuckDB の設計思想: シンプル、ポータブル、高速（[duckdb.org/why_duckdb](https://duckdb.org/why_duckdb)）*

## アーキテクチャ

```
Lambda (arm64, Python 3.12)          ローカル / EC2
    │                                    │
    └── DuckDB (インプロセス)              └── DuckDB (インプロセス)
            │                                    │
            └── httpfs 拡張                       └── httpfs 拡張
                    │                                    │
                    └── S3 Access Points ──→ FSx for ONTAP   └── S3 Access Points ──→ FSx for ONTAP
```

`template.yaml` は関数を VPC に接続する構成です。下に記録した Lambda の実行は、関数を VPC の外に置き、Internet-origin のアクセスポイントを使いました。

## 主な特徴

- **インフラ不要**: DuckDB はインプロセスで動作（データベースサーバー不要）
- **Lambda デプロイ**: サーバーレス、従量課金、arm64 Graviton
- **Parquet プッシュダウン**: DuckDB は Parquet の述語・射影プッシュダウンを文書化している。アクセスポイント経由で読んだバイト数は、ここでは測っていない（`notebooks/02_pushdown_verification.py` はあるが、結果は記録していない）
- **書き戻し**: 結果を FSx for ONTAP に Parquet/CSV で書き込み
- **ウォームのクエリ時間**: Lambda で 144 KB の Parquet 1 ファイルに 50-168 ms（1,024 MB、単発の実行、2026-12-24）

## 検証ステータス

| 実行 | 日付 | DuckDB | 実行場所 | データ | 実行した内容 |
|---|---|---|---|---|---|
| ローカル | 2026-05-23 | 1.4.4 + `httpfs` | macOS のノート PC からインターネット経由、Internet-origin のアクセスポイント、UNIX `root` | Parquet、10,000 行と 5,000,000 行、7 列 | 読み取り、`GROUP BY`、ウィンドウ関数、`COPY ... TO` |
| Lambda とローカル | 2026-12-24 | 2.0.1 | [Lambda 上での検証結果](#lambda-上での-duckdb-201-の検証結果)を参照 | 144,340 バイトの Parquet 1 ファイル | 読み取り、集計、書き戻し、Athena の経路 |

2026-05-23 の時間（単発の実行。ファイルサイズと繰り返し回数は記録なし）: `COUNT(*)` は 10,000 行で 628 ms、5,000,000 行で 779 ms。`GROUP BY` は 1,233 ms、ウィンドウ関数は 1,007 ms、`COPY ... TO` の Parquet は 304 ms。Parquet の `COUNT(*)` はファイルのメタデータから答えられることがあるため、5,000,000 行の値はスキャン速度を示しません。証跡: [`duckdb-local/evidence/2026-05-23`](../../../../verification-pack/duckdb-local/evidence/2026-05-23/evidence-record.yaml)。DuckDB 2.0.1 の実行は 2026-12-24 のもので、古いバージョン番号は最初の実行にだけ当てはまります。

**S3 呼び出し。** DuckDB の `httpfs` 拡張がアクセスポイントのエイリアスに発行する呼び出しです。中央の 2 列は文書の記述で、最後の列がこれらの実行で分かったことです。リクエストログは取得していないため、呼び出し自体は観測していません。

| DuckDB の操作 | S3 の呼び出し（[DuckDB ドキュメント](https://duckdb.org/docs/2.0/core_extensions/httpfs/s3api.html)、2026-12-25 に確認） | FSx for ONTAP のアクセスポイント（[AWS ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)、2026-12-25 に確認） | ここでの実行（2026-12-24） |
|---|---|---|---|
| `read_parquet`、CSV の読み取り | HTTP の Range リクエストを付けた `GET`。DuckDB のトラブルシューティングのヒントが HTTP `HEAD` のエラーに触れているため、`HEAD` も発行する | `GetObject`、`HeadObject` はサポート | 読み取りは成功 |
| `glob()`、ワイルドカードのパス | `ListObjectsV2` | サポート | `glob` は成功 |
| `COPY ... TO` | マルチパートアップロード（`CreateMultipartUpload`、`UploadPart`、`CompleteMultipartUpload`）と、書き込み先の存在確認（ドキュメントは呼び出しを名指ししていない） | サポート。アップロードは 50 GiB まで | 書き込みと読み戻しは成功 |

AWS は、条件付き書き込み、オブジェクトのバージョニング、Object Lock、オブジェクトのライフサイクルを、これらのアクセスポイントで未サポートと記載しています。これらに依存する DuckDB の機能は使えません。

## Lambda 上での DuckDB 2.0.1 の検証結果

2026-12-24 に ap-northeast-1 で実行。DuckDB 2.0.1 のレイヤーを付けた Lambda（python3.12、arm64、1024 MB、**VPC の外**）から、使い捨てボリュームを internet-origin のアクセスポイント（FSx for ONTAP S3 Access Points、UNIX ユーザー `root`。使い捨てボリュームだけの選択で、大切なデータには使わない。[アイデンティティとネットワーク](../../../../docs/ja/duckdb-design-and-operations.md#アイデンティティとネットワーク)を参照）経由で読み書きしました。`lambda/handler.py` は変更せずに使用しています。同じクエリを通常の S3 バケット（対照）でも実行しました。データは Snappy 圧縮の Parquet ファイル 1 つ（10,000 行、144,340 バイト）です。時間はすべてこのファイルに対する単発の実行で、本番規模の数値ではありません。

| 項目 | 結果 |
|---|---|
| Lambda 内の `SELECT version()` | `v2.0.1` |
| GROUP BY 集計（`flag = true` の地域別 `COUNT`、`SUM`） | アクセスポイントでも対照バケットでも、元データから計算した基準値と同じ 3 行 |
| コールドスタート、S3 Access Points（3 回） | Duration 1,523 / 1,530 / 1,647 ms。うち `INSTALL httpfs` を含む接続の初期化が 1,172-1,256 ms。Init Duration は 389-477 ms |
| コールドスタート、対照バケット（2 回） | Duration 1,339 / 1,273 ms。接続の初期化 1,158-1,215 ms |
| ウォームのクエリ、S3 Access Points（3 回） | 168、51、50 ms |
| ウォームのクエリ、対照バケット（3 回） | 53、18、16 ms |
| 書き戻し `COPY ... TO 's3://<alias>/out/flagged.parquet'`（5,000 行） | 113 ms。読み戻して 5,000 行、`SUM(amount)` 2,495,000、オブジェクトは 56,624 バイト |
| 最大メモリ使用量（設定 1024 MB） | 185 MB |
| 実行時の `INSTALL httpfs` | 成功。`duckdb_extensions()` のパスは `/tmp/.duckdb/extensions/v2.0.1/linux_arm64/httpfs.duckdb_extension`。拡張はコールドスタートのたびにダウンロードされるため、関数にはインターネットへの外向き通信が必要 |

**レイヤー。** `lambda/build_layer.sh` の既定を DuckDB 2.0.1 にしました。Docker がない場合は、ビルド済みの `manylinux_2_28_aarch64` cp312 wheel（22 MB）をダウンロードして `python/` に展開します。この経路を実行しました。Docker の経路は、この検証では実行していません。

**DuckDB 1.1.3（従来の既定）。** 1.1.3 の aarch64 wheel をレイヤーにすると、`INSTALL httpfs` が `v1.1.3/linux_arm64_gcc4/httpfs.duckdb_extension.gz` に対して HTTP 404 を返しました（2026-12-24 に 2 回中 2 回）。クエリは実行されていません。テスト済みのバージョンは DuckDB 2.0.1 で、このディレクトリのレイヤーの既定も 2.0.1 です。<!-- spoke-checked: aws-service (sibling repositories hold nothing on DuckDB httpfs; this concerns the DuckDB extension repository, not an AWS service) -->

**未実施の確認。**

- VPC に接続した Lambda（NAT Gateway 経由、または VPC スコープのアクセスポイント）。`template.yaml` は引き続き VPC にデプロイする構成で、今回はデプロイしていません。
- 実行時のダウンロードを避けるため、httpfs 拡張をレイヤーに同梱する構成。
- 144 KB より大きいファイル、同時実行、CloudTrail データイベント。
- `build_layer.sh` の Docker の経路。
- キャッシュした接続での認証情報の期限切れ（[設計と運用](../../../../docs/ja/duckdb-design-and-operations.md#lambda-の運用)を参照）。

証跡: [`verification-pack/duckdb-local/evidence/2026-12-24/evidence-record.yaml`](../../../../verification-pack/duckdb-local/evidence/2026-12-24/evidence-record.yaml)

## re:Invent 2026 以降の AWS 上の DuckDB

2026-12-01 の発表です（[DuckDB ブログ](https://duckdb.org/2026/12/01/duckdb-scales.html)、[AWS の記事](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4)）。Amazon Athena powered by DuckDB と、DuckDB 向けの Athena 拡張・Redshift 拡張はプレビューで、一般提供は 2027 年の予定です。Amazon EMR と Amazon Redshift のネイティブな DuckDB は、近日提供と発表されています。

2026-12-24 に `ap-northeast-1` で 1 回実行した結果です（144 KB の Parquet 1 ファイル、使い捨てのボリュームと Internet-origin のアクセスポイント、DuckDB 2.0.1）。詳細は[証跡](../../../../verification-pack/athena-duckdb/evidence/2026-12-24/evidence-record.yaml)にあります。

| 経路 | FSx for ONTAP の S3 Access Points に対して実行したもの | 結果 |
|---|---|---|
| DuckDB 2.0.1、`httpfs`、ローカル | `read_parquet`、`glob`、`COPY ... TO` | 通常の S3 バケットと同じ行 |
| Athena の DuckDB エンジン | Glue テーブルへの `SELECT`、`CREATE TABLE AS`、`INSERT INTO`、`COPY ... TO`、Iceberg の `CREATE`/`INSERT`/`UPDATE`/`DELETE` | 成功。書いたデータを Athena エンジンバージョン 3 が読めた |
| DuckDB 2.0.1 + Athena 拡張 | DuckDB ワークグループへの `ATTACH`、`SELECT`、`ATHENA_QUERY()`、`INSERT INTO` | 成功 |

[AWS の発表記事](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4)（2026-12-25 に確認）が公開している Athena 拡張の構文です。2026-12-24 の実行も同じ文を使い、`Region 'ap-northeast-1'` と使い捨ての DuckDB ワークグループを指定しました。

```sql
CREATE EXTENSION REPOSITORY IF NOT EXISTS aws.amazon.com;
INSTALL athena FROM aws.amazon.com;
LOAD athena FROM aws.amazon.com;
INSTALL AND LOAD aws;
ATTACH 'arn:aws:athena' AS ath (TYPE athena, Region '<region>', WorkGroup '<duckdb-workgroup>');
SELECT ... FROM ath.<database>.<table>;
-- 集計を Athena で実行し、その結果だけをローカルのファイルと結合する:
SELECT ... FROM ATHENA_QUERY('ath', '<sql>') AS a JOIN 'local.csv' USING (<key>);
```

この拡張は、DuckDB を動かすマシンの既定の AWS 認証情報チェーンから認証情報を読みます。そのプリンシパルには、Athena のクエリ権限、データの読み取り権限、クエリ結果の保存先への書き込み権限が必要です。クエリは Athena の DuckDB エンジンのクエリとして課金されます。経路ごとの DuckDB のテーブルへの到達方法は、[テーブル形式とメンテナンス](../../../../docs/ja/duckdb-design-and-operations.md#テーブル形式とメンテナンス)にあります。

経路の選び方です。

| 目的 | 使うもの | 制約 |
|---|---|---|
| インフラなし、クエリ単位の課金、アクセスポイント上の Glue テーブル | Athena の DuckDB エンジン | プレビュー。DPU ミリ秒で課金（[Athena の料金ページ](https://aws.amazon.com/athena/pricing/)の例の単価は 1 DPU 時間あたり 0.35 USD、最小 100 ミリ秒。エンジンバージョン 3 はスキャンしたバイト数で課金）。請求額はテーブルのレイアウトで変わります（[コストと制御](../../../../docs/ja/duckdb-design-and-operations.md#コストと制御)を参照）。Delta Lake、Hudi、ORC、パーティションプロジェクション、Lake Formation 管理のロケーションは読めず、`OPTIMIZE` と `VACUUM` はサポートされない（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/duckdb-considerations-limitations.html)） |
| ノートブックやノート PC から DuckDB SQL を使い、処理は Athena で行う | DuckDB + Athena 拡張 | DuckDB ワークグループが必要で、これは上の Athena の DuckDB エンジンなので同じ制約が当てはまる。Athena のテーブルとローカルのファイルを直接 JOIN すると、表全体を先に読む |
| データの読み取り先で動く関数 | Lambda 上の DuckDB（この統合） | このディレクトリのレイヤーの既定は DuckDB 2.0.1 で、2026-12-24 に Lambda で実行した（[Lambda 上での検証結果](#lambda-上での-duckdb-201-の検証結果)）。拡張は実行時にダウンロードされ、関数には外向きのインターネット通信が必要。大きい、または繰り返すスキャンは NFS/SMB クライアントとスループットを分け合う（[ライブのボリュームとコピーの選択](../../../../docs/ja/duckdb-design-and-operations.md#ライブのボリュームとコピーの選択)を参照） |

今回は実行していないもの（理由: 時間と予算。別製品を除く）: DuckDB Scales（Athena のみ、プレビュー。別製品）、Redshift 拡張（別製品）、DuckDB エンジンでの VPC-origin アクセスポイント。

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

`deploy.sh` はレイヤーのビルドに Docker を使います。テスト済みのレイヤーは、Docker なしの `build_layer.sh` で作りました。後片付けは `scripts/cleanup.sh` で行い、レイヤー用のバケットは別に削除します。未実行: Docker の経路と `deploy.sh` そのもの。

## ディレクトリ構成

```
integrations/duckdb/
├── template.yaml                  ← CloudFormation（Lambda + レイヤー + IAM）
├── deploy.sh                      ← デプロイの自動化
├── params.example.json            ← パラメータのひな形
├── lambda/
│   ├── handler.py                 ← Lambda 関数（DuckDB クエリの実行）
│   └── build_layer.sh             ← レイヤーのビルド（Docker、arm64）
├── notebooks/
│   ├── 01_local_queries.py        ← FSx for ONTAP へのローカルの DuckDB クエリ
│   ├── 02_pushdown_verification.py ← 述語プッシュダウンのテスト
│   └── 03_write_back.py           ← FSx for ONTAP への結果の書き込み
├── scripts/
│   ├── validate_connectivity.py   ← 接続の検証
│   └── cleanup.sh                 ← リソースの削除
└── tests/results/                 ← クエリのメトリクスの出力
```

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
