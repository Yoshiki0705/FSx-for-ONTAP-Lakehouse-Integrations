# Snowflake README の Databricks 記述の更新案（提示のみ、第 2 版）
Snowflake 側のブランチがマージされた後に、別の PR で `integrations/snowflake/README.md` と `docs/ja/README.md` へ反映する。このブランチでは Snowflake のファイルを編集していない。行番号はマージ後に変わるので、引用の文と見出しで場所を指す。文案のリンクは Snowflake の README の位置からの相対パスで、`(LINK: <パス>)` の形で書いてある。反映するときは `LINK: ` を外す。

第 2 版での変更: レビューで指摘された 4 つの必須の修正を入れた。セッションポリシーの記述を残すこと、測定条件を書くこと、「すべて 403」をやめること、Iceberg の経路を名指しすることである。あわせて、汎用バケットの Access Point を使った対照（FSx for ONTAP に固有でない）と、Glue の外部カタログ、Genie の結果を反映した。

## 1. 比較の文（見出し「For customers comparing Snowflake and Databricks for NAS data」）

EN:
```markdown
In a 2026-05 test, Snowflake read an FSx for ONTAP S3 Access Point once the external stage (the Snowflake object that points at a storage location) carried the access point ARN in `AWS_ACCESS_POINT_ARN`. On 2027-01-02 this was re-measured on both sides. In Databricks (Trial account on AWS; Unity Catalog metastore and Serverless SQL warehouse in us-west-2; access point in ap-northeast-1 with a UNIX-type file system user; one run per operation), an External Location and External Volume on the access point alias were created, and the four reads tried (`LIST`, `read_files`, `list_files`, `to_file`) failed with authorization errors, `LIST` and `read_files` with HTTP 403. The AWS error said no session policy allowed the request, and the CloudTrail `AssumeRole` record showed that the session policy Unity Catalog attached names the alias as a bucket ARN. An access point on a general purpose S3 bucket was denied the same way, so this is not specific to FSx for ONTAP ([evidence](LINK: ../../verification-pack/databricks/evidence/2027-01-02/b-c-d-log.md), [BLK-001](LINK: ../../docs/en/blocker-tracker.md#blk-001-uc-credential-vending-does-not-authorise-s3-ap-reads)).

The two products differ in what a user can set. Snowflake has a stage property that takes the access point ARN. On Databricks, no field naming an access point was found on the External Location creation screen, in the Databricks CLI `external-locations create` options, or on the External Location documentation page (checked 2027-01-02; other Databricks pages were not read). Neither configuration is described in the vendor documentation that was read: the Snowflake path is a tested configuration, not a documented one, and the Databricks path is not readable in these tests. Choose by where your governance and compute already live, and test in your own environment.
```

JA:
```markdown
2026-05 のテストでは、Snowflake の外部ステージ（保存場所を指す Snowflake のオブジェクト）に `AWS_ACCESS_POINT_ARN` で access point の ARN を付けると、FSx for ONTAP の S3 Access Point を読み取れました。2027-01-02 に両方を測り直しました。Databricks（AWS 上の Trial アカウント。Unity Catalog のメタストアと Serverless SQL Warehouse は us-west-2、access point は ap-northeast-1 で、ファイルシステムのユーザーは UNIX 型。操作ごとに 1 回）では、access point の別名に対する External Location と External Volume は作成できました。試した 4 つの読み取り（`LIST`、`read_files`、`list_files`、`to_file`）は認可エラーで失敗し、`LIST` と `read_files` は HTTP 403 を返しました。AWS のエラーは、どのセッションポリシーもその要求を許可していないと示しました。CloudTrail の `AssumeRole` の記録では、Unity Catalog が付けたセッションポリシーが、別名をバケット名とした ARN で書かれていました。汎用 S3 バケットの access point でも同じように拒否されたので、FSx for ONTAP に固有の挙動ではありません（[検証記録](LINK: ../../../../verification-pack/databricks/evidence/2027-01-02/b-c-d-log.md)、[BLK-001](LINK: ../../../../docs/ja/blocker-tracker.md)）。

利用者が設定できる項目に違いがあります。Snowflake には、access point の ARN を渡すステージのプロパティがあります。Databricks では、External Location の作成画面、Databricks CLI の `external-locations create` のオプション、External Location の文書のページに、access point を指定するフィールドは見つかりませんでした（2027-01-02 に確認。他の Databricks の文書は読んでいません）。読んだベンダーの文書は、どちらの構成も記載していません。Snowflake の経路はテストで動いた構成で、文書化された構成ではありません。Databricks の経路は、このテストでは読めませんでした。ガバナンスとコンピュートが今どこにあるかで選び、ご自身の環境で確かめてください。
```

