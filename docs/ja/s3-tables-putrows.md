🌐 [English](../en/s3-tables-putrows.md) | **日本語**

# PutRows による Amazon S3 Tables への行の書き込み

Amazon S3 Tables には 2026 年 11 月に `PutRows` API が加わりました。プロデューサーが 1 回の API 呼び出しで行を送ると、S3 Tables が検証し、Parquet ファイルに書いて Apache Iceberg テーブルにコミットします。このページは、Amazon FSx for NetApp ONTAP（FSx for ONTAP）の S3 Access Points 上にあるデータを S3 Tables の Iceberg テーブルへ整える読者が、このリポジトリで使っている PyIceberg の `append` を PutRows で置き換えられるかを知るためのものです。AWS が文書で示している内容と、ap-northeast-1 での 1 回の実行で測った内容を分けて書きます。

## 要約

- **テーブルの置き場所。** PutRows は S3 Tables のテーブルバケットに書きます。Iceberg のテーブルは FSx for ONTAP のボリューム上にはなく、ボリューム上にあるのは元のファイルだけです。ボリュームの Snapshot、FlexClone、SnapMirror はテーブルを対象にしません。
- **PutRows の位置づけ。** `PutRows` は S3 Tables のテーブルに行を追記します。行はリクエスト本文に、改行区切り JSON か Avro オブジェクトコンテナファイルで入れます。行の更新と削除はできません。
- **リージョン。** User Guide の対応リージョンに Asia Pacific (Tokyo) と Asia Pacific (Osaka) があります。ap-northeast-1 での呼び出しは成功しました。
- **測定。** 1 回の実行で、FSx for ONTAP の S3 Access Points 経由で 10,000 行の Parquet ファイルを読み、PutRows の 1 リクエストで書き、Amazon Athena と DuckDB 2.0.1 で読み戻しました。件数、合計、グループ集計は、元ファイルから直接計算した値と一致しました。
- **AWS のページ間で食い違う上限。** API リファレンスは 1 リクエスト 500,000 行、クォータのページは 100,000 行と書いています。この実行では 100,001 行がサービスに拒否されました。
- **対象外。** Avro ペイロード、並行プロデューサー、取り込み中のスキーマ変更、パーティション付きテーブル、SSE-KMS は測っていません。

## このリポジトリのパターンにおける PutRows の位置

このリポジトリの [Iceberg Metadata Catalog](iceberg-metadata-catalog.md) は、FSx for ONTAP の S3 Access Points 上のファイルについてのメタデータを、PyIceberg SDK の `append` で S3 Tables に書いています。ほかの連携は、アクセスポイントから Parquet を読み、Iceberg に整えています。

