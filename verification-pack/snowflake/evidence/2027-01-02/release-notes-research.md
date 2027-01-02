# Snowflake と AWS の公開情報の調査（挙動の変化と、サーバーサイドコピー）

確認日: 2027-01-02（日本時間）。すべて公開ページ。

## Snowflake: 挙動の変化に関係しうる記載

| 日付 | 記載 | 出典 |
|---|---|---|
| 2025-04-14 | `FILE` データ型の導入（プレビュー） | [リリースノート](https://docs.snowflake.com/en/release-notes/2025/other/2025-04-14-file-data-type) |
| 2026-04-02 | マルチモーダルな `AI_COMPLETE` が、内部ステージと外部ステージのドキュメント（PDF、Word）に対応（一般提供） | [リリースノート](https://docs.snowflake.com/en/release-notes/2026/other/2026-04-02-ai-complete-document-intelligence-ga) |
| 2026-08-20 | `AI_EXTRACT` と `AI_PARSE_DOCUMENT` が、クライアント側またはサーバー側で暗号化されたステージと、ネットワーク制限つきのアカウントに対応。サーバー側暗号化のステージは、すでに対応済み | [リリースノート](https://docs.snowflake.com/en/release-notes/2026/other/2026-08-20-ai-extract-parse-document-cse-network-restrictions-ga) |
| 現行 | メディアファイルを処理する Cortex AI 関数は、内部または外部のステージを必要とし、多くの関数はサーバー側暗号化のステージを必要とする。カスタムのネットワークポリシーとは互換性がない | [Cortex AI Functions: Multimodal](https://docs.snowflake.com/en/user-guide/snowflake-cortex/ai-multimodal) |
| 現行 | `FILE` 値は、ステージ名と相対パスまたは URL で作る。外部テーブル、Iceberg テーブルの列には使えない | [Unstructured data types](https://docs.snowflake.com/en/sql-reference/data-types-unstructured) |

どのページにも、S3 の access point や FSx for ONTAP への言及はない。2026-05 に `TO_FILE` が失敗し、2027-01-02 に成功した原因を、これらの記載から特定することはできない。

## AWS: S3 と S3 Access Points のサーバーサイドコピー

| 日付 | 記載 | 出典 |
|---|---|---|
| 2026-11 | S3 の汎用バケットと Amazon FSx（FSx for ONTAP、FSx for OpenZFS）の間、または Amazon FSx 同士で、同じリージョン内のサーバーサイドコピー（`CopyObject`、`UploadPartCopy`）が可能に。以前は、利用者が運用するサーバーで、オブジェクトごとにダウンロードしてアップロードする必要があった | [What's New](https://aws.amazon.com/about-aws/whats-new/2026/11/s3-access-points-server-side-copy-fsx/) |
| 現行 | 組み合わせは、バケット → AP、AP → バケット、AP 同士。コピー先が Amazon FSx の AP のとき、暗号化は SSE-FSX。アップロードは 50 GiB まで | [Access point compatibility](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html) |
