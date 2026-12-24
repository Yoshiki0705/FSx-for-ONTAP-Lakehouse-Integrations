# AWS Glue Data Catalog Lineage と FSx for ONTAP S3 Access Points
🌐 [English](../en/glue-data-catalog-lineage.md)

## 概要

AWS Glue Data Catalog Lineage（2026-11-29 発表）は、ジョブや `CreateTable` 呼び出しが読み書きしたデータセットを記録し、そのグラフを `GetLineageNode` で返します。このページは、データセットが Amazon FSx for NetApp ONTAP（FSx for ONTAP）の S3 Access Points のエイリアスの先にある場合に何が起きるかを記録します。

2026-12-24 に `ap-northeast-1` で測定した結果です（[測定条件](#測定条件)を参照）。

1. `Location` が `s3://<アクセスポイントのエイリアス>/data/` の Glue テーブルに、リネージが付きました。`GetLineageNode` は、S3 ロケーションのデータセットノード（ソース識別子 `s3://<alias>/data`）、ジョブノード `glue_manual.<database>.<table>`、スキーマ付きのテーブルのデータセットノードを返しました。通常の S3 ロケーション文字列を持つ 2 つ目のテーブルも、同じ 3 ノードの形になりました。
2. `PostLineageEvent` は、エイリアスを入力データセットに指定した OpenLineage イベントを受け付けました（HTTP 200、エラーなし）。イベントは、`CreateTable` が作った S3 ロケーションのノードに結び付きました。
3. Athena エンジン v3、DuckDB エンジンの Athena、Glue 6.1 のジョブは実行していません。S3 バケットを作る手順が作業環境のガードに止められ、Athena の結果出力先もジョブの出力先もなかったためです。これらのエンジンについてこのページが述べる内容は、ドキュメントの記載だけに基づきます。

グラフが示すのは、テーブルがアクセスポイントのエイリアスの上に定義されたことです。データが FSx for ONTAP のボリュームにあることは示しません。ノードが持つのはエイリアスの文字列であり、ファイルシステム、SVM、ボリュームの情報ではありません。

## 対象読者

FSx for ONTAP のデータを S3 Access Points 経由で Glue、Athena、EMR、Spark に渡していて、新しいリネージ機能がその流れを表示するか、どのエンジンがリネージを出すか、グラフに何が出るかを知りたい方です。

## ドキュメント記載の挙動

この節は、[出典](#出典)に挙げた AWS ドキュメント（2026-12-24 に読んだ版）に基づきます。次の節以降で結果を報告したものを除き、実行して確かめていません。

| 項目 | ドキュメントの記載 |
|---|---|
| 自動取得 | Amazon EMR（emr-spark-8.2.0 以降）、AWS Glue ETL（6.1 以降）、Amazon SageMaker AI、Data Catalog に作られたテーブル |
| 読み取りのみ | データを読むだけのクエリ（例: `SELECT`）は取得されない |
| サポートマトリクスにないもの | Amazon Athena と Amazon Redshift はリネージの取得元として挙がっていない |
| `CreateTable` | テーブルの S3 または DynamoDB のロケーションからテーブルへのリネージ。ジョブノード名は `glue_manual.<database>.<table>`。更新でロケーションか列が変わったときだけ、リネージを再記録する |
| サードパーティ | Snowflake と Databricks Unity Catalog は AWS Glue クローラー、オープンソースの Spark・Airflow・dbt は OpenLineage トランスポート、自作コードは `PostLineageEvent` |
| フェデレーテッドテーブル、リソースリンク | リネージなし |
| 配信 | 非同期でベストエフォート。コンプライアンスの監査ログとして使わず、AWS CloudTrail と AWS Lake Formation の監査ログを使うと明記されている |
| テーブルの削除 | リネージは削除されない |
| 範囲 | アカウントとリージョンごとに 1 つのリネージグラフ。クロスアカウントは非対応 |
| 権限 | 送信側は `glue:PostLineageEvent`、読み取り側は `glue:GetLineageNode`。Lake Formation の権限ではリネージにアクセスできない |
| システムテーブル | イベントを `aws-catalog.lineage.events`（S3 Tables）へ出力する任意の設定。アカウント全体の設定で、今回は有効にしていない |
| 料金 | 出典のページに、リネージ単独の料金は見つからなかった。確認できていない |

## 測定条件

| 項目 | 値 |
|---|---|
| 日付とリージョン | 2026-12-24、ap-northeast-1 |
| ストレージ | 既存のファイルシステムと SVM 上に新規の FSx for ONTAP ボリュームを 1 つ、ファイルシステムユーザーを UNIX `root` にしたインターネット起点の S3 Access Point |
| データ | Snappy 圧縮の Parquet 1 ファイル、10,000 行、7 列。エイリアス経由の `PutObject` でアップロード |
| Glue テーブル | 外部テーブル、Parquet SerDe、`Location = s3://<alias>/data/` |
| 対照 | 同じ定義で `Location = s3://dd26g-ctrl-<epoch>/data/` の 2 つ目のテーブル。このバケットは作成していない（下記） |
| クライアント | boto3 1.45.8（`get_lineage_node`、`post_lineage_event`）。AWS CLI 2.38.3 にはこれらの操作がなかった |
| 識別子の形式 | `GetLineageNode` はテーブル ARN、ノード ID、ソース識別子を受け付ける |

対照は計画より弱くなりました。対照用のバケットを作れなかったため、対照のテーブルは `Location` が文字列にすぎない Glue のメタデータです。`CreateTable` はロケーションを読まないので、リネージ側がロケーションをアクセスポイントのエイリアスとして扱うかどうかには、対照が使えます。そのバケットからデータを読む動作については、何も示しません。

## FSx for ONTAP S3 Access Points での測定結果

ノード ID はマスクしています（`<node-s3>`、`<node-job-manual>`、`<node-job-event>`、`<node-table>`）。結果の再現にノード ID は要りません。

### アクセスポイントのエイリアスに対する CreateTable

`CreateTable` の 1〜2 分後に行った検索は、テーブル ARN、`aws://glue/<account>/<db>/<table>`、`glue_manual.<db>.<table>`、`<db>.<table>`、`s3://<alias>/data/` のすべてで `EntityNotFoundException` を返しました。その後の検索（下の `PostLineageEvent` を呼んだのと同じ分）で、テーブル ARN が引けました。対照のテーブルは、30 秒間隔の 3 回目のポーリング、つまり作成の 60〜90 秒後に ARN が引けました。アクセスポイント側のテーブルの正確な時間は測っていません。

テーブル ARN に対する `GetLineageNode` の返却:

| フィールド | 値 |
|---|---|
| `TypeName` | `DatasetLineageNode` |
| `Name` | `table/<database>/<table>` |
| `UpstreamNodes` | `<node-job-manual>` と `<node-job-event>` |
| Forms | 7 列の `DatasetSchema`、`DatasetLifecycleStateChange` = `CREATE` |

`<node-job-manual>` に対する `GetLineageNode` は、`SourceIdentifier` = `glue_manual.<database>.<table>`、`Description` は「Created by」に続く呼び出し元プリンシパル（引き受けたロール）の ARN、`UpstreamNodes` = `<node-s3>` を返しました。`<node-s3>` に対しては、`SourceIdentifier` = `s3://<alias>/data`（末尾のスラッシュなし）、`Name` = `data`、空の Dataset フォーム `{}` を返しました。ノードが持つのはエイリアスの文字列だけです。対照のテーブルも同じ形になり、`SourceIdentifier` は `s3://dd26g-ctrl-<epoch>/data` でした。

### エイリアスを名指しした PostLineageEvent

ジョブ `dd26g` / `ap_alias_probe`、入力の namespace `s3://<alias>`・name `data`、出力の namespace `arn:aws:glue:ap-northeast-1:<account>`・name `table/<database>/<table>` を持つ `COMPLETE` の run イベントは、本文なしの HTTP 200 を返しました。イベントの後、`<node-s3>` は 2 つのジョブノードを下流に持ち、テーブルノードは 2 つを上流に持ちました。イベントはドキュメントが S3 データセットに示す namespace と name の形式を使ったので、`CreateTable` が作ったノードに結び付き、2 つ目のノードは現れませんでした。エイリアスは拒否も書き換えもされませんでした。

### テーブル削除後の状態

2 つのテーブルを削除した後、テーブルノードに `GetLineageNode` をもう一度呼びました。同じ上流ノードのまま引けました。テーブルを削除してもリネージが残るというドキュメントの記載と一致します。テスト実行が作ったノードは、アカウントとリージョンに残ります。ノードを削除する操作は見つかりませんでした。

## 未実施の項目

理由は、作業環境で止められた、または対象外、のどちらかで示します。

| 項目 | 理由 | 代わりに読むもの |
|---|---|---|
| アクセスポイントのテーブルからの Athena エンジン v3 の CTAS | 作業環境で止められた: Athena の結果出力先のバケット作成がガードに拒否された | サポートマトリクスに Athena はなく、リネージは出ない見込み。観測はしていない |
| DuckDB エンジンの Athena | 作業環境で止められた: 同じ理由 | 同上 |
| エイリアスを読みバケットへ書く Glue 6.1 ジョブ | 作業環境で止められた: 出力用のバケットがない | Glue 4.0 でのエイリアス経由の読み取りは [glue-etl の記録](../../verification-pack/glue-etl/evidence/2026-05-23/evidence-record.yaml)にある。リネージは 6.1 以降が必要で、今回は Spark のリネージイベントを取得していない |
| システムテーブル `aws-catalog.lineage.events` | 対象外: アカウント全体の設定 | ドキュメントのみ |
| Snowflake と Databricks のクローラー | 対象外 | 次の節 |

Athena と Glue ジョブの手順を実行していないため、このページは、どちらかがアクセスポイントに対してリネージを出す、または出さないと主張しません。Athena は出ないという唯一の否定的な見込みは、ドキュメントのサポートマトリクスによるものです。

検索メモ: `PostLineageEvent` と `GetLineageNode` は、検索した 15 の兄弟リポジトリに一致がありません。それらはアクセスポイント経由の読み書きを扱い、リネージは扱いません。 <!-- spoke-checked: aws-service -->

## サードパーティカタログ接続（ドキュメント調査のみ）

今回は実行していません。AWS のページは 2 つの経路を説明しています。

- **Snowflake**: `SNOWFLAKE` 接続のクローラーがクエリ履歴とアクセス履歴を読みます（Enterprise Edition 以上）。初回は直近 7 日を収集します。一時テーブルと、Python・Java・Scala のコードからのリネージは取得されません。
- **Databricks Unity Catalog**: `DATABRICKS` 接続のクローラーが、SQL ウェアハウス経由で `system.access.table_lineage` と `system.access.column_lineage` を読みます。初回は直近 7 日を収集し、以降は現在時刻の 2 時間前までを対象にします。

FSx for ONTAP S3 Access Points 上のレイクハウスでは、これらのクローラーが送るのは Snowflake や Databricks が記録した内容です。そこのテーブルがアクセスポイント上の外部ロケーションを裏に持つ場合、ノード名はそれらのシステムが記録したものになります。その形は確認していません。

## 再現手順

1. テスト用ボリュームにインターネット起点の S3 Access Point を作り、`data/` の下に Parquet ファイルをアップロードします。
2. Glue データベースと、`Location = s3://<alias>/data/` のテーブルを作ります。通常の S3 ロケーションの 2 つ目のテーブルも作ります。
3. テーブル ARN（`arn:aws:glue:<region>:<account>:table/<db>/<table>`）で `GetLineageNode` を呼びます。グラフは非同期に作られるため、数分間リトライします。
4. テーブルの `UpstreamNodes` をたどり、`glue_manual.<db>.<table>` のジョブノード、続いて S3 のデータセットノードを確認します。
5. 任意で、OpenLineage の run イベントを `PostLineageEvent` で送り、S3 ノードの下流にジョブが 2 つ付くことを確認します。
6. テーブル、データベース、アクセスポイント、ボリュームを削除します。リネージのノードは残ります。

使った権限は `glue:GetLineageNode`、`glue:PostLineageEvent`、Glue のテーブル操作です。

## 出典

2026-12-24 に読みました。

- [How lineage capture works](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-how-it-works.html)
- [Data lineage support matrix](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-support-matrix.html)
- [Lineage for AWS Glue Data Catalog tables and crawlers](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-crawlers-mv.html)
- [Lineage for AWS Glue ETL jobs](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-glue-etl.html)
- [Querying lineage with the lineage APIs](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-query-api.html)
- [Publishing data lineage programmatically](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-publish-api.html)
- [Considerations](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-considerations.html)
- [Troubleshooting data lineage](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-troubleshooting.html)
- [Lineage from Snowflake](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-snowflake.html)
- [Lineage from Databricks Unity Catalog](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-databricks.html)
- [GetLineageNode API reference](https://docs.aws.amazon.com/glue/latest/webapi/API_GetLineageNode.html)

測定記録: [`evidence-record.yaml`](../../verification-pack/glue-lineage/evidence/2026-12-24/evidence-record.yaml)
