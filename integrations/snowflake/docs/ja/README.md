🌐 [English](../../README.md) | **日本語**

# Snowflake 統合

🌐 [English](../../README.md) | **日本語**

> **サポート状況: Snowflake の公開ドキュメントに記載のない構成です。**
> Snowflake が記載しているのは、Amazon S3 の access point です（[CREATE STAGE](https://docs.snowflake.com/en/sql-reference/sql/create-stage)、[9.1 リリースノート（2025 年 1 月）](https://docs.snowflake.com/en/release-notes/2025/9_01)）。どちらのページにも、FSx for ONTAP S3 Access Points への言及はありません（2026-12-25 に確認）。
> 以下の結果は、1 つのテスト環境で動いた範囲を示します。Snowflake、AWS、NetApp がサポートを表明したものではありません。本番で使う前に、Snowflake へ構成を確認してください。

| 領域 | テスト環境での動作（2027-01-02） | 公開ドキュメントの記載 |
|---|---|---|
| `AWS_ACCESS_POINT_ARN` を付けたステージでの SELECT、External Table、COPY INTO、Directory Table | 動作した | Snowflake: ステージの URL に access point の別名を使うときは `AWS_ACCESS_POINT_ARN` が必要。AWS: access point は GetObject、HeadObject、ListObjectsV2 に対応 |
| `AWS_ACCESS_POINT_ARN` を付けないステージ | LIST は成功。SELECT と COPY INTO は `access denied` で失敗。External Table は作成でき、エラーなしで 0 行を返す | 記載なし |
| External Table の列とステージ上のファイルに対する `AI_*` 関数（テキスト、PDF の OCR、画像） | 動作した | この保存先についての記載なし |
| 標準 Amazon S3 の外部ボリューム上の Managed Iceberg Table（ステージからロード） | 動作した。Athena も同じ行を返した | 標準 Amazon S3 は記載のある保存先 |
| access point を外部ボリュームにした Iceberg の書き込み | `SYSTEM$VERIFY_EXTERNAL_VOLUME` が `MD5 mismatch` で失敗 | AWS: conditional writes は非対応で、ETag は MD5 ダイジェストではない |
| Snowpipe の自動取り込み、`AUTO_REFRESH` | 利用不可 | AWS: `GetBucketNotificationConfiguration` は非対応 |
| アンロード（`COPY INTO @stage`） | 失敗し、完全なオブジェクトが残る | 記載なし |
| 標準 S3 のバケットと access point の間のサーバーサイドコピー（`CopyObject`） | コピーの方向ごとの結果は、この README には書いていません | AWS: 同じリージョン内の汎用バケットと access point の間の両方向をドキュメントに記載（[互換性の表](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)、2027-01-02 に確認。[What's New](https://aws.amazon.com/about-aws/whats-new/2026/11/s3-access-points-server-side-copy-fsx/)） |
| access point を S3 互換ストレージとして登録する経路 | Snowflake の公開テストスイートで 9 項目中 6 項目が合格（下記） | Snowflake: エンドポイントがテストスイートに合格し、ストレージ提供元が対応していること。一覧にある NetApp の製品は StorageGRID |

テスト条件: Snowflake 10.44.109（Enterprise、AWS ap-northeast-1）、ウェアハウスは X-Small、FSx for ONTAP は SINGLE_AZ_1 で 128 MBps、ONTAP 9.17.1 以降、Internet オリジンの access point、ファイルシステムユーザーは WINDOWS 型、1 条件につき 1 回の実行。Access Point のファイルシステムユーザーは WINDOWS 型（AD）。読み取りの確認は、UNIX スタイルのボリュームと UNIX 型（root）のユーザーでも繰り返し、同じ結果でした。NTFS スタイルのボリュームに UNIX 型のユーザーを組み合わせると、ファイルシステム側で拒否されました。ログ: [証跡](../../../../verification-pack/snowflake/evidence/2027-01-02/)。

**S3 互換テストスイート。** 公開テストスイート（[snowflake-s3compat-api-test-suite](https://github.com/snowflakedb/snowflake-s3compat-api-test-suite)、コミット 0fe360f）を、access point の別名に対して `--skip-large` で実行しました。`getBucketRegion`、`getObject`、`listObjectsV2`（1,100 オブジェクト）、`deleteObject`、`deleteObjects`、`generatePresignedUrl` が合格し、`getObjectMetadata` と `copyObject` は ETag の比較で失敗しました。ユーザーメタデータ付きの `putObject` は 403 を返しました。実行では、スイートの認証情報の部分をローカルで変更し、セッション認証情報を使っています（[記録](../../../../verification-pack/snowflake/evidence/2027-01-02/s3compat-suite-result.md)）。このスイートの合否は、構成のサポートを意味しません。

**アンロードは何も起きない操作ではありません。** access point のステージに対する `COPY INTO @stage` は拒否されません。オブジェクトは正しく書き込まれ、その後に `Remote upload failed checksum validation` でステートメントが失敗します。対象の接頭辞を確認し、残ったオブジェクトを削除してください（[BLK-009](../../../../docs/ja/blocker-tracker.md)）。access point 上の `SYSTEM$VERIFY_EXTERNAL_VOLUME` も、試行のたびに 21 バイトの検証用オブジェクトを残します。

**Dynamic Table。** Dynamic Table は External Table を元にできません（`Object ref ... of type EXTERNAL_TABLE not supported`）。先に `COPY INTO` で標準テーブルへ取り込んでください。

**新しいファイル。** External Table と Directory Table は、REFRESH の後に新しいファイルを反映します。Snowflake Task で 1 分ごとに `ALTER EXTERNAL TABLE ... REFRESH` または `COPY INTO` を実行すると、新しいファイルが 59 秒後に見えました。Snowpipe はイベント駆動で、スケジュール実行できません。S3 通知を合成する Lambda ポーリングの回避策は、AWS 側だけを確認し、公開している成果物から 6 件の欠陥が見つかっています（[結果](snowpipe-verification-results.md)）。

**ListObjectsV2 のレイテンシ。** 以前の版は、標準 S3 の 30〜80 倍と書いていました。2026-08-05 の再測定では、5,000 オブジェクトまでで 1.3〜1.4 倍であり、30〜80 倍は撤回しました（[BLK-006](../../../../docs/ja/blocker-tracker.md)）。

## 検証結果

条件ごとに 1 回の実行（2027-01-02、条件は上記）。エラーの原文は[ログ](../../../../verification-pack/snowflake/evidence/2027-01-02/b-arn-log.md)にあります。

| 操作 | `AWS_ACCESS_POINT_ARN` なし | `AWS_ACCESS_POINT_ARN` あり |
|---|:---:|:---:|
| Storage Integration、ステージ作成 | ✅ | ✅ |
| LIST @stage | ✅ | ✅ |
| SELECT @stage（Parquet、CSV） | ❌ `access denied` | ✅ |
| External Table | ⚠️ 作成でき、0 行を返す（エラーなし） | ✅ |
| COPY INTO（ロード） | ❌ `access denied` | ✅ |
| Directory Table | ✅ | ✅ |
| ガバナンスタグ | 再実行なし | ✅（2026-05-24） |
| Snowpipe（自動取り込み） | ❌ | ❌（S3 Event Notifications 非対応） |
| access point を外部ボリュームにした Iceberg | ❌ | ❌ `SYSTEM$VERIFY_EXTERNAL_VOLUME` で `MD5 mismatch` |
| GET_PRESIGNED_URL | ✅（2026-05-23） | ✅ |

ARN なしで `access denied` になる原因は、Snowflake のドキュメントに記載がありません。CloudTrail の `AssumeRole` の記録（2027-01-02、us-east-1）に、Snowflake がロールを引き受けるときに付けるセッションポリシーがあります。ARN なしのステージでは、そのリソースは、別名をバケット名にした ARN（`arn:aws:s3:::<alias>` と `/*`）です。ARN ありのステージでは、これに加えて、access point の ARN と `accesspoint/<name>/object/*` が入ります。`LIST` はバケット形式の ARN に一致し、オブジェクトの読み取りは access point の ARN で認可されます。2026-05-23 に、同じ IAM ロールは AWS CLI ではオブジェクトを LIST、GET、HEAD できました。Snowflake はこの仕組みを文書化していません（[記録](../../../../verification-pack/snowflake/evidence/2027-01-02/cloudtrail-session-policy.md)）。

## パートナー判断カード（クイックリファレンス）

「動作した」は、日付の記載がない限り、2027-01-02 にテスト環境で 1 回実行した結果です。Snowflake がその構成をサポートすることを意味しません。

| 要件 | 結果 | データの置き場所 | 対応 |
|---|---|---|---|
| Snowflake から NAS ファイルをクエリ | 動作した | FSx for ONTAP。クエリ時に読み取り | ステージに `AWS_ACCESS_POINT_ARN` を設定。付けないと External Table はエラーなしで 0 行を返す |
| ガバナンス付き外部テーブル | 動作した（2026-05-24） | FSx for ONTAP | External Table を作成し、タグを適用 |
| 非構造化データカタログ | 動作した | FSx for ONTAP | Directory Table。新しいファイルは REFRESH 後に反映 |
| AI テキスト処理（翻訳、分類、要約、抽出） | `AI_*` 関数で動作した | FSx for ONTAP。クエリ時に読み取り | External Table の列に `AI_*` 関数。旧関数 `SNOWFLAKE.CORTEX.*` は新規アカウントで使えない（エラー 399270） |
| AI Vision と PDF の OCR | `AWS_ACCESS_POINT_ARN` を付けたステージ上で直接動作した。2026-05 は同じ処理に `COPY FILES` が必要だった | FSx for ONTAP | `AI_COMPLETE` と `TO_FILE`、`AI_PARSE_DOCUMENT`。ARN なしのステージでは、`TO_FILE` が `Remote file ... was not found` を返す。精度はモデルで異なる（同じテストで、ロット番号を誤って読んだモデルがあった）。試した画像モデル 2 つは `CORTEX_ENABLED_CROSS_REGION` が必要で（`DISABLED` では失敗した）、推論が別のリージョンで実行される場合がある |
| AI RAG / セマンティック検索（Cortex Search） | 動作した | Snowflake（コピー） | `COPY INTO` でテーブルに取り込んでからサービスを作成。1,000 行、`SEARCH_PREVIEW` 10 回で、サーバー側 162〜216 ms |
| 自動化エンリッチメント（Dynamic Table） | 標準テーブル経由で動作した | Snowflake（コピー） | `COPY INTO` で標準テーブルに取り込んでから Dynamic Table を作成。External Table を元にすると拒否される |
| パートナーとキュレート済みデータを共有 | 再実行なし | Snowflake | 以前の版から変更なし |
| マルチエンジン用オープンフォーマット | Snowflake と Athena で動作した | 標準 Amazon S3（FSx for ONTAP ではない） | 標準 S3 の外部ボリューム上の Managed Iceberg Table へ `COPY INTO`。Athena は Glue のテーブル経由で読み取れた。Databricks は、Snowflake のカタログのフェデレーションで Iceberg テーブルとして読めた（2027-01-03、[検証記録](../../../../verification-pack/snowflake/evidence/2027-01-03/iceberg-federation-log.md)）。2027-01-02 の、Glue に手作業で登録したテーブル定義では読めなかった（[検証記録](../../../../verification-pack/databricks/evidence/2027-01-02/b-c-d-log.md)） |
| 定期的な取り込み | 動作した | Snowflake（コピー） | `COPY INTO` または `ALTER EXTERNAL TABLE ... REFRESH` を実行する Task。1 分のスケジュールで、新しいファイルが 59 秒後に見えた |
| リアルタイム自動取り込み（Snowpipe） | ❌ | — | S3 Event Notifications なし。合成通知の回避策は[AWS 側だけを確認](snowpipe-verification-results.md) |
| FSx for ONTAP の access point 上の Iceberg | ❌ | — | 標準 Amazon S3 を使う |

> ガバナンス付き外部テーブル、AI 機能、データ共有、マルチエンジン Iceberg 互換が必要な場合は Snowflake を選択。軽量な AWS ネイティブサーバーレス SQL で十分な場合は Athena を選択。

### パートナー会話スクリプト

**NAS データ + AI 要件のある利用者向け:**
> 「テストでは、FSx for ONTAP に保存したファイルとテーブルの列に対して、Snowflake の `AI_*` 関数が動作しました。翻訳、分類、要約、PDF の OCR、画像の読み取りです。データの保存先は FSx for ONTAP のままで、クエリのときに読み取られます。Snowflake の公開ドキュメントにこの保存先の記載はないため、サポート済みの構成ではなく、テストで動作を確認した構成です。お客様の場合について、Snowflake に確認してください。」

**データ移動を懸念する利用者向け:**
> 「External Table では、データは FSx for ONTAP に保存され、クエリの実行時に Snowflake が読み取ります。読み取ったデータは処理のために Snowflake のコンピュートへ転送されます。`COPY INTO`、Cortex Search、Dynamic Table、Managed Iceberg Table は、Snowflake のストレージ、または標準 S3 のバケットにコピーを作ります。同じファイルは NFS と SMB からも引き続き参照でき、Snapshot などの ONTAP の機能はボリュームに適用されたままです。」

**NAS 統合で Snowflake と Databricks を比較検討中の利用者向け:**
> 2026-05 のテストでは、Snowflake の外部ステージ（保存場所を指す Snowflake のオブジェクト）に `AWS_ACCESS_POINT_ARN` で access point の ARN を付けると、FSx for ONTAP の S3 Access Point を読み取れました。2027-01-02 に両方を測り直しました。Databricks（AWS 上の Trial アカウント。Unity Catalog のメタストアと Serverless SQL Warehouse は us-west-2、access point は ap-northeast-1 で、ファイルシステムのユーザーは UNIX 型。操作ごとに 1 回）では、access point の別名に対する External Location と External Volume は作成できました。試した 4 つの読み取り（`LIST`、`read_files`、`list_files`、`to_file`）は認可エラーで失敗し、`LIST` と `read_files` は HTTP 403 を返しました。AWS のエラーは、どのセッションポリシーもその要求を許可していないと示しました。CloudTrail の `AssumeRole` の記録では、Unity Catalog が付けたセッションポリシーが、別名をバケット名とした ARN で書かれていました。汎用 S3 バケットの access point でも同じように拒否されたので、FSx for ONTAP に固有の挙動ではありません（[検証記録](../../../../verification-pack/databricks/evidence/2027-01-02/b-c-d-log.md)、[BLK-001](../../../../docs/ja/blocker-tracker.md)）。
>
> 利用者が設定できる項目に違いがあります。Snowflake には、access point の ARN を渡すステージのプロパティがあります。Databricks では、External Location の作成画面、Databricks CLI の `external-locations create` のオプション、External Location の文書のページに、access point を指定するフィールドは見つかりませんでした（2027-01-02 に確認。他の Databricks の文書は読んでいません）。読んだベンダーの文書は、どちらの構成も記載していません。Snowflake の経路はテストで動いた構成で、文書化された構成ではありません。Databricks の経路は、このテストでは読めませんでした。ガバナンスとコンピュートが今どこにあるかで選び、ご自身の環境で確かめてください。

> **補足（Databricks を標準 S3 ステージングで使う場合）**: 上記は FSx for ONTAP S3 Access Point を直接読む前提です。Databricks では、ファイルを汎用 S3 バケットへコピーし、そのバケットを Unity Catalog に登録すると、`ai_query`（画像）、`ai_parse_document`、`FILE EXTERNAL`、`ai_classify`、`ai_analyze_sentiment`、`ai_gen`、Genie が動作しました（2027-01-02 に再測定。Serverless SQL Warehouse は us-west-2、バケットは ap-northeast-1）。以前のテストで使ったモデル名の 1 つ、`databricks-claude-3-7-sonnet` は、このワークスペースのモデル一覧になく、失敗しました。Genie は 1 つの質問に 3 回とも同じ SQL を返し、その合計は全行の合計（期待値）と違いました（別の言い回しは試していません）。[標準 S3 の PoC](../../../../docs/ja/databricks-standard-s3-unstructured-poc.md) を参照してください。その場で読む構成（Snowflake の External Table）と、標準 S3 へステージングしてから処理する構成（どちらのエンジンでも可）は、要件で使い分けます。

## 代替経路とサポート状況

| 経路 | データの置き場所 | コピー | サポート状況 |
|---|---|---|---|
| FSx for ONTAP → AWS DataSync（または別のコピーツール）→ 標準 Amazon S3 → Snowflake の外部ステージ | 標準 Amazon S3 | あり | 標準 Amazon S3 は Snowflake の記載のある保存先。コピーツールは各ツールのドキュメントによる |
| FSx for ONTAP S3 Access Points → `AWS_ACCESS_POINT_ARN` 付きの外部ステージ（このディレクトリの経路） | FSx for ONTAP | なし（クエリ時に読み取り） | Snowflake のドキュメントに記載なし。このディレクトリの結果は観測 |
| ONTAP S3 → S3 互換の外部ステージまたは外部ボリューム | ONTAP S3 | なし | Snowflake の一覧にある NetApp の製品は StorageGRID。ONTAP S3 を挙げる一覧は、2026-12-25 に見つからなかった。FSx for ONTAP で利用者が ONTAP S3 を使えるかは未確認（NetApp は FSx for ONTAP の S3 を ONTAP 9.11 から対応と記載。NetApp の KB は、`amazon-fsx` の S3 サーバーを Amazon の管理下と扱う） |

Snowflake が S3 互換エンドポイントに求める条件（[ドキュメント](https://docs.snowflake.com/en/user-guide/data-load-s3-compatible-storage)、2026-12-25 に確認）は、次のとおりです。エンドポイントが公開テストスイートに合格すること。ストレージ提供元が Snowflake 向けに対応していること。Snowflake のクラウドから到達できること。virtual-hosted-style で、有効な TLS 証明書の HTTPS であること。ポート番号がないこと。Cloudflare R2 以外のエンドポイントは、Snowflake サポートへの依頼で有効化します。

### 標準 S3 と S3 Access Points の間のサーバーサイドコピー

AWS は 2026 年 11 月に、S3 の汎用バケットと Amazon FSx の S3 Access Points の間で、サーバーサイドコピー（`CopyObject` と `UploadPartCopy`、同じリージョン内のみ）を追加しました。それまでは、利用者が運用するサーバーで、オブジェクトごとにダウンロードしてアップロードする必要がありました（[What's New](https://aws.amazon.com/about-aws/whats-new/2026/11/s3-access-points-server-side-copy-fsx/)）。コピー先の access point が受け付ける暗号化は SSE-FSX、ストレージクラスは `FSX_ONTAP` だけで、アップロードは 1 オブジェクトあたり 50 GiB までです（[互換表](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)）。コピー自体の測定は、[以前の記事](https://dev.to/aws-builders/server-side-copy-between-fsx-for-ontap-s3-access-points-and-s3-buckets-eight-s3-storage-classes-3048)にあります。

この検証（ap-northeast-1）での向きごとの結果は、次のとおりです。

| 向き | この検証での結果 |
|---|---|
| S3 汎用バケットから S3 Access Points | `CopyObject` が成功し、読み戻したサイズと内容が一致（2027-01-02、39 バイトのオブジェクト 1 件、[ログ](../../../../verification-pack/snowflake/evidence/2027-01-02/x4-copy-bucket-to-ap-log.md)） |
| S3 Access Points から S3 汎用バケット | この検証では実施していない。別の検証の記録（[日本語のノート](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/data-utilization/notes/access-point-to-bucket-copy-denied.md)）では、2026-12-08 まで成功、2026-12-21 以降は `403 AccessDenied` |

![汎用バケットから S3 Access Points へのサーバーサイドコピーは 2027-01-02 に成功し、逆向きはこの検証では実施していない](../../../../docs/images/s3ap-copy-directions.svg)

図: 向きごとのサーバーサイドコピー

Snowflake を使うデータレイクにとっての意味は、次のとおりです。

- **ドキュメントのある経路へ、中継なしで渡せる。** Snowflake は、標準 Amazon S3 を外部ステージと外部ボリュームの保存先として記載しています。AWS の記載によると、ボリュームから選んだファイルをバケットへコピーするとき、EC2 や Lambda の中継も DataSync のタスクも要らず、コピーは AWS の内部で行われます。
- **access point にない機能を使える。** access point には、S3 のイベント通知、Object Lock、ライフサイクルがありません。標準バケットへコピーすると、これらが使えます。バケットの通知は、Snowpipe の自動取り込みに必要なものです。この経路は、端から端までは実行していません。
- **結果を NAS の利用者へ返せる。** Snowflake は標準バケットへ書き込めます（access point へのアンロードは使えません。上記参照）。その後、バケットから access point へのサーバーサイドコピーで、NFS と SMB の利用者向けにボリュームへファイルを置けます。標準バケットへの Snowflake のアンロードは実行していません。
- **レプリケーションや同期の機能ではない。** コピーされるのは内容だけで、所有者と更新時刻は引き継がれず、スケジュールも変更の検知もありません。

AWS は、同じリージョン内で、汎用バケットと FSx for ONTAP のボリュームにアタッチした access point の間の両方向について、`CopyObject` と `UploadPartCopy` をドキュメントに記載しています（[互換性の表](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)、2027-01-02 に確認）。この README には、コピーの方向ごとの結果を書いていません。

#### 例: 確認と承認つきのアーカイブと取り込み

公開済みの例が、両方向のコピーを使っています。記事（[日本語](https://hakobiya.hatenablog.com/entry/fsxn-s3ap-archive-verify-delete)、[英語](https://dev.to/aws-builders/archiveless-archive-and-ingest-between-fsx-for-ontap-and-s3-with-checks-and-approval-as-reusable-3n2i)）と、再利用できるコード [archive-verify-delete](https://github.com/Yoshiki0705/FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns/blob/main/solutions/data-lifecycle/archive-verify-delete/README.en.md) です。以下の数値は、この記事の測定で、このリポジトリでは再実行していません。

- **着想。** 何年も残り、ほとんど開かれないファイルを、ボリュームから S3 Glacier のストレージクラスへコピーし、元と一致するかを確かめ、人が承認した後にだけボリュームから取り除きます。取り込み処理は逆向きで、バケットのオブジェクトをファイルとしてボリュームへコピーし、何も取り除きません。どちらも S3 Access Points を通ります。
- **実装。** AWS Step Functions のステートマシンが、コピー、整合性チェック、承認を進めます。Amazon DynamoDB のテーブルが、どのファイルがどのキーにあるかを記録し、AWS Lambda 関数が承認を記録します。コピーが整合性チェックに通り、人が承認したファイルだけを取り除きます。
- **検証**（ap-northeast-1、2026-11-24 から 2026-12-09、特に書かない限り各手順 1 回）。戻した 6 ファイル（うち 1 つは 5.5 GiB）の SHA-256 が、コピー前の値と一致しました（2026-11-26）。承認の前にコピーを書き換えても、承認を待つ間にコピー元を書き換えても、取り除きは止まりました。Access Point から別のリージョン（大阪）のバケットへのコピーは `AccessDenied` になり、ボリュームと同じリージョン（東京）のバケットから大阪のバケットへのコピーは成功しました。この記事の Access Point からバケットへのコピーは、上の表の `403 AccessDenied`（2026-12-21 以降）より前の測定です。

## 機能ごとのデータの置き場所

| 機能 | データの置き場所 | コピー |
|---|---|---|
| External Table、ステージ上の SELECT | FSx for ONTAP | なし。クエリが読み取ったデータは Snowflake のコンピュートへ転送される |
| テーブルの列への `AI_*` 関数、`AI_PARSE_DOCUMENT`、`TO_FILE` を使う `AI_COMPLETE` | FSx for ONTAP | なし（読み取りのみ）。`CORTEX_ENABLED_CROSS_REGION` により、推論が別のリージョンで実行される場合がある |
| `COPY INTO` によるテーブル、Cortex Search、Dynamic Table | Snowflake | あり |
| 内部ステージへの `COPY FILES` | Snowflake | あり |
| Managed Iceberg Table | 標準 Amazon S3（外部ボリューム） | あり。FSx for ONTAP には保存されない |
| アンロード、access point の外部ボリューム上の Iceberg | — | 使用不可（上記参照） |

## 概要

Amazon FSx for NetApp ONTAP（FSx for ONTAP）の S3 Access Point を Snowflake の External Stage として統合し、External Table / Iceberg Table のストレージレイヤーとして使用するパターンです。

## アーキテクチャ

```
┌───────────────────────────────────────────────────────────────────────┐
│                              AWS アカウント                             │
│                                                                       │
│  ┌─────────────────┐     ┌──────────────────┐     ┌───────────────┐   │
│  │ FSx for ONTAP   │     │ FSx for ONTAP    │     │ IAM ロール     │   │
│  │ (NFS ボリューム)　│◀───▶│ S3 Access Point  │◀────│ (Snowflake    │   │
│  │                 │     │(Internet origin) │     │  AssumeRole)  │   │
│  └─────────────────┘     └────────┬─────────┘     └───────┬───────┘   │
│                                    │                        │         │
└────────────────────────────────────┼────────────────────────┼─────────┘
                                     │ S3 API                 │ STS
                                     ▼                        ▼
                          ┌────────────────────────────────────────────┐
                          │  Snowflake (SaaS — ap-northeast-1)         │
                          │                                            │
                          │  Storage Integration → External Stage      │
                          │       → External Table / Iceberg Table     │
                          │       → COPY INTO (Task で定期実行)          │
                          └────────────────────────────────────────────┘
```

## FSx for ONTAP S3 Access Point — 対応 S3 オペレーション

| オペレーション | 対応 | 備考 |
|-------------|:---:|------|
| ListObjectsV2 | ✅ | 5,000 オブジェクトまでで標準 S3 の 1.3〜1.4 倍、10,000 と 20,000 では 0.7 倍（上記のレイテンシの注記を参照）。以前の「数十秒〜分」は再現しなかった |
| GetObject | ✅ | |
| PutObject | ✅ | 1 リクエストあたり最大 5 GiB。オブジェクト全体は、マルチパートアップロードで最大 50 GiB |
| DeleteObject | ✅ | |
| HeadObject | ✅ | |
| **Pre-signed URL** | ✅ | AWS は Presign を対応済みと記載（2026-12-25 に確認）。`GET_PRESIGNED_URL()` も動作した |
| **TO_FILE / FILE データ型** | ✅（2027-01-02） | `TO_FILE` を使う `AI_COMPLETE` と `AI_PARSE_DOCUMENT` が、ステージ上のファイルを直接読めた。2026-05 は旧関数が "Remote file not found" を返した |
| **AI_PARSE_DOCUMENT** | ✅（2027-01-02） | 旧関数 `SNOWFLAKE.CORTEX.PARSE_DOCUMENT` は新規アカウントで使えない |
| S3 Event Notifications | ❌ | `GetBucketNotificationConfiguration` は非対応。FPolicy は access point 経由の書き込みを検知しない（取り込みの節の注記を参照） |
| Object Versioning | ❌ | |

> ℹ **Pre-signed URL**: AWS の API 対応表は `Presign` を Supported としており（2027-01-01 と 2027-01-02 に読みました。以前の版は「Not supported」）、`GET_PRESIGNED_URL()` も動作することを確認しています。署名付き URL は Snowflake のクエリガバナンスの外の経路です。URL は有効期限まで署名者の権限で使えるため、署名できる主体と有効期限を管理してください。Snowflake の権限の下に置きたいアクセスには、`BUILD_SCOPED_FILE_URL` を使ってください。

> ⚠ **TO_FILE**: 2026-05 は、旧関数の `TO_FILE()` がこのステージで "Remote file not found" を返し、回避策は SNOWFLAKE_SSE 暗号化の内部ステージへの `COPY FILES` でした。2027-01-02 は、WINDOWS 型と UNIX 型の access point のどちらでも、`AI_COMPLETE` の `TO_FILE('@stage', path)` が 2 つのモデルで PNG を直接読み、`AI_PARSE_DOCUMENT` が PDF を直接読みました。`AWS_ACCESS_POINT_ARN` を付けて**いない**ステージでは、同じ呼び出しがエラー 100112（`Remote file '...' was not found ... The required credentials may be missing or invalid`）を返し、`LIST` と Directory Table は動きました。2026-05 の失敗のエラー文は、ARN なしのステージが現在返すものと一致します。2026-05 のステージに ARN がなかったのか、その後にサービスが変わったのかは分かりません。Snowflake のリリースノートには、access point に触れない関連の変更が 2 件あります。外部ステージのドキュメントを扱う `AI_COMPLETE`（2026-04-02）と、暗号化されたステージに対する `AI_EXTRACT` と `AI_PARSE_DOCUMENT`（2026-08-20）です。現行のドキュメントは、メディアファイルを処理する関数の多くにサーバー側暗号化のステージが必要だと書いていますが、ここで使ったステージに `ENCRYPTION` の設定はありませんでした（[Cortex AI Functions: Multimodal](https://docs.snowflake.com/en/user-guide/snowflake-cortex/ai-multimodal)、2027-01-02 に確認）。ログ: [../../../../verification-pack/snowflake/evidence/2027-01-02/x-additional-log.md](../../../../verification-pack/snowflake/evidence/2027-01-02/x-additional-log.md)、[../../../../verification-pack/snowflake/evidence/2027-01-02/release-notes-research.md](../../../../verification-pack/snowflake/evidence/2027-01-02/release-notes-research.md)。

## データフォーマット対応

| フォーマット | 読み取り | 書き込み | テーブルタイプ |
|------------|---------|---------|-------------|
| Parquet | ✅ | ✅ | External Table / Iceberg |
| CSV | ✅ | ✅ | External Table |
| JSON | ✅ | ✅ | External Table |
| ORC | ✅ | ❌ | External Table |
| Avro | ✅ | ❌ | External Table |

## 内部テーブル vs 外部テーブル — 設計ガイド

FSx for ONTAP と Snowflake を統合する際、内部（マネージド）テーブルと外部テーブルの違いを理解することがアーキテクチャ判断に不可欠です。

> **主要概念**: [外部ステージ](https://docs.snowflake.com/en/user-guide/data-load-s3-create-stage)（S3/クラウドストレージ）| [内部ステージ](https://docs.snowflake.com/en/user-guide/data-load-local-file-system-create-stage)（Snowflake マネージド）| [外部テーブル](https://docs.snowflake.com/en/user-guide/tables-external)（ステージから読み取り）| [COPY INTO](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table)（内部テーブルにロード）
>
> 分析および AI/ML 固有の影響（各パターンでどの Cortex 関数が動作するか）については [Analytics & AI デモガイド](ai-demo-guide.md) の互換性マトリクスを参照。

### 比較マトリクス

| 観点 | 外部テーブル（FSx for ONTAP S3 AP 上） | 内部テーブル（COPY INTO） |
|---|---|---|
| **データ所在** | FSx for ONTAP に保存。クエリ時に読み取り、Snowflake のコンピュートで処理 | Snowflake マネージドストレージにコピー |
| **データ所有権** | 利用者がデータライフサイクルを管理 | Snowflake がストレージライフサイクルを管理 |
| **DROP TABLE 動作** | データは削除されない（メタデータのみ削除） | Snowflake ストレージからデータが削除される |
| **マルチプロトコルアクセス** | 同一データに NFS/SMB/S3 AP で同時アクセス可能 | Snowflake 経由のみアクセス可能 |
| **データ鮮度** | 追加・削除したファイルは REFRESH 後に反映（`AUTO_REFRESH` なし） | 次の COPY INTO / Snowpipe まで古い |
| **クエリ性能** | 遅い（S3 API レイテンシ、マイクロパーティションなし） | 速い（最適化マイクロパーティション、プルーニング） |
| **ガバナンス（タグ、マスキング、行アクセス）** | タグとマスキングポリシーは External Table の列で動作した（Enterprise、2027-01-02）。行アクセスポリシーは仮想列にアタッチできず（エラー 003557）、ビュー経由で動作した | ✅ 完全サポート |
| **Time Travel** | ❌ 利用不可 | ✅ 利用可能（最大90日） |
| **クラスタリング / 最適化** | ❌ 利用不可 | ✅ AUTO_CLUSTERING, OPTIMIZE |
| **Cortex AI（テキスト関数）** | ✅ 直接（SUMMARIZE, TRANSLATE 等） | ✅ 直接 |
| **Cortex AI（Vision/TO_FILE）** | ✅ 2027-01-02 に直接動作（2026-05 は旧関数でブロック） | ✅ 内部ステージで動作 |
| **ONTAP 機能の保持** | ✅ Snapshot, FlexClone, Dedup, FPolicy | ❌ データは ONTAP 外 |
| **ストレージコスト** | FSx for ONTAP のみ（Snowflake ストレージなし） | FSx + Snowflake ストレージ（重複） |
| **コンプライアンス（データレジデンシー）** | ✅ データは FSx に残る（管理された場所） | ⚠️ Snowflake マネージドストレージにデータ |

### 外部テーブルを選ぶべき場合（ゼロコピーパターン）

```
FSx for ONTAP ──S3 AP──▶ Snowflake External Table ──▶ クエリ / ガバナンス / AI
     │
     └── 同一データに NFS/SMB でアクセス可能（コピーなし）
```

**外部テーブルを選択する条件:**
- データが FSx for ONTAP に残る必要がある（コンプライアンス、データレジデンシー、マルチプロトコル）
- 追加・削除したファイルを REFRESH 後に反映する運用でよい
- ONTAP 機能（Snapshot, FlexClone, FPolicy, SnapLock）を保持する必要がある
- ストレージコスト最適化が優先（重複ストレージを回避）
- 読み取り中心で更新頻度が低いデータ
- 複数のコンシューマー（NFS ユーザー、Snowflake、Athena 等）が同じデータを必要とする

**制限事項:**
- Time Travel、クラスタリング、マイクロパーティション最適化なし
- クエリ性能は FSx for ONTAP S3 AP レイテンシとファイルレイアウトに依存
- AUTO_REFRESH 利用不可（手動 REFRESH またはスケジュール Task が必要）

### 内部テーブルを選ぶべき場合（COPY INTO パターン）

```
FSx for ONTAP ──S3 AP──▶ COPY INTO ──▶ Snowflake 内部テーブル ──▶ クエリ / AI / Time Travel
                                              │
                                              └── 最適化マイクロパーティション、全 Snowflake 機能
```

**内部テーブルを選択する条件:**
- 最大クエリ性能が必要（マイクロパーティション、プルーニング、クラスタリング）
- Time Travel（ポイントインタイムクエリ、UNDROP）が必要
- データ変換（ELT）がパイプラインの一部
- Snowflake ネイティブ機能（Streams, Tasks, Dynamic Tables）が必要
- COPY INTO 実行間のデータ鮮度の遅延を許容できる

> **動作確認（2027-01-02）**: `AWS_ACCESS_POINT_ARN` 付きの外部ステージから、標準 Amazon S3 の外部ボリューム上の Managed Iceberg Table への `COPY INTO` が動作しました。Athena は、Glue のテーブル経由で同じ行を読めました。Dynamic Table は External Table を元にできず（`EXTERNAL_TABLE not supported`）、標準テーブルを経由します。Databricks は、2027-01-02 には Parquet のデータファイルだけを読め、試した 3 経路ではテーブルとして読めませんでした。2027-01-03 には、Snowflake のカタログのフェデレーションで Managed Iceberg テーブルを読めました。この経路では Snowflake のマスキングポリシーと行アクセスポリシーは適用されず、Unity Catalog の行フィルターと列マスクは適用されました（[検証記録](../../../../verification-pack/snowflake/evidence/2027-01-03/iceberg-federation-log.md)）。EMR では試していません。いずれも Snowflake がサポートを表明した構成ではありません。

**制限事項:**
- データが重複（FSx + Snowflake ストレージコスト）
- データ鮮度は COPY INTO 頻度に依存
- ONTAP 機能（Snapshot, FlexClone）はコピーに適用されない
- データレジデンシーが Snowflake マネージドストレージに移行

### ハイブリッドパターン（AI/ML ワークロード推奨）

```
FSx for ONTAP
     │
     ├── External Table（構造化データ）──▶ テキスト AI（SUMMARIZE, TRANSLATE, SENTIMENT）
     │                                     ガバナンス（タグ、マスキング、Row Policy）
     │
     └── COPY FILES → 内部ステージ ──▶ Vision AI（COMPLETE multimodal）
                                        Document AI（TO_FILE が必要な場合）
```

**ベストプラクティス**: ガバナンス付き読み取りアクセスと、ステージ上の AI の読み取りには External Table を使用。`TO_FILE` がお使いのアカウントで失敗する場合、または派生コピーが必要な場合だけ、COPY FILES で内部ステージにコピー。

### 判断フローチャート

```
Q: データは FSx for ONTAP に残す必要がある？
├── YES → AWS_ACCESS_POINT_ARN 付きのステージの External Table
│         Q: 画像や PDF に AI を使う必要がある？
│         ├── YES → そのステージで TO_FILE を使い、AI_COMPLETE / AI_PARSE_DOCUMENT
│         │         （2027-01-02 に動作。お使いのアカウントで TO_FILE が失敗するときだけ、COPY FILES で内部ステージへ）
│         └── NO → External Table で十分（テキスト AI は直接動作）
│
└── NO → COPY INTO で内部テーブル
          Q: リアルタイムの鮮度が必要？
          ├── YES → Snowpipe（S3 バケットの場合）、またはスケジュールした COPY INTO（FSx for ONTAP の S3 Access Points の場合）
          └── NO → スケジュールしたバッチの COPY INTO
          Q: 自動エンリッチメントが必要？
          └── YES → 内部テーブルを元にした Dynamic Table（External Table は元にできない）
          Q: 他のエンジンからも読む必要がある？
          └── YES → 標準 S3 の外部ボリューム上の Managed Iceberg Table
                    （Athena は Glue 経由で読めた。Databricks は 2027-01-03 にカタログのフェデレーションで読めた）
          Q: パートナーやサプライヤーとデータを共有する？
          └── YES → Snowflake Data Sharing
```

### コスト比較

| パターン | FSx ストレージ | Snowflake ストレージ | Snowflake コンピュート | 合計コスト |
|---|---|---|---|---|
| External Table のみ | ✅（既存） | なし | クエリ時間のみ | 💰 最小 |
| COPY INTO（全量） | ✅（既存） | + 全量コピー | クエリ + COPY 時間 | 💰💰💰 最大 |
| ハイブリッド（External + 選択的 COPY） | ✅（既存） | + 画像のみ | クエリ + 選択的 COPY | 💰💰 中程度 |

### AI レディネススコア

| パターン | ガバナンス | 性能 | AI 機能 | コスト | 運用容易性 | 総合 |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **External Table のみ** | ★★★★☆ | ★★☆☆☆ | ★★★★☆ (テキスト AI 直接) | ★★★★★ | ★★★★☆ | **4.0** |
| **COPY INTO（全量）** | ★★★★★ | ★★★★★ | ★★★★★ (全 AI) | ★★☆☆☆ | ★★★☆☆ | **3.8** |
| **ハイブリッド（External + Vision 用 COPY）** | ★★★★☆ | ★★★☆☆ | ★★★★★ (全 AI) | ★★★★☆ | ★★★☆☆ | **3.8** |

- **ガバナンス**: Tag-based masking、Row Policy、監査証跡
- **性能**: クエリレイテンシ、最適化機能
- **AI 機能**: 回避策なしで動作する Cortex 関数の数
- **コスト**: ストレージ効率（重複回避）
- **運用容易性**: セットアップとメンテナンスの手間

> **スコアリング方法論**: 各次元は本リポジトリの結果に基づき著者が評価。AWS または Snowflake の公式アセスメントではありません。スコアは 1 つのテスト環境の結果で、2027-01-02 の再テスト（Snowflake Enterprise、ap-northeast-1）の後に再評価していません。

> **スコアの使い方**: Overall スコアをパターン選択の出発点として使用。4.0 以上はガバナンス付き本番ワークロードに適合。3.5〜3.9 はトレードオフを評価した上で利用可能。

**パターン選択ガイド:**
- **External Table のみ**（4.0）: データが FSx に残る必要があり、テキストベース AI で十分な場合
- **COPY INTO（全量）**（3.8）: 最大性能、Time Travel、Vision AI が必要な場合
- **ハイブリッド**（3.8）: データ残留要件と全 AI 機能の両方が必要な場合

### 業種別推奨パターン

| 業種 | 推奨パターン | 根拠 | PoC 成功基準 |
|---|---|---|---|
| **製造業** | External Table + PARSE_DOCUMENT (OCR) | データは FSx に残留。検査画像をその場で処理 | OCR が 10 枚以上の検査画像から各 10 秒以内にテキスト抽出 |
| **金融サービス** | ハイブリッド（External Table + Cortex Search 用 COPY INTO） | コンプライアンスで FSx にデータ残留必須。RAG には内部テーブルが必要 | Cortex Search が関連コンプライアンス文書を 500ms 以内に返却 |
| **医療** | External Table + SnapLock | PHI は管理されたストレージから出してはならない。不変の監査 | External Table への SELECT がガバナンスタグ付きで成功 |
| **メディア / エンタメ** | External Table + COPY FILES (Vision AI) | 大容量メディアファイルは FSx に残留。AI 用に選択的ステージング | Vision AI がステージングパス経由で画像内容を正しく記述 |
| **汎用分析** | COPY INTO（全量） | 最大クエリ性能。データ重複は許容 | 代表的データセットで COPY INTO が 10 秒以内に完了 |

### リファレンス

- [Snowflake External Tables](https://docs.snowflake.com/en/user-guide/tables-external)
- [COPY INTO table](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table)
- [COPY FILES](https://docs.snowflake.com/en/sql-reference/sql/copy-files)
- [Directory Tables](https://docs.snowflake.com/en/user-guide/data-load-dirtables)
- [Time Travel](https://docs.snowflake.com/en/user-guide/data-time-travel)

## 非構造化データ対応

| フォーマット | アクセス方法 | ユースケース |
|------------|------------|------------|
| 画像 (JPEG, PNG, TIFF) | GET_PRESIGNED_URL / BUILD_SCOPED_FILE_URL | サムネイル生成、ML 推論、品質検査 |
| 動画 (MP4, MOV) | GET_PRESIGNED_URL | ストリーミング、フレーム抽出 |
| ドキュメント (PDF, DOCX) | GET_PRESIGNED_URL / Snowpark File Access | テキスト抽出、RAG、文書処理 |
| 音声 (WAV, MP3) | GET_PRESIGNED_URL | 文字起こし、音声分析 |
| バイナリ / アーカイブ | GET_PRESIGNED_URL | ダウンロード、転送 |

**非構造化データへのアクセス方法:**
1. **Directory Table** — ファイルのメタデータ（パス、サイズ、更新日時）をカタログとして管理
2. **GET_PRESIGNED_URL()** — アプリケーション向けの期限付きダウンロード URL を生成
3. **BUILD_SCOPED_FILE_URL()** — Snowflake 経由のセキュアな URL を生成
4. **Snowpark File Access** — UDF/UDTF 内でファイルを直接処理（要検証）

```sql
-- Directory Table を有効化してファイルカタログとして使用
ALTER STAGE fsxn_stage SET DIRECTORY = (ENABLE = TRUE);
ALTER STAGE fsxn_stage REFRESH;

-- ファイルカタログをクエリ
SELECT RELATIVE_PATH, SIZE, LAST_MODIFIED FROM DIRECTORY(@fsxn_stage);

-- ダウンロード URL を生成（1時間有効）
SELECT GET_PRESIGNED_URL(@fsxn_stage, 'images/photo001.jpg', 3600);
```

> **注意**: FSx for ONTAP S3 AP は S3 Event Notifications をサポートしていないため、AUTO_REFRESH は使用できません。`ALTER STAGE REFRESH` を手動または Snowflake Task でスケジュール実行してください。

## ONTAP の価値

| ONTAP 機能 | Snowflake へのメリット | リファレンス |
|---|---|---|
| **FlexCache** | リージョン/拠点間でデータをキャッシュし低遅延の Snowflake アクセスを実現。WAN 帯域を削減 | [FlexCache ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html) |
| **SnapLock / Tamperproof Snapshot** | コンプライアンス向け不変データ保護 — 管理者権限でも保持期間中は削除不可 | [SnapLock on FSx](https://netapp.com/blog/snaplock-on-amazon-fsx-ontap/) |
| **ARP/AI** | AI によるランサムウェア検知。分析データへの被害拡大前に自動スナップショット | [ARP on FSx](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/ARP.html) |
| **FlexClone** | 本番データを使った即時ステージング環境（ゼロコピー） | [FlexClone ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/managing-volumes.html) |
| **Snapshot** | Snowflake Time Travel 保持期間を超えたデータ復旧。データパイプラインのバージョン管理 | [Snapshot ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/snapshots-ontap.html) |
| **FabricPool** | 過去パーティションの S3 自動階層化（Snowflake クエリに透過的） | [FabricPool ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/fabricpool.html) |
| **ストレージ効率化** | 重複排除 + 圧縮 + コンパクションでファイルデータを最大 65% 削減 | [ストレージ効率](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/storage-efficiency.html) |
| **SnapMirror** | Snowflake レプリケーションと DR 向けクロスリージョンデータ可用性 | [SnapMirror ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/scheduled-replication.html) |
| **マルチプロトコル** | NFS（取り込み）+ SMB（Windows ユーザー）+ S3 AP（Snowflake）— 同一データ、コピー不要 | [マルチプロトコル](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/supported-fsx-clients.html) |
| **FPolicy** | NFS と SMB の書き込みのファイル変更イベント（AWS 側の確認で 0.3 秒の通知を測定）。同じセッションで、S3 access point 経由の書き込みはイベントを発生させなかった | [FPolicy ドキュメント](https://docs.netapp.com/us-en/ontap/nas-audit/fpolicy-config-types-concept.html) |

## ガバナンス & AI/ML ガイド

| ガイド | 説明 |
|---|---|
| [Analytics & AI デモガイド](ai-demo-guide.md) | 分析 & AI 機能（Cortex AI、OCR、Vision）、業界別ユースケース、ONTAP 価値 |
| [内部テーブル取り込みガイド](internal-table-ingestion-guide.md) | COPY INTO が必要なケース — 機能利用可否マトリクス（External vs Internal Table）、取り込みパターン、二重管理の課題 |
| [Cortex Search、ML の境界、PoC の質問](cortex-search-and-readiness-notes.md) | 読み込んだデータへの Cortex Search の SQL、ML の境界、事前確認の質問、停止条件 |
| [ガバナンス: タグとデータ保護](ai-demo-guide.md#ガバナンスタグとデータ保護) | Tag-based masking、Row Access Policy、エディション要件 |
| [ガバナンス: ファイルレベルアクセス制御](ai-demo-guide.md#ファイルレベルのアクセス制御-ontap-ネイティブレイヤー) | ONTAP デュアルレイヤー認可、FPolicy、コンシューマーごとの S3 AP 分離 |
| [統合: ONTAP × Snowflake タグ](ai-demo-guide.md#統合-ontap-ファイルレベル制御--snowflake-タグガバナンス) | 組み合わせガバナンスマトリクス、設計パターン、フロー図 |

## Snowpipe & 取り込みフォーマット

### Snowpipe 対応フォーマット

| フォーマット | Snowpipe | COPY INTO | External Table | 備考 |
|---|:---:|:---:|:---:|---|
| CSV | ✅ | ✅ | ✅ | デリミタ、ヘッダー、エンコーディングオプション |
| JSON | ✅ | ✅ | ✅ | ネスト、半構造化 |
| Parquet | ✅ | ✅ | ✅ | カラムプルーニング、述語プッシュダウン |
| Avro | ✅ | ✅ | ✅ | スキーマ進化対応 |
| ORC | ✅ | ✅ | ✅ | 読み取り専用 |
| XML | ✅ | ✅ | ✅ | ネイティブサポート |

**Snowpipe/COPY INTO で直接サポートされないフォーマット（代替手段が必要）:**

| フォーマット | 代替方法 | 考慮事項 |
|---|---|---|
| 画像 (JPEG, PNG, TIFF) | Directory Table + GET_PRESIGNED_URL / PARSE_DOCUMENT (OCR) | Cortex AI でテキスト抽出。Vision AI は COPY FILES 回避策経由 |
| 動画 (MP4, MOV) | Directory Table + GET_PRESIGNED_URL → 外部処理 | CloudFront 経由ストリーミングまたは外部フレーム処理 |
| 音声 (WAV, MP3) | Directory Table + GET_PRESIGNED_URL → 文字起こしサービス | 外部 ASR（Bedrock, Whisper）または将来の AI_TRANSCRIBE |
| ドキュメント (PDF, DOCX) | PARSE_DOCUMENT（ステージ上で直接） | OCR/LAYOUT モードで FSx for ONTAP S3 AP から直接テキスト抽出 |
| バイナリ / アーカイブ | GET_PRESIGNED_URL → 外部処理 | ダウンロードして Snowflake 外で処理 |
| DB エクスポート | Snowpark UDF でカスタムパース | SQL/dump フォーマットを構造化データにパース |

### FSx for ONTAP 向けデータ取り込み代替手段（Snowpipe が利用不可の場合）

FSx for ONTAP S3 AP は S3 Event Notifications をサポートしないため、標準 Snowpipe 自動取り込みは利用不可。以下の代替手段を使用:

| 方法 | 説明 | レイテンシ | 複雑さ | リファレンス |
|---|---|---|---|---|
| **FPolicy → Lambda → SNS → Snowpipe** | FPolicy が NFS と SMB のファイル変更を検知 → Lambda が SNS 通知送信 → Snowpipe REST API がロードをトリガー。設計のみ: AWS 側の部分を確認し、Snowflake 側は端から端まで実行していない。access point 経由で書かれたファイルは対象外 | 未測定（端から端まで） | 中 | [FPolicy ドキュメント](https://docs.netapp.com/us-en/ontap/nas-audit/fpolicy-config-types-concept.html) |
| **Snowflake Task + COPY INTO** | スケジュール Task が定期的にステージから COPY INTO を実行 | 分（設定可能） | 低 | [Tasks ドキュメント](https://docs.snowflake.com/en/user-guide/tasks-intro) |
| **Snowflake Task + ALTER STAGE REFRESH** | スケジュール Task が Directory Table メタデータを更新 | 分 | 低 | [Tasks ドキュメント](https://docs.snowflake.com/en/user-guide/tasks-intro) |
| **External function + Lambda** | Snowflake が Lambda を呼び出して新規ファイルを確認 | オンデマンド | 中 | [External functions](https://docs.snowflake.com/en/sql-reference/external-functions) |
| **AWS Glue → Snowflake** | Glue が FSx for ONTAP S3 AP から読み取り → コネクタ経由で Snowflake に書き込み | 分 | 中 | [Glue + FSx チュートリアル](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/tutorial-transform-data-with-glue.html) |
| **Snowpipe REST API（手動トリガー）** | アプリケーションがファイルリスト付きで Snowpipe REST API を呼び出し | 秒 | 低 | [Snowpipe REST](https://docs.snowflake.com/en/user-guide/data-load-snowpipe-rest-overview) |

> **FPolicy スループットに関する注意**: FPolicy は NFS/SMB I/O パスに最小限のレイテンシを追加します（パススルーモードで通常 1 操作あたり <1ms）。ただし、高頻度ファイル書き込みワークロード（毎秒数千ファイル）では、本番デプロイ前に FSx for ONTAP ファイルシステムへのスループット影響を検証してください。

**最初に選ぶパターン:** 下の Task を使うパターンです。2027-01-02 に実行し、1 分のスケジュールで新しいファイルが 59 秒後に見えました。FPolicy のパターンは、NFS または SMB のクライアントがファイルを書く場合に限り使えます。

**Task を使うパターン（FPolicy なし）:**
```
Snowflake Task（たとえば 1 分ごと）──▶ COPY INTO from @fsxn_stage
                                      │
                                      └── ロード済みファイルを自動追跡（COPY 履歴）
```

## クイックスタート

```bash
# 1. FSx for ONTAP S3 Access Point を作成（前提条件）
aws fsx create-and-attach-s3-access-point \
  --name snowflake-ap --type ONTAP \
  --ontap-configuration 'VolumeId=fsvol-xxx,FileSystemIdentity={Type=UNIX,UnixUser={Name=root}}'

# 2. CloudFormation で IAM ロールをデプロイ
cp params.example.json params.json  # 編集: S3AccessPointArn を設定
./deploy.sh

# 3. Snowflake で SQL スクリプトを実行 (01 → 09)
```

## 既知の制限事項

> ⚠️ **重要な前提**: Snowflake は External Stage のストレージバックエンドとして FSx for ONTAP S3 Access Point を公式にはサポート対象として文書化していません。本リポジトリの検証により、`AWS_ACCESS_POINT_ARN` パラメータを設定することで読み取り・ガバナンス操作が動作することを確認していますが、これは Snowflake の公式サポート対象外の構成です。本番利用の際は Snowflake サポートに確認することを推奨します。

以下の制限事項は、FSx for ONTAP S3 AP を Snowflake External Stage として使用した場合に観測されたものです:

1. **ListObjectsV2 のレイテンシ**: 5,000 オブジェクトまでで標準 S3 の 1.3〜1.4 倍、10,000 と 20,000 オブジェクトで 0.7 倍。以前の「数十秒〜数分」は再現しなかった。20,000 を超える規模は未測定
2. **Pre-signed URL**: AWS の API 対応表は `Presign` を Supported としており（2027-01-01 と 2027-01-02 に読みました。以前の版は「Not supported」）、`GET_PRESIGNED_URL()` は動作する URL を生成しました。URL は有効期限まで署名者の権限で使えるため、署名できる主体と有効期限を管理する。署名付き URL は Snowflake のクエリガバナンスを通りません
3. **S3 Event Notifications 非サポート（FSx for ONTAP S3 AP 側の制限）**: FSx for ONTAP S3 AP が S3 Event Notifications をサポートしないため、Snowpipe の自動取り込みトリガーが不可（Task を使う定期実行で代替。FPolicy は access point 経由の書き込みを検知しない）
4. **最大アップロードサイズ**: 50 GiB（Multipart Upload 対応）
5. **AUTO_REFRESH 不可**: S3 Event Notifications に依存するため利用不可。手動 REFRESH または Snowflake Task でスケジュール実行が必要
6. **TO_FILE / FILE データ型**: 2026-05 は旧関数がこのステージで "Remote file not found" を返しました。2027-01-02 は、`AWS_ACCESS_POINT_ARN` を付けたステージを `AI_COMPLETE` と `AI_PARSE_DOCUMENT` が直接読み、付けないステージでは同じエラーになりました。動作の節の注記を参照
7. **access point 上の外部ボリューム**: `SYSTEM$VERIFY_EXTERNAL_VOLUME` が `GS read after write validation failed: MD5 mismatch` で失敗し、21 バイトの検証用オブジェクトを残します。AWS は ETag が MD5 ダイジェストではないこと、conditional writes が非対応であることを記載しています。ETag が原因であることは確認できていません（[ログ](../../../../verification-pack/snowflake/evidence/2027-01-02/e-iceberg-log.md)）

## 利用者の前提確認質問

アーキテクチャパターンを決定するための質問:

1. **データレジデンシー**: データは FSx for ONTAP に残す必要がある？ Snowflake マネージドストレージにコピー可能？
   - FSx に残す → External Table パターン
   - コピー可 → COPY INTO で最大性能

2. **AI/ML 要件**: テキスト AI（要約、翻訳、OCR）が必要？ Vision AI（画像分析）が必要？
   - テキスト AI のみ → External Table（直接、コピー不要）
   - Vision AI 必要 → ハイブリッドパターン（External Table + 画像のみ COPY FILES）

3. **クエリ性能**: サブ秒のレスポンスが必要？ 秒レベルで許容可能？
   - サブ秒 → COPY INTO 内部テーブル（マイクロパーティション、クラスタリング）
   - 秒レベル → External Table（S3 AP レイテンシ）

4. **コンプライアンス制約**: データ移動を制限する規制要件（HIPAA, SOX, GDPR）がある？
   - あり → External Table + SnapLock + FPolicy 監査（データは FSx から出ない）
   - なし → 性能/コストのトレードオフで選択

5. **マルチプロトコルアクセス**: NFS/SMB ユーザーが Snowflake と同じデータにアクセスする必要がある？
   - あり → External Table（ゼロコピー、マルチプロトコル）
   - なし → どちらのパターンでも可
