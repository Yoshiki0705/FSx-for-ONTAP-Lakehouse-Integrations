# Snowflake 統合 README の再検証: 机上調査の出典（段階 1）

取得日: 2026-12-25（JST）。すべて公開ページを全文または該当節で読んだ。検索結果の抜粋だけを根拠にした項目は「未確認」とした。

## A. サポート状況

| # | 確認した内容 | 出典 | 読み取れたこと |
|---|---|---|---|
| A-1 | Snowflake が S3 Access Points を External Stage と External Volume に対応した時期と範囲 | [9.1 リリースノート（2025-01-13〜16）](https://docs.snowflake.com/en/release-notes/2025/9_01) | 「Amazon S3 の access point を使って Snowflake を Amazon S3 に接続する」機能の一般提供。FSx for ONTAP の記載はない。ファイル名の `9_01` は版番号（9.1）で、9 月 1 日ではない |
| A-2 | `AWS_ACCESS_POINT_ARN` の定義 | [CREATE STAGE](https://docs.snowflake.com/en/sql-reference/sql/create-stage) | 「S3 access point のバケット形式の別名を URL に使うときに必要」と書かれている。対象が Amazon S3 の access point に限るとは明記していない。FSx for ONTAP の記載もない |
| A-3 | S3 互換ストレージの要件 | [Work with Amazon S3-compatible storage](https://docs.snowflake.com/en/user-guide/data-load-s3-compatible-storage) | 公開テストスイートに合格すること、提供元が Snowflake 向けに検証済みとして対応すること、virtual-hosted-style、有効な TLS 証明書、ポート番号なしのエンドポイント、直接の認証情報が要件。`r2.cloudflarestorage.com` 以外のエンドポイントは Snowflake サポートへの有効化依頼が要る |
| A-4 | Snowflake が挙げる検証済みベンダー | 同上 | 一覧に NetApp があるが、括弧書きは StorageGRID。ONTAP S3 や FSx for ONTAP の記載はない |
| A-5 | NetApp の検証済みサードパーティ一覧 | [StorageGRID 12.1 validated third-party solutions](https://docs.netapp.com/us-en/storagegrid-enable/third-party/121-3rd-party-list.html) | StorageGRID の一覧に Snowflake がある。**ONTAP S3 向けの同種の一覧ページは、検索では見つからなかった（未確認）** |
| A-6 | 公開テストスイート | [snowflakedb/snowflake-s3compat-api-test-suite](https://github.com/snowflakedb/snowflake-s3compat-api-test-suite) | Java 11 以上と Maven。getBucketRegion（HEAD bucket と `x-amz-bucket-region`）、getObject（範囲読み取りの Content-Range）、getObjectMetadata、putObject（5 GB の単発 PUT 含む）、listObjectsV2、deleteObject、deleteObjects、copyObject、generatePresignedUrl を試す。1000 件超のキー接頭辞と、アクセス不可のバケットが必要 |
| A-7 | FSx for ONTAP S3 Access Points の対応 API と非対応機能 | [Access point compatibility](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.md) | Presign、CopyObject、DeleteObjects、GetObjectAttributes は Supported。GetBucketNotificationConfiguration、ListObjectVersions、GetBucketPolicy は Not supported。非対応機能に Object Versioning、Object Lock、Lifecycle、**conditional writes**。アップロードは 50 GiB まで。ストレージクラスは `FSX_ONTAP` のみ、暗号化は SSE-FSX のみ。表は「一部の一覧」と断っている |
| A-8 | FSx for ONTAP S3 Access Points の制約 | [Restrictions and limitations](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-point-for-fsxn-restrictions-limitations-naming-rules.md) | ONTAP 9.17.1 以降のファイルシステムが対象 |
| A-9 | 概要、レイテンシ、リージョン | [Accessing your data via Amazon S3 access points](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/accessing-data-via-s3-access-points.md) | 「レイテンシは数十ミリ秒の範囲で、S3 バケットのアクセスと同程度」と書かれている。ap-northeast-1 は対応リージョン |

## H. ONTAP S3（FSx for ONTAP 上のネイティブ S3 サーバー）

| # | 確認した内容 | 出典 | 読み取れたこと |
|---|---|---|---|
| H-1 | ONTAP S3 のバージョン要件 | [ONTAP version and platform support for S3](https://docs.netapp.com/us-en/ontap/s3-config/ontap-version-support-s3-concept.html) | 「Amazon FSx for NetApp ONTAP では ONTAP 9.11 以降で S3 オブジェクトストレージに対応」と書かれている |
| H-2 | FSx for ONTAP の Amazon 管理の S3 サーバー | [NetApp KB CONTAP-604638](https://kb.netapp.com/on-prem/ontap/da/S3/S3-Issues/CONTAP-604638) | 名前が `amazon-fsx` で始まる S3 サーバーは Amazon が管理する。利用者がそこへバケットを作れてしまうのは混乱の元で、制限する要望が出ている |
| H-3 | AWS 側の記載 | 未取得 | 利用者が FSx for ONTAP で独自の ONTAP S3 サーバーを使うことを AWS が文書で認めているかは、**未確認**。段階 1 の残りで AWS ユーザーガイドの ONTAP CLI 対応表を読む |

## このリポジトリ内の既存の記録（比較用）

| 記録 | 内容 |
|---|---|
| `evidence/2026-05-23` | `AWS_ACCESS_POINT_ARN` なしで LIST 成功、SELECT は Access Denied。後続の記録で置き換え済み（superseded） |
| `evidence/2026-05-24` | ONTAP 9.17.1、33 ファイル 217,839,059 バイト、X-Small。LIST、SELECT、External Table、COPY INTO、Directory Table、タグ |
| `evidence/2026-08-06` | JSON/Avro/ORC、Snowpark、Dynamic Table、Managed Iceberg（保存先は標準 S3）、アンロードの失敗 |
