# Amazon FSx for NetApp ONTAP の S3 Access Points 上の DuckDB: 設計と運用

🌐 [English](../en/duckdb-design-and-operations.md) | **日本語**

Amazon FSx for NetApp ONTAP（FSx for ONTAP）のデータに対して、S3 Access Points 経由で DuckDB SQL（Athena の DuckDB エンジン、DuckDB の Athena 拡張、Lambda や EC2 上の DuckDB）を動かす予定のデータエンジニアとプラットフォームアーキテクト向けです。動かす場所、他の負荷への影響、費用、運用を決めるための内容です。このページの元になった実行は、使い捨てボリューム上の 144 KB の Parquet ファイル 1 つに対するものです（[実測したこと、文書にあること、測っていないこと](#実測したこと文書にあること測っていないこと)を参照）。数値は機能の確認結果であり、容量の見積もりには使えません。

用語: 「エンジンバージョン 3」は、DuckDB ではない Athena SQL エンジンです。「プレビュー」は、Amazon Athena powered by DuckDB について AWS が文書に記載している状態です（一般提供は 2027 年の予定と発表）。AWS ドキュメントは 2026-12-25 に読みました。

## DuckDB の経路の選択

| 経路 | 選ぶ場合 | 選ばない場合 |
|---|---|---|
| Athena の DuckDB エンジン（プレビュー） | アクセスポイントのエイリアスをロケーションに持つ Glue テーブルに、デプロイするコードなしでサーバーレス SQL を使いたい | テーブルが Delta Lake、Hudi、ORC、パーティションプロジェクション、または Lake Formation に登録されたロケーション。`OPTIMIZE`、`VACUUM`、`MERGE INTO` が必要。本番ワークロード（AWS は一般提供までエンジンバージョン 3 に残すよう案内） |
| DuckDB の Athena 拡張 | ノートブックやノート PC で DuckDB SQL を使い、重い処理は Athena に任せたい | Lake Formation が提供する制御が必要（[セキュリティ上の位置づけ](#セキュリティ上の位置づけ)を参照） |
| Lambda や EC2 上の DuckDB | データの近くの小さな関数、独自コード、Glue テーブルなしの `COPY ... TO` での書き戻しが必要 | スキャンが大きい、または繰り返す（[ライブのボリュームとコピーの選択](#ライブのボリュームとコピーの選択)を参照）。処理が 1 台に収まらない |

関連ページ: [エンジン選択ガイド](engine-selection-guide.md)、[統合の README](../../integrations/duckdb/docs/ja/README.md)。

## ライブのボリュームとコピーの選択

アクセスポイントは、NFS や SMB のクライアントが使うのと同じボリュームを読みます。AWS は、S3 API でファイルシステムに流せるスループットと 1 秒あたりのリクエスト数は、ファイルシステムのプロビジョンドスループットで決まると記載しています（[AWS ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/accessing-data-via-s3-access-points.html)、2026-12-25 に確認）。つまり、分析のスキャンは本番のクライアントと 1 つのスループットを分け合います。

| 状況 | 選ぶもの | 理由 |
|---|---|---|
| アドホックで小さなスキャン、余裕を測定済み、データの更新が少ない | ライブのボリューム | コピー不要、最新のデータ |
| 大きい、または繰り返すスキャン。NFS/SMB の書き込みがある | 別のボリュームまたはファイルシステムに、専用のアクセスポイントを付けたコピー（DataSync、FlexClone、SnapMirror で作成） | スループットを分離でき、安定した状態を読める |
| NFS/SMB から書く、複数ファイルにまたがるテーブルのコミット | コミット後に取ったコピー | 書き込み中の読み取りは、途中までのデータを返すことがある（[S3 アクセスポイントの設計上の考慮事項](s3ap-design-considerations.md)） |

ライブのボリュームを初めてスキャンする前のサイズ見積もりです。

1. 1 クエリのスキャンバイト数 × 1 時間あたりのクエリ数を、3,600 で割って MB/s にする。
2. スループット容量から、NFS/SMB のピークの通信量を引いた値と比べる。どちらもファイルシステムの Amazon CloudWatch メトリクスで読む（[監視のドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/monitoring-cloudwatch.html)）。
3. エンジンに上限をかける: DuckDB の `SET threads`、Lambda の予約済み同時実行数、Athena ワークグループの DPU の範囲。
4. 最初のスキャンはピーク外に行い、本番クライアントの遅延を見る。

ライブのボリュームには、さらに 2 点あります。`read_parquet('s3://<alias>/dir/*.parquet')` と `glob()` は最初にディレクトリを列挙するため、クエリのたびに本番ボリューム上のそのディレクトリを列挙します。列挙するのは特定のプレフィックスにし、ルートは避け、ファイルは大きく、ディレクトリのファイル数は抑えます。FSx for ONTAP で列挙が遅くなるファイル数は、ここでは測っていません。`COPY ... TO` は最終的なキーに直接書きます。NFS や SMB のクライアントが同じディレクトリを読むなら、ステージング用のプレフィックスに書いて NFS 側でリネームするか、本番のクライアントが読まないディレクトリを出力に使います。S3 の PUT の最中に NFS の読み手が何を見るかは、試していません。

プロビジョンドスループット容量は、クエリの実行の有無にかかわらず課金されます。分析がファイルシステムを上限へ近づけるなら、増やした MBps の価格もクエリの費用に含めます。

未確認: SnapMirror のコピー先ボリュームや FlexClone ボリュームにアクセスポイントを付けられるか。どちらかを前提に設計する前に、[アクセスポイントの制限](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-point-for-fsxn-restrictions-limitations-naming-rules.html)を確認してください。測っていないこと（理由: 時間と予算）: DuckDB のスキャンが NFS クライアントの遅延に与える影響。すべての実行は、ほかの負荷がないファイルシステムで行いました。

## アイデンティティとネットワーク

- **ファイルシステムのアイデンティティ。** アクセスポイントごとに、IAM のアクセスポイントポリシーと、UNIX または Windows のファイルシステムユーザーが 1 つあります。IAM が許可した後は、そのユーザーのボリューム上の権限が、すべてのリクエストのファイルアクセスを決めます（[AWS ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/s3-ap-manage-access-fsxn.html)）。アイデンティティの種類はボリュームのセキュリティスタイルに合わせ、アクセスポイントに必要な最小の権限だけを与えます。このリポジトリの実行は使い捨てボリュームで UNIX の `root` を使いました。本番での選択ではありません。
- **ネットワークオリジン。** Internet-origin のアクセスポイントは、IAM が許可すればインターネットからのリクエストを受けます。VPC-origin のアクセスポイントは、その VPC からのリクエストだけを受けます。Athena には Internet-origin のアクセスポイントが必要で、ここでの DuckDB エンジンの測定はすべてそれを使いました。DuckDB エンジンでの VPC-origin のアクセスポイントは試していません。詳細は[互換性マトリクス](compatibility-matrix.md)にあります。
- **Lambda の配置。** このリポジトリの Lambda の実行は、関数を VPC の外に置きました。`template.yaml` は今も関数を VPC に接続する構成で、その実行ではデプロイしていません。VPC に接続した関数では、S3 ゲートウェイエンドポイントが Internet-origin のアクセスポイントへのアクセスを遮ることがあります（[ネットワーク](fsx-ontap-s3ap-networking.md)）。NAT Gateway か、VPC スコープのアクセスポイントと S3 インターフェイスエンドポイントを使います。VPC に接続した関数は、拡張のダウンロードのために外向きのインターネット通信も必要です（[Lambda の運用](#lambda-の運用)を参照）。

## テーブル形式とメンテナンス

- **Iceberg のフォーマットバージョン。** Athena は Iceberg v2 のテーブルを作ります。v3 のテーブルは読み書きできず、v3 へのアップグレードは一方向なので、アップグレードしたテーブルは Athena から問い合わせられなくなります（[AWS 規範ガイダンス](https://docs.aws.amazon.com/prescriptive-guidance/latest/apache-iceberg-on-aws/working-with-iceberg-tables-by-using-athena-sql-queries.html)、2026-12-25 に確認）。エンジンバージョン 3 が読む、またはメンテナンスするテーブルは v2 のままにします。このリポジトリが検証したのは v2 だけです。
- **delete が溜まる。** Athena の `UPDATE` と `DELETE` は position delete ファイルを書きます（merge-on-read）。以降のクエリは、それを毎回適用します。
- **メンテナンスは別の場所で実行する。** DuckDB エンジンは `OPTIMIZE`、`VACUUM`、スナップショットの期限切れ、孤立ファイルの削除、コンパクションをサポートしません（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/duckdb-considerations-limitations.html)）。`OPTIMIZE ... REWRITE DATA USING BIN_PACK` と `VACUUM` はエンジンバージョン 3 で実行するか、Glue Data Catalog のテーブルオプティマイザー（コンパクション、スナップショットの保持、孤立ファイルの削除。[AWS Glue ドキュメント](https://docs.aws.amazon.com/glue/latest/dg/table-optimizers.html)）を有効にします。エンジンバージョン 3 の `OPTIMIZE` と `VACUUM` は、アクセスポイント上のテーブルで実行しました（[証跡](../../verification-pack/athena-iceberg/evidence/2026-08-06/evidence-record.yaml)）。Glue のテーブルオプティマイザーは、アクセスポイントのロケーションに対して実行していません。
- **ファイルのレイアウトが DuckDB エンジンの請求額を決める。** 公開されている 1 件の測定（[出典](https://nttdocomo-developers.jp/entry/2026/12/24/090000_14)、2026-12-25 に確認。ここでは再現していません）では、東京の Iceberg v2 テーブル（データファイル約 1,500、position delete ファイル約 52,000）で、DuckDB エンジンは `OPTIMIZE ... BIN_PACK` の前に 1 クエリ約 100 秒（12 DPU）、後に約 1.8 秒でした。エンジンバージョン 3 は前が 4〜41 秒、後が 2〜3 秒でした。FSx for ONTAP のアクセスポイントでの同様の測定はなく、再現は予定していますが、ここでは主張しません。
- **ほかの読み手。** Athena エンジンがアクセスポイントに書いたテーブルを、DuckDB の `iceberg` 拡張で読む構成は実行していません。<!-- spoke-checked: aws-service (iceberg_scan を 15 の兄弟リポジトリで検索して該当なし。対象は DuckDB の拡張で、AWS のサービスではない) -->
- **復旧。** ボリューム単位の復元で、Iceberg のテーブルに修復が必要になることがあります。[復旧のセマンティクス](recovery-semantics.md)を参照してください。

## コストと制御

- **費用の式。** DuckDB エンジンの費用 = 使用した DPU × 実行秒 × 0.35 ÷ 3,600（USD。0.35 は[Athena の料金ページ](https://aws.amazon.com/athena/pricing/)の例の単価、2026-12-25 に確認）。ミリ秒単位で課金され、最小は 100 ミリ秒です。Athena はクエリごとに計算サイズを 1 つ選びます。サイズには 1 DPU と 4 DPU があり、東京の最大は 60 DPU です（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/duckdb-usage-and-costs.html)）。エンジンバージョン 3 はスキャンしたバイト数で課金されます。S3 のリクエスト、Glue Data Catalog のリクエスト、CloudWatch は別に課金されます。
- **ワークグループの上限。** `athena-execution-properties` の分類で `min-dpu-count` と `max-dpu-count` を設定します。`max-dpu-count` は 1 クエリの計算量の上限で、最小値は最低料金ではありません。`EnforceWorkGroupConfiguration` を `true` にすると、クライアント側の上書きが無視されます。
- **バイト数の打ち切りなし。** DuckDB のワークグループは `BytesScannedCutoffPerQuery` を受け付けますが、強制しません。DPU の上限と CloudWatch アラームを使います。
- **クォータ。** オンデマンドの DPU クォータはアカウントとリージョンごとで、DuckDB のクエリと Spark 3.5 のセッションで共有します。東京の既定は 60 DPU です（バージニア北部、オレゴン、アイルランドは 120）。エンジンバージョン 3 のクエリは数えません（[クォータ](https://docs.aws.amazon.com/athena/latest/ug/duckdb-quotas.html)）。キューのタイムアウトは 30 分、1 クエリの実行時間は 60 分で、どちらもプレビュー中は変更できません。
- **使用量の読み方。** `GetQueryExecution` の `Statistics` に `DpuConsumedInMillis`（DPU ミリ秒）と `DpuCount`（同時に動いた DPU のピーク。合計ではない）があります。どちらもクエリの完了後、数分間は返りません。プレビュー中は、同じクエリでも値が変わることがあります。このリポジトリの証跡の実行では DPU の値が返らなかったため、DuckDB エンジンの費用は測っていません。
- **Lambda。** 費用は GB 秒とリクエストです。条件は[エンジン選択ガイド](engine-selection-guide.md#コスト比較サマリ)にあります。

## 監視と対応手順

新しい DuckDB ワークグループは、既定でクエリのメトリクスを CloudWatch に出します。DuckDB のクエリでは `ProcessedBytes` は常に 0 なので、`DataScannedInBytes` を使います。ワークグループの DPU 使用量とクエリ数にアラームを置きます。Lambda は `Errors`、`Throttles`、`Duration`（関数のタイムアウトとの比較）にアラームを置きます。`template.yaml` にアラームはありません（[テンプレートやコードの変更が要る項目](#テンプレートやコードの変更が要る項目)を参照）。

クエリが以前よりはるかに遅いときの手順です。

1. `GetQueryExecution` を呼び、`DpuConsumedInMillis` と `DpuCount` を読む（なければ数分後にもう一度呼ぶ）。
2. テーブルのレイアウトを確認する: データファイルと delete ファイルの数。`$files` が返すのはデータファイルだけで、delete ファイルはスナップショットのサマリーに出る。
3. Iceberg のテーブルなら、エンジンバージョン 3 か Glue のテーブルオプティマイザーでコンパクションを実行し、クエリをもう一度実行する。
4. DPU の使用が `max-dpu-count` に張り付いているなら、クォータの範囲で上げる。キューが長いなら、Spark のセッションが DPU クォータを共有していないか確認する。
5. ボリュームのスループットが問題なら、ファイルシステムのスループット使用率を確認し、エンジンの同時実行数を下げる。

## セキュリティ上の位置づけ

- **Lake Formation。** DuckDB エンジンは、Lake Formation に登録されたロケーションのテーブルをサポートしません（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/duckdb-permissions.html)）。Lambda やノート PC 上の DuckDB は Lake Formation を呼びません。したがってこれらの経路では列と行のガバナンスは適用されず、アクセスはオブジェクト単位で、IAM、アクセスポイントポリシー、ファイルシステムユーザーが決めます。
- **パス指定の読み取り。** Athena の DuckDB エンジンは `read_parquet` で `s3://` のパスを直接読めます。この読み取りは Glue や Lake Formation のテーブル権限では制限されず、プリンシパルの S3 権限だけが制限します。
- **監査。** CloudTrail のデータイベントは既定で無効で、課金され、イベント履歴には出ません（[AWS ドキュメント](https://docs.aws.amazon.com/AmazonS3/latest/userguide/cloudtrail-logging-s3-info.html)）。Cyber Resilience リポジトリの測定では、FSx for ONTAP の S3 Access Points 経由の操作を、CloudTrail のデータイベントと ONTAP のファイルアクセス監査ログの両方で読めました（[測定結果](https://github.com/Yoshiki0705/FSx-for-ONTAP-Cyber-Resilience-Patterns/blob/51fa483/docs/en/forensics-measurement-results.md)）。Athena の DuckDB エンジンの呼び出しがそこに現れるか、どのアイデンティティで現れるかは、ここでは測っていません（理由: 時間）。Glue Data Catalog のリネージが記録するのはエイリアスの文字列で、ボリュームも読み手も特定できません（[リネージのページ](glue-data-catalog-lineage.md)）。
- **認証情報。** 自分で書く DuckDB のコードでは、キーを含む SQL 文ではなく、認証情報チェーン（`CREATE SECRET (TYPE s3, PROVIDER credential_chain)`）を使います。SQL 文はエラーメッセージやログに出ることがあるためです。Athena の DuckDB エンジンは DuckDB のシークレットを許可せず、クエリを実行したプリンシパルの認証情報を使います。
- **最小権限。** 既定は読み取り専用の操作だけにします。書き込み（`PutObject`、`DeleteObject`）は、書き戻しをする関数にだけ与えます。
- **クロスアカウント。** 他のアカウントのカタログは、DuckDB のワークグループではサポートされません。

## Lambda の運用

- **メモリとスレッド。** `handler.py` は `threads` を 4、`memory_limit` を 512 MB に設定します。Lambda の CPU の割り当てはメモリに比例します。1,024 MB の実行での使用量は最大 185 MB でした。両者を合わせて調整します。144 KB を超えるファイルは実行していません。
- **拡張のダウンロード。** `INSTALL httpfs` はコールドスタートのたびに拡張をダウンロードします（アクセスポイントでのコールドスタート 1,523〜1,647 ms のうち 1,172〜1,256 ms）。関数には外向きのインターネット通信が必要です。DuckDB の wheel（2.0.1）を固定しても、拡張のバージョンは固定されません。拡張をレイヤーに同梱すればダウンロードを避けられ、バージョンも固定できますが、実行していません。
- **認証情報の期限切れ。** `handler.py` はロールの一時認証情報を DuckDB の設定へ 1 回だけコピーし、接続をキャッシュします。一方、認証情報は実行環境の存続中に期限切れになります。`credential_chain` のシークレットなら更新されます（下の項目を参照）。
- **遅延。** アクセスポイントでのウォームのクエリは 50〜168 ms、通常の S3 バケットは 16〜53 ms でした（144 KB のファイル 1 つ、単発の実行）。原因は切り分けていません。

## プレビューのリスクとロールバック

- AWS は、一般提供までは本番ワークロードをエンジンバージョン 3 に残すよう案内しています。
- プレビュー中は、新しいワークグループの既定が DuckDB エンジンになることがあります。インフラのコードでエンジンを明示します。CloudFormation の `AWS::Athena::WorkGroup` で、`WorkGroupConfiguration.EngineVersion.SelectedEngineVersion` に、DuckDB のワークグループでは `DuckDB`、それ以外ではエンジンバージョン 3 の値を明示します。
- ロールバック: ワークグループのエンジンバージョンをエンジンバージョン 3 に戻し、クエリをもう一度実行します。テーブルは Glue Data Catalog とアクセスポイントに残るので、データは移動しません。DuckDB エンジンがサポートしない文（[テーブル形式とメンテナンス](#テーブル形式とメンテナンス)を参照）は、同じテーブルに対してエンジンバージョン 3 で実行します。
- エンジンは 1 クエリにつき 1 文だけ受け付けます。`SET`、`ATTACH`、`INSTALL` などのセッション文はエンジン内ではサポートされず、クエリ結果は Athena が 24 時間管理します。

## 実測したこと、文書にあること、測っていないこと

実測したこと（144 KB の Parquet ファイル 1 つ、使い捨てボリュームと Internet-origin のアクセスポイント、`ap-northeast-1`、2026-12-24 の単発の実行）: ローカルの DuckDB 2.0.1 による読み取り、`glob`、書き込み。Athena の DuckDB エンジンの `SELECT`、CTAS、`INSERT`、`COPY`、Iceberg v2 の `CREATE`、`INSERT`、`UPDATE`、`DELETE`（結果をエンジンバージョン 3 が読めた）。Athena 拡張。DuckDB 2.0.1 の Lambda。証跡: [athena-duckdb](../../verification-pack/athena-duckdb/evidence/2026-12-24/evidence-record.yaml)、[duckdb-local](../../verification-pack/duckdb-local/evidence/2026-12-24/evidence-record.yaml)。

AWS または Iceberg 仕様の文書にあり、ここでは測っていないこと: DPU のサイズとクォータ、サポートしない機能の一覧、Lake Formation の挙動、Iceberg v3 の制限。

測っていないこと:

| 項目 | 理由 |
|---|---|
| 144 KB を超えるファイル、同時実行、本番規模の費用 | 時間と予算 |
| DuckDB エンジンの DPU の値 | 実行で API が返さなかった（実行上の技術的な制約） |
| スキャンが NFS/SMB クライアントに与える影響 | 時間と予算 |
| DuckDB エンジンでの VPC-origin のアクセスポイント、VPC に接続した Lambda | 時間と予算 |
| アクセスポイントのロケーションでの Glue のテーブルオプティマイザー | 時間と予算 |
| DuckDB エンジンの呼び出しに対する CloudTrail のデータイベント、Iceberg v3 | 時間と予算 |
| DuckDB Scales、Redshift 拡張 | 範囲外（別の製品） |

## テンプレートやコードの変更が要る項目

次の設定は、このリポジトリのコードにまだ実装されていません。別に追跡しています。このページは推奨を書いたもので、コードがこれらを行うとは言っていません。

- SQL に埋め込んだキーではなく、`credential_chain` のシークレットで認証情報を渡す。
- `template.yaml` の読み取り専用の IAM ポリシーと、より狭いログのリソース。
- 関数を VPC の外にデプロイする選択肢。
- `Errors`、`Duration`、`Throttles` のアラームと予約済み同時実行数。
- 固定または同梱した `httpfs` 拡張。
- エンジンを固定し、DPU の上限を設定した `AWS::Athena::WorkGroup` の例。