## 2. 標準 S3 ステージングの補足（見出し「Note (Databricks via standard-S3 staging)」）

EN:
```markdown
With Databricks, copying the files to a general purpose S3 bucket and registering that bucket in Unity Catalog made `ai_query` (image), `ai_parse_document`, `FILE EXTERNAL`, `ai_classify`, `ai_analyze_sentiment`, `ai_gen` and Genie work (re-measured 2027-01-02; Serverless SQL warehouse in us-west-2, bucket in ap-northeast-1). One model name from the earlier test, `databricks-claude-3-7-sonnet`, was not in this workspace's model list and failed. In the Genie test, one question asked three times returned the same SQL each time, and its total did not match the expected all-rows total (other wordings were not tried). See the [standard-S3 PoC](LINK: ../../docs/en/databricks-standard-s3-unstructured-poc.md).
```

JA:
```markdown
Databricks では、ファイルを汎用 S3 バケットへコピーし、そのバケットを Unity Catalog に登録すると、`ai_query`（画像）、`ai_parse_document`、`FILE EXTERNAL`、`ai_classify`、`ai_analyze_sentiment`、`ai_gen`、Genie が動作しました（2027-01-02 に再測定。Serverless SQL Warehouse は us-west-2、バケットは ap-northeast-1）。以前のテストで使ったモデル名の 1 つ、`databricks-claude-3-7-sonnet` は、このワークスペースのモデル一覧になく、失敗しました。Genie は 1 つの質問に 3 回とも同じ SQL を返し、その合計は全行の合計（期待値）と違いました（別の言い回しは試していません）。[標準 S3 の PoC](LINK: ../../../../docs/ja/databricks-standard-s3-unstructured-poc.md) を参照してください。
```

## 3. 表の「Databricks not tested」（「Open format for multi-engine access」の行）

表のセルには 1 つの事実だけを置き、経路とエラーは検証記録へ送る。

EN:

```markdown
"Databricks: the Parquet data file was readable through a Unity Catalog External Location; reading it as an Iceberg table failed on the three paths tried, including a Glue foreign catalog (2027-01-02, [evidence](LINK: ../../verification-pack/databricks/evidence/2027-01-02/b-c-d-log.md))"
```

JA:

```markdown
「Databricks: Parquet のデータファイルは Unity Catalog の External Location から読めた。Iceberg テーブルとしての読み取りは、Glue の外部カタログを含む、試した 3 経路で失敗した（2027-01-02、[検証記録](LINK: ../../../../verification-pack/databricks/evidence/2027-01-02/b-c-d-log.md)）」
```

検証記録には、経路ごとのエラー（`MANAGED_ICEBERG_OPERATION_NOT_SUPPORTED`、`iceberg is not a valid Spark SQL Data Source`、Glue のテーブルを Hive として扱う `Failed to instantiate org.apache.hadoop.mapred.FileInputFormat`）と、Glue のテーブルを手作業で登録したことが原因の可能性を書いてある。README には「Databricks は Iceberg を読めない」と取られる書き方をしない。

## 4. JA README の誤り（見出し「サポート確認済み（2026年5月）」の段落）

「FSx for ONTAP → Snowflake Managed Iceberg → Databricks/Athena/EMR からの読み取りが可能になります」は、次の 3 点で記録と合わない。
- Managed Iceberg の保存先は標準 S3 で、FSx for ONTAP ではない（Snowflake 側の記録）。
- Databricks は、上の 3 のとおり、テーブルとして読めなかった。
- EMR について、本リポジトリの記録（`verification-pack/athena-iceberg/`、`verification-pack/iceberg/`）は、Access Point 上や S3 Tables の Iceberg を EMR Serverless で扱ったもので、Snowflake の Managed Iceberg を EMR で読んだ記録ではない。FSx-for-ONTAP-Adoption-Playbook の[所在マップ（7d4e036）](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/7d4e0361541555853069146d145b4eeade453b54/docs/ja/reference/verification-evidence-locator.md)も、EMR の読み取りをこのリポジトリの互換性マトリクスへ案内するだけである。<!-- spoke-checked: aws-service -->

案: 「標準 S3 の外部ボリュームに置いた Managed Iceberg Table を、Athena から Glue のテーブル経由で読めました。Databricks は、試した 3 経路ではテーブルとして読めませんでした。EMR では試していません。」

EN の README に同じ文があるかは、Snowflake 側のブランチで確認されていない。マージ後に両方を検索し、片方にだけあれば EN/JA の不一致も同じ PR で直す。