| 問い | PyIceberg の `append` | `PutRows` |
|---|---|---|
| 書き手に必要なもの | Iceberg カタログのクライアント、Arrow テーブル、プロデューサー側の Iceberg コミット処理 | JSON か Avro の本文を付けた S3 Tables API の 1 回の呼び出し |
| テーブルにコミットする主体 | プロデューサー。並行する書き手はカタログのポインタを競う。競合に負けた追記は新しいバージョンに再適用され、書き換えや削除は、対象のファイルがテーブルに残っている場合だけ再試行される（[Iceberg 仕様](https://iceberg.apache.org/spec/)「Commit Conflict Resolution and Retry」） | S3 Tables。全プロデューサーの行をまとめる |
| ファイルの配置 | プロデューサーが決める。小さなファイルはコンパクションに頼る | S3 Tables が Parquet を書く。目標ファイルサイズはここでは引用していない |
| 行の更新と削除 | Iceberg エンジンで可能 | 不可。Iceberg エンジンを使う |
| リトライの重複排除 | プロデューサー次第 | なし。配信は at-least-once |

このページはどちらを選ぶべきかを断定しません。PutRows は、小さなバッチを頻繁に送り、ファイル配置とコミットを S3 Tables に任せたいプロデューサーに向きます。`append` は、完全なテーブルをすでに持ち、ほかの Iceberg 操作とトランザクションを組みたいバッチジョブに向きます。S3 Access Points のファイルを整える処理は、どちらでも組めます。

## 文書化されている動作

この節の内容はすべて、[出典](#出典)に挙げた AWS のページを 2026-12-24 に全文読んで確認したものです。

- `PutRows` は、テーブルの `default` チャネルに行を書きます。1 テーブルにつきチャネルは `default` の 1 つだけで、最初の書き込みで AWS が作成します。
- リクエストは `POST /tables/rows` で、`tableArn`、`payloadFormat`（`JSON` か `AVRO`）、ペイロード、ペイロードのチェックサムを渡します。チェックサムは AWS SDK が計算します。レスポンスは `{"acceptedRows": N}` です。
- JSON のペイロードは改行区切り（NDJSON）、UTF-8 で、行の区切りは `\n` のみ、空行と JSON 配列は不可です。Avro のペイロードは、ライタースキーマを含む 1 つのオブジェクトコンテナファイルです。
- リクエストは全体で成功か失敗のどちらかです。受け付ける前に、全行をテーブルの現在の Iceberg スキーマで検証します。
- 配信は at-least-once です。レスポンスが失われたあとのリトライは、行を 2 回書くことがあります。
- 行は「通常 1 分以内、高スループットのワークロードでは最短 10 秒」でクエリできるようになります。
- 同じテーブルには、S3 Tables の Iceberg REST エンドポイント経由でほかのエンジンも書けます。受け付けた行がコミットされるまでの間、AWS はスキーマ変更と、その行のコミットを妨げうるほかのコミットをブロックします。
- テーブルは Iceberg フォーマットバージョン 2 か 3 で、Iceberg のテーブル暗号化は使えません。SSE-S3 と SSE-KMS のテーブルバケットに対応しており、SSE-KMS ではサービスプリンシパル `putrows.s3tables.amazonaws.com` に、キーへの `kms:GenerateDataKey` と `kms:Decrypt` が必要です。
- 権限は `s3tables:GetTableData`、`s3tables:PutTableData`、`s3tables:GetTableMetadataLocation`、`s3tables:UpdateTableMetadataLocation` です。`s3tables:PutRows` というアクションはありません。`s3tables:GetChannel` は `GetChannel` を呼ぶときだけ必要です。
- PutRows の呼び出しは CloudTrail のデータイベントに記録され、有効にしていればサーバーアクセスログにも記録されます。CloudWatch は、PutRows が書く全テーブルの PutRows メトリクスを公開します。

### クォータ

| クォータ | 既定値 | 調整 |
|---|---|---|
| リクエストのペイロードサイズ | 50 MiB（52,428,800 バイト）。圧縮後の本文、展開後の本文、デコード後のデータのそれぞれに適用 | 不可 |
| 1 リクエストの行数 | 100,000（クォータのページ）または 500,000（API リファレンスのページ） | 不可 |
| 1 リクエストのパーティション値の種類 | 1,000 | 不可 |
| テーブルあたりの毎秒リクエスト数 | 1,000 | 不可 |
| テーブルあたりのデータスループット | 10 GB/s | 不可 |
| テーブルのスキーマサイズ | 1 MB | 不可 |

### リージョンと料金

Setting up PutRows のページが挙げるリージョンは次のとおりです。US East (N. Virginia, Ohio)、US West (N. California, Oregon)、Asia Pacific (Hyderabad, Malaysia, Mumbai, Osaka, Seoul, Singapore, Sydney, Tokyo)、Canada (Central)、Europe (Frankfurt, Ireland, London, Paris, Spain, Stockholm)、South America (São Paulo)。2026 年 12 月の What's New は、提供開始後に追加された 9 リージョンを挙げています。

S3 の料金ページは、PutRows が、挿入した非圧縮データに課金し、入力のエンコードとフィールド名には課金しないこと、さらに宛先テーブルのストレージ、オブジェクトモニタリング、メンテナンスの料金も発生することを書いています。PutRows の GB あたりの単価はここには書いていません。利用するリージョンの単価は S3 の料金ページで確認してください。発表にある「最大 80% のコスト削減」は、PutRows と、自前で組んで運用するストリーミング取り込みとの比較であり、このページでは測っていません。

## 測定した実行

### 測定条件

| 項目 | 値 |
|---|---|
| 日付とリージョン | 2026-12-24、ap-northeast-1 |
| 入力 | 10,000 行、Snappy 圧縮の Parquet ファイル（224,994 バイト）。ローカルで生成し、使い捨ての 1 GB・UNIX スタイルの FSx for ONTAP ボリュームに置き、インターネット起点の S3 Access Points（UNIX ユーザー root）経由で読んだ |
| 宛先 | 使い捨てのテーブルバケット内の、7 列（long、マイクロ秒精度の timestamp、string 2 列、double、int、boolean）を持つ Iceberg テーブル 1 つ |
| 書き手 | ワークステーションから boto3 1.45.8。AWS CLI 2.38.3 には `s3tables put-rows` サブコマンドがなかった |
| 読み手 | Amazon Athena エンジン v3、`iceberg` 拡張を入れた DuckDB 2.0.1 |
| 回数 | 実行は 1 回。可視化までの時間は 2 回観測した |

### 書き込みの経路

1. アクセスポイントのエイリアスへの `GetObject` が Parquet ファイルを返し、その SHA-256 はローカルのファイルと一致した。
2. pyarrow で行を NDJSON（1,306,619 バイト）に変換した。timestamp は `YYYY-MM-DDTHH:MM:SS.ffffff` の文字列で書いた。
3. `put_rows` を 1 回呼ぶと、HTTP 200 で `acceptedRows: 10000` が 1.45 秒で返った。`get_channel` は `state: active`、バッファ中の行数 0 を返した。

### 読み戻しと対照

対照は、元ファイルから pyarrow で計算した値で、S3 Tables、Athena、DuckDB のいずれも関与しません。表の各行は、クエリ結果とその計算値の比較です。

| 確認項目 | 元ファイル | Athena | DuckDB 2.0.1 |
|---|---|---|---|
| 行数 | 10,000 | 10,000 | 10,000 |
| `amount` の合計 | 5,006,129.27 | 5,006,129.27 | 5,006,129.27 |
| `count` の合計 | 253,499 | 253,499 | 253,499 |
| `event_time` の最小と最大 | 2026-11-01 00:00:00 と 2026-11-05 06:46:03.000999 | 同じ | 未クエリ |
| `flag` が true の行数（ap-northeast-1、eu-west-1、us-east-1） | 1,655 / 1,660 / 1,609 | 同じ | 同じ |
| その行の `amount` の合計 | 829,675.09 / 823,212.97 / 811,061.28 | 同じ | 同じ |


### 可視化とリトライ

- リクエストの約 15 秒後の DuckDB の読み取りは 0 行でした。約 65 秒後の読み取りは 10,000 行すべてを返しました。
- 2 つ目のテーブルに、5 行を 2 回のリクエストで送りました。どちらも `acceptedRows: 5` を返しました。行は、最初のリクエストの 34.1 秒後（5 秒ごとのポーリング）に初めて見え、テーブルは 10 行を保持していました。PutRows は重複を排除しませんでした。

### 観測した上限とエラー

拒否はすべて HTTP 400 でした。表にエラーコードとメッセージの冒頭を示します。

| リクエスト | 結果 |
|---|---|
| 100,000 行 | 受け付けた |
| 100,001 行 | `BadRequestException`: payload exceeds the maximum of 100000 rows |
| 500,001 行 | `BadRequestException`: payload exceeds the maximum of 100000 rows |
| 約 60 MB のペイロード（600 KB の行を 100 行） | `BadRequestException`: The request body exceeds the maximum allowed size. |
| JSON 配列、行間の空行、CRLF の区切り | `BadRequestException`: the payload is not valid JSON |
| 空のペイロード | `ValidationException`: Member must not be null |
| テーブルの列にないキー | `SchemaValidationException`: the row has a column the table does not define |
| 必須列の欠落 | `SchemaValidationException`: a required column is missing or null |
| double 列に文字列 `"abc"` | `SchemaValidationException`: a value does not match its column's type |
| `timestamp`（タイムゾーンなし）列に `+01:00` オフセット付きの値 | `SchemaValidationException`: a value does not match its column's type |
| `default` 以外の `channelId` | `BadRequestException`: The requested channel is not supported. Use the 'default' channel. |

スキーマエラーのメッセージは行番号（`Row at index 0`）を示しますが、これらの試行では列名は示しませんでした。

## テーブルの読み戻し

### Athena

Athena は、Glue のフェデレーテッドカタログ経由で S3 Tables のテーブルに届きます。アカウントの `s3tablescatalog` が Lake Formation の管理下にある場合、新しいテーブルバケットは、そこでアクセスを付与されたプリンシパルにだけ見えます。テーブルバケットを専用の Glue カタログ（接続 `aws:s3tables`）として登録すると、テストでは Athena から読めました。`Catalog=<そのカタログ>` を指定して Athena を実行します。<!-- spoke-checked: aws-service -->

### DuckDB 2.0.1

```sql
INSTALL aws; INSTALL httpfs; INSTALL iceberg;
LOAD aws; LOAD httpfs; LOAD iceberg;
CREATE SECRET (TYPE s3, PROVIDER credential_chain, CHAIN 'sso;env;config', REGION 'ap-northeast-1');
ATTACH 'arn:aws:s3tables:ap-northeast-1:<account-id>:bucket/<table-bucket>' AS tb
  (TYPE iceberg, ENDPOINT_TYPE s3_tables);
SELECT count(*) FROM tb.<namespace>.<table>;
```

DuckDB 2.0.1 の Python クライアントでは `Relation.fetchone()` がエラーになるため、`fetchall()` を使います。

## 測っていないこと

- Avro ペイロード、gzip 圧縮したリクエスト本文、SSE-KMS のテーブルバケット上のテーブル（技術的な範囲として 1 回の実行では扱わなかった）。
- 並行プロデューサー、持続スループット、`TooManyRequestsException` の挙動（1 USD 未満の実行の外にある負荷試験が必要）。
- 行がバッファ中のスキーマ変更と、パーティション付きテーブル。
- 数日にわたるテーブルメンテナンスとコンパクション。
- VPC 内からのアクセスポイントの読み取りと、NTFS セキュリティスタイルのボリューム上のアクセスポイント。
- 2 つ目の書き手（たとえば同じ行の PyIceberg `append`）による同じテーブルへの書き込み（時間）。
- PutRows の GB あたりの単価（利用するリージョンの単価は S3 の料金ページで確認）。

## 出典

- [What's New: Amazon S3 Tables now support writing rows directly into Apache Iceberg tables at up to 80% lower cost（2026 年 11 月）](https://aws.amazon.com/about-aws/whats-new/2026/11/amazon-s3-tables-direct-streaming-ingestion/)
- [What's New: direct streaming ingestion in 9 additional AWS Regions（2026 年 12 月）](https://aws.amazon.com/about-aws/whats-new/2026/12/amazon-s3-tables-direct-streaming-ingestion-additional-regions/)
- [Directly ingest data into S3 Tables using PutRows](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows.html) とその下位ページ: [How PutRows works](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-how-it-works.html)、[Setting up PutRows](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-setting-up.html)、[Writing rows with PutRows](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-writing.html)、[Payload formats](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-payload-formats.html)、[Writing rows in JSON](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-json.html)、[Best practices, monitoring, and troubleshooting](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-putrows-monitoring.html)
- [PutRows API リファレンス](https://docs.aws.amazon.com/AmazonS3/latest/API/API_s3Buckets_PutRows.html)
- [S3 Tables Regions, endpoints, and service quotas](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-regions-quotas.html)
- [Amazon S3 の料金](https://aws.amazon.com/s3/pricing/)（Tables の節）
- 測定した実行の証跡: [verification-pack/s3-tables-putrows/evidence/2026-12-24/evidence-record.yaml](../../verification-pack/s3-tables-putrows/evidence/2026-12-24/evidence-record.yaml)
