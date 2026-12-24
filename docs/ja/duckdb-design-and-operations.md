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

DuckDB エンジンで得られるものです。Amazon S3 上で測定され、ここでは再現していない公開測定では、数十 MB のコンパクション済み Iceberg テーブルで、DuckDB エンジンは 1 クエリあたり約 0.00008 USD（エンジンバージョン 3 は 0.00005〜0.00041 USD）、1.5〜1.9 秒でした。コンパクション前の同じテーブルは 1 クエリあたり約 0.116 USD でした（[出典](https://nttdocomo-developers.jp/entry/2026/12/24/090000_14)、2026-12-25 に確認）。出典は、「50% 低コスト」という数字が 100 GB を超えるクエリに当てはまると述べています。FSx for ONTAP のアクセスポイント上の小さな再現は、「ファイルのレイアウトが DuckDB エンジンの請求額を決める」にあります。

関連ページ: [エンジン選択ガイド](engine-selection-guide.md)、[統合の README](../../integrations/duckdb/docs/ja/README.md)。

## ライブのボリュームとコピーの選択

アクセスポイントは、NFS や SMB のクライアントが使うのと同じボリュームを読みます。AWS は、S3 API でファイルシステムに流せるスループットと 1 秒あたりのリクエスト数は、ファイルシステムのプロビジョンドスループットで決まると記載しています（[AWS ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/accessing-data-via-s3-access-points.html)、2026-12-25 に確認）。つまり、分析のスキャンは本番のクライアントと 1 つのスループットを分け合います。

| 状況 | 選ぶもの | 理由 |
|---|---|---|
| アドホックで小さなスキャン、余裕を測定済み、データの更新が少ない | ライブのボリューム | コピー不要、最新のデータ |
| 大きい、または繰り返すスキャン。NFS/SMB の書き込みがある | 別のボリュームまたはファイルシステムに、専用のアクセスポイントを付けたコピー。DataSync で作るコピーは通常のボリュームです。FlexClone ボリュームや SnapMirror のコピー先は、アクセスポイントを付けられる場合に限りコピーとして使えます（未確認。下記） | スループットを分離でき、安定した状態を読める |
| NFS/SMB から書く、複数ファイルにまたがるテーブルのコミット | コミット後に取ったコピー | 書き込み中の読み取りは、途中までのデータを返すことがある（[S3 アクセスポイントの設計上の考慮事項](s3ap-design-considerations.md)） |

ライブのボリュームを初めてスキャンする前のサイズ見積もりです。

1. 1 クエリのスキャンバイト数 × 1 時間あたりのクエリ数を、3,600 で割って MB/s にする。
2. スループット容量から、NFS/SMB のピークの通信量を引いた値と比べる。どちらもファイルシステムの Amazon CloudWatch メトリクスで読む（[監視のドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/monitoring-cloudwatch.html)）。
3. エンジンに上限をかける: DuckDB の `SET threads`、Lambda の予約済み同時実行数、Athena ワークグループの DPU の範囲。
4. 最初のスキャンはピーク外に行い、本番クライアントの遅延を見る。

ライブのボリュームには、さらに 2 点あります。`read_parquet('s3://<alias>/dir/*.parquet')` と `glob()` は最初にディレクトリを列挙するため、クエリのたびに本番ボリューム上のそのディレクトリを列挙します。列挙するのは特定のプレフィックスにし、ルートは避け、ファイルは大きく、ディレクトリのファイル数は抑えます。FSx for ONTAP で列挙が遅くなるファイル数は、ここでは測っていません。`COPY ... TO` は最終的なキーに直接書きます。NFS や SMB のクライアントが同じディレクトリを読むなら、ステージング用のプレフィックスに書いて NFS 側でリネームするか、本番のクライアントが読まないディレクトリを出力に使います。S3 の PUT の最中に NFS の読み手が何を見るかは、試していません。

プロビジョンドスループット容量は、クエリの実行の有無にかかわらず課金されます。分析がファイルシステムを上限へ近づけるなら、増やした MBps の価格もクエリの費用に含めます。

未確認: SnapMirror のコピー先ボリュームや FlexClone ボリュームにアクセスポイントを付けられるか。AWS の制限のページにボリュームの種類に関する規則はなく、答えも書かれていません。どちらかを前提に設計する前に、そのようなボリュームでアクセスポイントを 1 つ作って試してください（[アクセスポイントの制限](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-point-for-fsxn-restrictions-limitations-naming-rules.html)）。測っていないこと（理由: 時間と予算）: DuckDB のスキャンが NFS クライアントの遅延に与える影響。すべての実行は、ほかの負荷がないファイルシステムで行いました。

## アイデンティティとネットワーク

- **ファイルシステムのアイデンティティ。** アクセスポイントごとに、IAM のアクセスポイントポリシーと、UNIX または Windows のファイルシステムユーザーが 1 つあります。IAM が許可した後は、そのユーザーのボリューム上の権限が、すべてのリクエストのファイルアクセスを決めます（[AWS ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/s3-ap-manage-access-fsxn.html)）。アイデンティティの種類はボリュームのセキュリティスタイルに合わせ、アクセスポイントに必要な最小の権限だけを与えます。このリポジトリの実行は使い捨てボリュームで UNIX の `root` を使いました。本番での選択ではありません。アクセスポイントを付けられるのは、ONTAP 9.17.1 以降のファイルシステムで、ボリュームと同じリージョン・同じアカウントの場合だけです（[AWS ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-point-for-fsxn-restrictions-limitations-naming-rules.html)、2026-12-25 に確認）。
- **ネットワークオリジン。** Internet-origin のアクセスポイントは、IAM が許可すればインターネットからのリクエストを受けます。呼び出すロールを名指しするアクセスポイントポリシー（組織なら `aws:PrincipalOrgID` も）、そのポリシーを編集できる人を絞るパーミッションバウンダリまたはサービスコントロールポリシー、アクセスポイントへの CloudTrail データイベントで補います。条件キーの動作はここでは試していません。VPC の外に出してはいけないデータは、VPC-origin のアクセスポイントに置き、Athena のエンジンには載せません。<!-- spoke-checked: aws-service (IAM 条件キーとアクセスポイントポリシーについて、兄弟リポジトリに該当なし。検索の該当は無関係なサービスロール名とリンク集だった) -->VPC-origin のアクセスポイントは、その VPC からのリクエストだけを受けます。Athena には Internet-origin のアクセスポイントが必要で、ここでの DuckDB エンジンの測定はすべてそれを使いました。DuckDB エンジンでの VPC-origin のアクセスポイントは試していません。詳細は[互換性マトリクス](compatibility-matrix.md)にあります。
- **Lambda の配置。** 既定は VPC の外（`DeployInVpc=false`）で、Lambda の実行はすべてこの構成です。VPC に接続した関数では、S3 ゲートウェイエンドポイントが Internet-origin のアクセスポイントへのアクセスを遮ることがあります（[ネットワーク](fsx-ontap-s3ap-networking.md)）。NAT Gateway か、VPC スコープのアクセスポイントと S3 インターフェイスエンドポイントを使います。既定の拡張を同梱したレイヤーでは、関数は拡張をダウンロードしません。`AllowRuntimeExtensionInstall=true` のときだけ、`extensions.duckdb.org` への外向きの通信が要ります（[Lambda の運用](#lambda-の運用)を参照）。

## テーブル形式とメンテナンス

- **Iceberg のフォーマットバージョン。** Athena のエンジンバージョン 3 は Iceberg v2 のテーブルを作り、v3 のテーブルは読み書きできません。v2 から v3 へのアップグレードは一方向で、アップグレードしたテーブルはエンジンバージョン 3 から問い合わせられなくなります（[AWS 規範ガイダンス](https://docs.aws.amazon.com/prescriptive-guidance/latest/apache-iceberg-on-aws/working-with-iceberg-tables-by-using-athena-sql-queries.html)、2026-12-25 に確認）。AWS の発表記事は、DuckDB エンジンが Iceberg v3 を読み書きできると述べています（[記事](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4)、2026-12-25 に確認）。このリポジトリはどちらも試しておらず、DuckDB エンジンは `OPTIMIZE` と `VACUUM` を実行できません。エンジンバージョン 3 が読む、またはメンテナンスする必要があるテーブルは v2 のままにします。このリポジトリが検証したのは v2 だけです。
- **delete が溜まる。** Athena の `UPDATE` と `DELETE` は position delete ファイルを書きます（merge-on-read）。以降のクエリは、それを毎回適用します。
- **メンテナンスは別の場所で実行する。** DuckDB エンジンは `OPTIMIZE`、`VACUUM`、スナップショットの期限切れ、孤立ファイルの削除、コンパクションをサポートしません（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/duckdb-considerations-limitations.html)）。`OPTIMIZE ... REWRITE DATA USING BIN_PACK` と `VACUUM` はエンジンバージョン 3 で実行するか、Glue Data Catalog のテーブルオプティマイザー（コンパクション、スナップショットの保持、孤立ファイルの削除。[AWS Glue ドキュメント](https://docs.aws.amazon.com/glue/latest/dg/table-optimizers.html)）を有効にします。エンジンバージョン 3 の `OPTIMIZE` と `VACUUM` は、エンジンバージョン 3 が書いたアクセスポイント上のテーブルで実行しました（[証跡](../../verification-pack/athena-iceberg/evidence/2026-08-06/evidence-record.yaml)）。2026-12-25 の実行では、`OPTIMIZE ... REWRITE DATA USING BIN_PACK` が 301 個のデータファイルを、delete ファイルを適用して 1 個のデータファイル（1.5 MB、386,979 行）に書き換え、スナップショットの保持期間を 60 秒にしたあとの `VACUUM` で、テーブルのプレフィックス配下のオブジェクトは 1,832 から 148 になりました。削除されたのは、古いメタデータファイル、置き換えられたデータファイル、delete ファイル、失敗したコミットが残したファイルです。既定で古いものを 100 個残すため、`metadata.json` 101 個（28.9 MB）が残りました（[証跡](../../verification-pack/athena-duckdb-compaction/evidence/2026-12-25/evidence-record.yaml)）。DuckDB エンジンが書いた delete ファイルのコンパクションは実行しておらず、Glue のテーブルオプティマイザーも、アクセスポイントのロケーションに対して実行していません。
- **`VACUUM` に必要なもの。** クエリ実行ロールに、そのロケーションへの `s3:DeleteObject` が必要です。アクセスポイントのファイルシステムユーザーも、ファイルを削除できる権限が必要です。権限がないと、文は成功しますが何も削除しません（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/vacuum-statement.html)、2026-12-25 に確認）。既定値: 5 日（432,000 秒）より古いスナップショットを期限切れにし、スナップショットは最低 1 つ残し、古いメタデータファイルは 100 個残します。期限切れにしたスナップショットへのタイムトラベルはできなくなります。結果は、前後でファイルの一覧（または `$files`）を取って確認します。2026-12-25 の実行では、既定の保持期間の `VACUUM` はオブジェクトを 1 つも削除せず（前後とも 1,832 個）、`vacuum_max_snapshot_age_seconds` を 60、`vacuum_min_snapshots_to_keep` を 1 にすると、ファイルシステムユーザーが UNIX の `root` のアクセスポイントで、使われていないファイルを削除しました。権限を外したアクセスポイントでの動作は試していません。
- **ファイルのレイアウトが DuckDB エンジンの請求額を決める。** 公開されている 1 件の測定（[出典](https://nttdocomo-developers.jp/entry/2026/12/24/090000_14)、2026-12-25 に確認。ここでは再現していません）では、東京の Iceberg v2 テーブル（データファイル約 1,500、position delete ファイル約 52,000）で、DuckDB エンジンは `OPTIMIZE ... BIN_PACK` の前に 1 クエリ約 100 秒（12 DPU）、後に約 1.8 秒でした。エンジンバージョン 3 は前が 4〜41 秒、後が 2〜3 秒でした。FSx for ONTAP のアクセスポイント上では、次のとおり測りました（`ap-northeast-1`、スループット容量 128 MBps の Single-AZ ファイルシステム、2026-12-25、[証跡](../../verification-pack/athena-duckdb-compaction/evidence/2026-12-25/evidence-record.yaml)）。エンジンバージョン 3 で作った Iceberg テーブル（フォーマットバージョン 2 が既定と文書にあります。メタデータからは読み戻していません）は、データファイル 301 個（1.8 MB）と `DELETE` コミット 40 回で 386,979 行です。`SUM(amount) GROUP BY store` を、1 日、1 か月、全日、全行について実行しました（セルごとに、ウォームアップ 1 回と計測 3 回。時間は中央値、費用は計測したすべての実行の範囲で、2026-12-24 の料金リストの項目にある 1 DPU 時あたり 0.35 USD で計算）。40 個の delete ファイルは、オブジェクトの一覧からの推定で、中身は読んでいません。`data/` 配下の 232 オブジェクトがデータファイルではなく、その数は delete ファイル 40 個と、失敗したコミットの試行が残したファイル 192 個の合計に一致します。4 セッションが並列に書き、192 回の試行が FAILED を返して再実行されました。失敗の文面は残しておらず、原因は読んでいません。これらの残りファイルと 341 スナップショット分のメタデータは、`VACUUM` が削除するまでプレフィックス配下に残ります。コンパクション前のプレフィックスは、1.8 MB のデータに対して 1,784 オブジェクト、74 MB で、そのうち 1,251 オブジェクトが `metadata/` 配下でした。既定の 5 日の保持期間の `VACUUM` は、どれも削除しませんでした（「`VACUUM` に必要なもの」を参照）。`OPTIMIZE ... BIN_PACK` の前、DuckDB エンジンは 2.2、6.1、14.9、15.7 秒で、1 クエリあたり 0.000093〜0.011906 USD が課金されました。同じクエリが、ある実行では 1 DPU、別の実行では 8 DPU で動いたためで、実行時間は DPU 数で変わりませんでした。この実行のワークグループは、`min-dpu-count` 1、`max-dpu-count` 12 で作りました。AWS は、`max-dpu-count` が 8 以上（または未設定）のときだけ 1 つのクエリが複数のワーカーを使えると文書に書いています。したがって 4 などの低い上限にすれば、クエリは 1 ワーカーに収まります。この上限は今回のテーブルでは実行しておらず、大きなスキャンでの複数ワーカーによる高速化も同時になくなります。コンパクションの後は 1 DPU で 1.4〜1.6 秒、課金は 0.000056〜0.000076 USD でした。エンジンバージョン 3 は前が 3.0〜3.2 秒、後が 1.0〜2.0 秒で、課金はどちらも最小の 10 MB に当たる 0.00005 USD でした。方向は公開測定と一致し、大きさは一致しません。このテーブルのデータファイルは約 5 分の 1、delete ファイルは約 1,300 分の 1（推定 40 個に対して約 52,000 個）で、最も遅いクエリは約 100 秒ではなく 15.7 秒でした。コンパクション後のテーブルで 1 日のクエリを 10 個と 30 個同時に実行して、すべて成功しました。壁時間はエンジンバージョン 3 が 2.9 秒と 3.3 秒（合計費用 0.0005 USD と 0.0015 USD）、DuckDB エンジンが 2.2 秒と 2.3 秒（0.000614 USD と 0.001916 USD）でした。
- **ほかの読み手。** Athena エンジンがアクセスポイントに書いたテーブルを、DuckDB の `iceberg` 拡張で読む構成は実行していません。DuckDB の `iceberg` 拡張は、Athena の DuckDB エンジンとは別の実装です。<!-- spoke-checked: aws-service (iceberg_scan を 15 の兄弟リポジトリで検索して該当なし。対象は DuckDB の拡張で、AWS のサービスではない) -->
- **復旧。** ボリューム単位の復元で、Iceberg のテーブルに修復が必要になることがあります。[復旧のセマンティクス](recovery-semantics.md)を参照してください。

DuckDB がアクセスポイント上のテーブルへ到達する経路です（文書にある内容で、ここで実行したのは最初の 2 行だけ）。DuckDB は Iceberg の書き込みをコミットするためにカタログを必要とします（[DuckDB ドキュメント「Iceberg」](https://duckdb.org/docs/2.0/core_extensions/iceberg/overview)、2026-12-24 に確認）。

| 経路 | カタログ | 方向 | ここでの実行 |
|---|---|---|---|
| Athena の DuckDB エンジン | Glue Data Catalog | 読み書き | あり（2026-12-24） |
| DuckDB の `athena` 拡張（DuckDB ワークグループを `ATTACH`） | ワークグループの Glue テーブル。クエリは Athena で実行 | 読み取りと `INSERT` | あり（2026-12-24） |
| DuckDB の `glue` 拡張（Hive テーブル）、または Glue Iceberg REST エンドポイント上の `iceberg` 拡張 | Glue Data Catalog。ローカルで動き、Athena を経由しない | 各拡張のドキュメントに従う | なし |
| `ATTACH 'arn:aws:s3tables:...' (TYPE iceberg, ENDPOINT_TYPE s3_tables)` による DuckDB の `iceberg` 拡張 | S3 Tables | 読み書き | S3 Tables ではあり。アクセスポイント上のテーブルではなし（[S3 Tables PutRows](s3-tables-putrows.md)） |
| メタデータファイルのパスに対する `iceberg_scan` | なし | 読み取りのみ | なし |

最初の 4 行の出典: [AWS の発表記事](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4)、2026-12-25 に確認。

## コストと制御

- **費用の式。** DuckDB エンジンの費用 = `DpuConsumedInMillis` ÷ 1,000 × 0.35 ÷ 3,600（USD。サイズが一定なら、DPU × 実行秒と同じ。0.35 は[Athena の料金ページ](https://aws.amazon.com/athena/pricing/)の例の単価、2026-12-25 に確認）。ミリ秒単位で課金され、最小は 100 ミリ秒です。Athena はクエリごとに計算サイズを 1 つ選びます。どのサイズにも当たらない範囲（たとえば 2〜3 DPU）を指定すると、クエリは開始時に失敗します。複数のワーカーで並列に実行されるのは、`max-dpu-count` が 8 以上、または未設定のときだけです（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/duckdb-usage-and-costs.html)、2026-12-25 に確認）。サイズには 1 DPU と 4 DPU があり、東京の最大は 60 DPU です（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/duckdb-usage-and-costs.html)）。エンジンバージョン 3 はスキャンしたバイト数で課金されます。S3 のリクエスト、Glue Data Catalog のリクエスト、CloudWatch は別に課金されます。
- **ワークグループの上限。** `min-dpu-count` と `max-dpu-count` は `athena-execution-properties` の分類で設定します。これは、Athena のページ「Monitor usage and control costs」が DuckDB のワークグループに挙げる名前です（2026-12-25 に確認）。CloudFormation の `EngineConfiguration` のページは、別の分類 `athena-query-engine-properties` をプロビジョンドキャパシティ（キャパシティ予約）用として挙げており、DuckDB のワークグループには当てはまりません。`max-dpu-count` は 1 クエリの計算量の上限で、最小値は最低料金ではありません。`EnforceWorkGroupConfiguration` を `true` にすると、クライアント側の上書きが無視されます。各値は 0.25〜124 で、0.25 の倍数で、16 を超えるときは 4 の倍数であり、`max-dpu-count` は `min-dpu-count` 以上でなければなりません。AWS の既定値は 0.25 と 124 です。`athena-workgroup.yaml` は、最初の 3 つの規則を満たす値の一覧から両方の値を選ばせます（一覧にない値は、何かを作る前に CloudFormation が拒否し、cfn-lint は E2900 として報告します）。最大値が最小値を下回る場合は、ワークグループの作成時に Athena が拒否し、スタックはロールバックします。計算サイズを 1 つも含まない範囲（サイズは 1 DPU、4 DPU とそれ以上で、たとえば 2〜3）は、2 つの検査を通り、クエリの開始時に失敗します。テンプレートの既定は 1 と 4 です。最大値が 8 未満なら 1 クエリは 1 ワーカーに収まるので、「ファイルのレイアウトが DuckDB エンジンの請求額を決める」の 8 DPU の実行（その実行は最大値 12）は避けられたはずですが、最大値 4 をそのテーブルに対して実行してはいません。
- **バイト数の打ち切りなし。** DuckDB のワークグループは `BytesScannedCutoffPerQuery` を受け付けますが、強制しません。DPU の上限と CloudWatch アラームを使います。
- **クォータ。** オンデマンドの DPU クォータはアカウントとリージョンごとで、DuckDB のクエリと Spark 3.5 のセッションで共有します。東京の既定は 60 DPU です（バージニア北部、オレゴン、アイルランドは 120）。エンジンバージョン 3 のクエリは数えません（[クォータ](https://docs.aws.amazon.com/athena/latest/ug/duckdb-quotas.html)）。キューのタイムアウトは 30 分、1 クエリの実行時間は 60 分で、どちらもプレビュー中は変更できません。
- **使用量の読み方。** `GetQueryExecution` の `Statistics` に `DpuConsumedInMillis`（DPU ミリ秒）と `DpuCount`（同時に動いた DPU のピーク。合計ではない）があります。どちらもクエリの完了後、数分間は返りません。プレビュー中は、同じクエリでも値が変わることがあります。2026-12-24 の実行では DPU の値が返りませんでした。2026-12-25 は、Iceberg のクエリで `DpuConsumedInMillis` が完了の数分後に現れ、その時点で `DpuCount` とあわせて読み、同じテーブルへの同じクエリが、ある実行では 1 DPU、別の実行では 8 DPU を使いました（「ファイルのレイアウトが DuckDB エンジンの請求額を決める」を参照）。エンジンバージョン 3 は、どちらのフィールドも返しませんでした。その後の Parquet（Hive）テーブルでの実行では、完了の約 12 分後と約 29 分後にも、このフィールドはありませんでした（[証跡](../../verification-pack/duckdb-local/evidence/2026-12-25b/evidence-record.yaml)）。原因は切り分けていません。値がないときは、ワークグループの最大 DPU に `EngineExecutionTimeInMillis` を掛けた値を上限として見積もり、AWS Cost Explorer（使用タイプ `QueryExecutionInDPUHours`）の請求と照らします。
- **Lambda。** 費用は GB 秒とリクエストです。条件は[エンジン選択ガイド](engine-selection-guide.md#コスト比較サマリ)にあります。

## 監視と対応手順

新しい DuckDB ワークグループは、既定でクエリのメトリクスを CloudWatch に出します。DuckDB のクエリでは `ProcessedBytes` は常に 0 なので、`DataScannedInBytes` を使います。ワークグループの DPU 使用量とクエリ数にアラームを置きます。Lambda は、`template.yaml` が `Errors`、`Throttles`、p95 `Duration`（関数のタイムアウトに対する割合）、`QueryFailures` のアラームを定義し、`athena-workgroup.yaml` が失敗したクエリと遅いクエリのアラームを定義します（[テンプレートとコードの設定](#テンプレートとコードの設定)を参照）。`Errors` は、未処理の例外、タイムアウト、メモリ不足による強制終了を数えます。DuckDB の中で失敗したクエリは、`handler.py` が応答の本文に `statusCode` 500 として返すので、Lambda は数えません。ハンドラーはそのとき、エラーの種類とメッセージを付けて `query_failed` をログに書き、CloudWatch Logs のメトリクスフィルターがその行を `QueryFailures` メトリクス（名前空間 `<prefix>/DuckDB`）にして、`QueryFailuresAlarm` が監視します。

クエリが以前よりはるかに遅いときの手順です。

1. `GetQueryExecution` を呼び、`DpuConsumedInMillis` と `DpuCount` を読む（なければ数分後にもう一度呼ぶ）。
2. テーブルのレイアウトを確認する: データファイルと delete ファイルの数。データファイルは `$files` メタデータテーブルで数え、delete ファイルの数はスナップショットのサマリー（`$snapshots`）で読む（DuckDB エンジンでは未確認）。
3. Iceberg のテーブルなら、エンジンバージョン 3 か Glue のテーブルオプティマイザーでコンパクションを実行し、クエリをもう一度実行する。
4. DPU の使用が `max-dpu-count` に張り付いているなら、クォータの範囲で上げる。小さなテーブルで `DpuCount` が 1 を超えるなら、`max-dpu-count` を下げる（文書によれば、8 未満の上限ではクエリは 1 ワーカーに収まります）。キューが長いなら、Spark のセッションが DPU クォータを共有していないか確認する。
5. ボリュームのスループットが問題なら、ファイルシステムのスループット使用率を確認し、エンジンの同時実行数を下げる。

クエリあたりの費用は、クエリの数分後に `aws athena batch-get-query-execution --query-execution-ids <ids> --query 'QueryExecutions[].{id:QueryExecutionId,dpu_ms:Statistics.DpuConsumedInMillis,peak_dpu:Statistics.DpuCount}'` を呼び、`dpu_ms / 3,600,000 * 単価` で計算します。2026-12-25 の実行では 1 DPU 時あたり 0.35 USD（2026-12-24 の料金リストの項目で、再取得していません。お使いのリージョンは [Athena の料金ページ](https://aws.amazon.com/athena/pricing/)で確認してください）、最小課金は 100 ms でした。959 DPU ミリ秒は 0.000093 USD です。

失敗のアラームへの対応: `QueryFailuresAlarm` では、`aws logs filter-log-events --log-group-name /aws/lambda/<prefix>-query-<env> --filter-pattern '"query_failed"'` で該当の行を読みます。ワークグループのアラーム `failed-queries` では、`aws athena list-query-executions --work-group <wg> --max-results 20` を実行し、新しい `FAILED` のクエリに `get-query-execution` を呼んで `Status.StateChangeReason` と `Status.AthenaError.ErrorCategory` を読みます（2 はユーザーエラーで、たとえば計算サイズに合わない DPU の範囲です）。

## セキュリティ上の位置づけ

- **Lake Formation。** DuckDB エンジンは、Lake Formation に登録されたロケーションのテーブルをサポートしません（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/duckdb-permissions.html)）。Lambda やノート PC 上の DuckDB は Lake Formation を呼びません。したがってこれらの経路では列と行のガバナンスは適用されず、アクセスはオブジェクト単位で、IAM、アクセスポイントポリシー、ファイルシステムユーザーが決めます。
- **パス指定の読み取り。** Athena の DuckDB エンジンは `read_parquet` で `s3://` のパスを直接読めます。この読み取りは Glue や Lake Formation のテーブル権限では制限されず、プリンシパルの S3 権限だけが制限します。
- **監査。** CloudTrail のデータイベントは既定で無効で、課金され、イベント履歴には出ません（[AWS ドキュメント](https://docs.aws.amazon.com/AmazonS3/latest/userguide/cloudtrail-logging-s3-info.html)）。Cyber Resilience リポジトリの測定では、FSx for ONTAP の S3 Access Points 経由の操作を、CloudTrail のデータイベントと ONTAP のファイルアクセス監査ログの両方で読めました（[測定結果](https://github.com/Yoshiki0705/FSx-for-ONTAP-Cyber-Resilience-Patterns/blob/51fa483/docs/en/forensics-measurement-results.md)）。Athena の DuckDB エンジンの呼び出しがそこに現れるか、どのアイデンティティで現れるかは、ここでは測っていません（理由: 時間）。Glue Data Catalog のリネージが記録するのはエイリアスの文字列で、ボリュームも読み手も特定できません（[リネージのページ](glue-data-catalog-lineage.md)）。
- **認証情報。** 自分で書く DuckDB のコードでは、キーを含む SQL 文ではなく、認証情報チェーン（`CREATE SECRET (TYPE s3, PROVIDER credential_chain)`）を使います。SQL 文はエラーメッセージやログに出ることがあるためです。Athena の DuckDB エンジンは DuckDB のシークレットを許可せず、クエリを実行したプリンシパルの認証情報を使います。
- **最小権限。** 既定は読み取り専用の操作だけにします。書き込み（`PutObject`、`DeleteObject`）は、書き戻しをする関数と、`VACUUM` を実行するロールにだけ与えます（`VACUUM` には `s3:DeleteObject` が必要で、ないと文は成功しても何も削除しません）。`template.yaml` は既定で読み取り専用で、`EnableWriteBack` が `true` のときだけ `PutObject`、`DeleteObject`、`AbortMultipartUpload` を加えます。ログの権限は関数自身のロググループに限ります。
- **クロスアカウント。** 他のアカウントのカタログは、DuckDB のワークグループではサポートされません。
- **暗号化とロール。** アクセスポイント上のデータは、ファイルシステムの鍵で保存時に暗号化されます（SSE-FSX が唯一の方式。[AWS ドキュメント](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)、2026-12-25 に確認）。DuckDB のワークグループは、結果のクライアント側暗号化（CSE-KMS）、ワークグループの設定 `CustomerContentEncryptionConfiguration` と `ExecutionRole` を拒否します。また、カタログが S3 のサーバー側暗号化（`s3.sse.type` が `none` 以外）を要求するテーブルへの Iceberg 書き込みは失敗します（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/duckdb-considerations-limitations.html)、2026-12-25 に確認）。実行ロールがないため、クエリを実行する各人またはロールの IAM ポリシーとアクセスポイントポリシーが、アクセスポイントを許可している必要があります。Preview のデータ所在に関する条件と、マネージドなクエリ結果を使うワークグループでの結果の暗号化は確認していません。

## Lambda の運用

- **メモリとスレッド。** `handler.py` は設定を関数のメモリ（`AWS_LAMBDA_FUNCTION_MEMORY_SIZE`）から導きます。`threads` は 1,769 MB ごとに 1 で切り上げ、最大 6、`memory_limit` は関数のメモリの 60% です。`DUCKDB_THREADS` と `DUCKDB_MEMORY_LIMIT`（テンプレートのパラメーター `DuckDBThreads` と `DuckDBMemoryLimit`）で上書きでき、`temp_directory` は `/tmp/duckdb_tmp` です。2026-12-25 の実測では、1,024 MB の関数は 1 スレッド・上限 585.5 MiB、3,008 MB の関数は 2 スレッド・1.6 GiB で動き、1,024 MB での Max Memory Used は 225〜234 MB でした。DuckDB は、1 スレッドあたり 1〜4 GB のメモリ（集計中心は 1〜2 GB、結合中心は 3〜4 GB）を推奨し、1 スレッドあたり 125 MB を最小としています（[DuckDB ドキュメント「Environment」](https://duckdb.org/docs/2.0/guides/performance/environment.html)、2026-12-25 に確認）。Lambda の CPU の割り当てはメモリに比例し、1,024 MB の関数には 1 vCPU を大きく下回る分しか割り当てられないため、スレッドを増やしても速くならず、メモリの使用が増えます。テストした 144 KB を超えるファイルでは、関数のメモリを増やし、最大のスピルより大きい一時ストレージを関数に割り当てます。`memory_limit` を超えてスピルもできないクエリは、呼び出し結果に DuckDB のメモリ不足エラーを返すと想定されます。測っていないこと（理由: 時間と予算）: メモリより大きいクエリ、`/tmp/duckdb_tmp` へのスピル、1,024 MB での `threads` の効果。
- **拡張。** `build_layer.sh --bundle-extensions`（`deploy.sh` が実行する）を使うと、レイヤーは DuckDB のバージョンと `linux_arm64` に合った `httpfs` と `aws` を `/opt/duckdb_extensions/v<version>/linux_arm64/` に持ちます。ハンドラーは `extension_directory` をそのパスに設定し、`autoinstall_known_extensions` と `autoload_known_extensions` を無効にして、`LOAD` だけを実行します。スクリプトは `https://extensions.duckdb.org/v<version>/<platform>/<name>.duckdb_extension.gz` をダウンロードし（コアリポジトリのアドレスは DuckDB ドキュメントの「Installing Extensions」にあり、パスは 2.0.1 で HTTP 200 を確認しました）、各ダウンロードの SHA-256 を `lambda/extensions.sha256` と照合します。一致しなければ停止し、その DuckDB バージョン・プラットフォーム・拡張の行がないときも停止します。2 つ目の停止は `--allow-unpinned` で外せますが、`deploy.sh` はそれを渡しません。拡張は同じ DuckDB バージョン・同じプラットフォーム向けにビルドされている必要があるため、2.0.1 からレイヤーを上げるときは、対応するファイルと `extensions.sha256` の新しい行が必要です。実行時も同じく失敗側に倒れます。レイヤーにどちらかのファイルがないと、ハンドラーは接続を作らず、すべてのクエリが「Bundled extensions ... not found」というメッセージの `statusCode` 500 を返します。テンプレートのパラメーター `AllowRuntimeExtensionInstall`（環境変数 `DUCKDB_ALLOW_RUNTIME_INSTALL`）が `true` のときだけ、コールドスタートのたびに `INSTALL` を実行します。この場合は SHA-256 の固定なしで拡張をダウンロードし、外向きのインターネット通信が必要です。DuckDB は `LOAD` のたびに拡張の署名を検査し（[DuckDB ドキュメント「Securing extensions」](https://duckdb.org/docs/2.0/operations_manual/securing_duckdb/securing_extensions.html)、2026-12-25 に確認）、署名のない、または改変されたファイルを拒否します。ハンドラーは、そのファイルをダウンロードで置き換えません。2026-12-25 の実測（1,024 MB、コールドスタート 3 回）: 2 つの拡張は `/opt/duckdb_extensions` から読み込まれ、コールドスタートの Duration は、2026-12-24 の実行時ダウンロードの 1,523〜1,647 ms に対して 2,770〜2,916 ms でした。同梱でダウンロードはなくなりましたが、時間は短くなりませんでした。1,024 MB では `LOAD aws`（66 MB）が 1,468〜1,641 ms、`LOAD httpfs` が 479〜577 ms かかりました。3,008 MB のコールドスタートの Duration は 1,331 ms と 1,461 ms でした（[先の記録](../../verification-pack/duckdb-local/evidence/2026-12-25/evidence-record.yaml)）。2026-12-25 に実行した失敗経路: `aws.duckdb_extension` の 16 バイトを書き換えたレイヤーは、どの呼び出しでも `statusCode` 500（「could not be loaded because its signature is either missing or invalid」）を返しました。拡張のファイルがないレイヤーは、既定の設定では「not found」のエラーを返し、`AllowRuntimeExtensionInstall=true` では `INSTALL` で `httpfs` と `aws` を読み込みました（`extension_source` は `downloaded`）。拡張は関数のロールの権限で動きます。`allow_community_extensions = false`、`allow_extension_repositories = 'forbidden'`、`lock_configuration = true` の設定は、ハンドラーが設定せず、ここでは実行していません。
- **レイヤーの更新とロールバック。** CloudFormation は、レイヤーと関数コードの S3 キーを比べ、オブジェクトの中身は比べません。そのため `deploy.sh` は、レイヤーのキー（`layers/duckdb-layer-<env>-<hash>.zip`）にレイヤー zip の SHA-256 の先頭、コードのキー（`code/function-<env>-<hash>.zip`）に `handler.py` の SHA-256 の先頭を入れます。zip が変わればパラメーターが変わり、スタックはレイヤーの新しいバージョンを公開して関数コードを更新します。キーが固定のままだと、スタックは変更なしと判断し、古いコードのままになります。`handler.py` だけの変更には `deploy.sh --skip-layer` を使います。DuckDB を上げるときは、新しいバージョンのハッシュを `extensions.sha256` に足し、`build_layer.sh --duckdb-version <version> --bundle-extensions` を実行してデプロイし、コールドスタートするクエリを 1 回実行します。拡張のファイルを試したのは 2.0.1 だけです。`DuckDBLayer` は `DeletionPolicy` と `UpdateReplacePolicy` が `Retain` なので、更新のあとも、スタックを削除したあとも、以前のレイヤーバージョンが残ります。残ったバージョンは `aws lambda delete-layer-version` で手動で消します。すぐに戻すロールバック: `aws lambda list-layer-versions --layer-name <prefix>-layer-<env> --query 'LayerVersions[].[Version,LayerVersionArn]'` でバージョンを一覧し、`aws lambda update-function-configuration --function-name <function> --layers <以前の LayerVersionArn>` を実行します。ハンドラーは `aws lambda update-function-code --function-name <function> --s3-bucket <artifact bucket> --s3-key <以前のコードのキー>` で戻します。このあともスタックは新しいキーを持っているので、最後に `deploy.sh --layer-key <以前のレイヤーのキー> --code-key <以前のコードのキー>` を実行します。2 つの zip は成果物バケットに残っており、レイヤーの中身は新しいレイヤーバージョンとして公開し直されます。2026-12-25 の実行: `handler.py` の変更と作り直したレイヤーは、2 回目の `deploy.sh` のあとで動き（レイヤーバージョン 1 から 2、コードのハッシュが変わり、新しい応答フィールドが出た）、`--skip-layer` ではレイヤーがバージョン 2 のままで、ロールバックの 2 つの形も動きました（レイヤーバージョン 1 と最初のコードのハッシュに戻り、続く `deploy.sh --layer-key ... --code-key ...` が、最初の中身をバージョン 3 として公開した）。1.1.3 のレイヤーは、2026-12-24 に `INSTALL httpfs` が HTTP 404 で失敗しました。
- **認証情報と期限切れ。** `handler.py` は `PROVIDER credential_chain` の S3 シークレット（リージョン、リージョンのエンドポイント、パススタイルのアクセスをシークレットに設定）を、実行環境ごとに 1 回だけ作り、作り直しません。Lambda では認証情報チェーンが `AWS_ACCESS_KEY_ID`、`AWS_SECRET_ACCESS_KEY`、`AWS_SESSION_TOKEN` を読み、これらは Lambda のランタイムが初期化時に実行ロールから設定します（[Lambda ドキュメント](https://docs.aws.amazon.com/lambda/latest/dg/configuration-envvars.html)、2026-12-25 に確認）。長く生きる実行環境の中で値が変わるかどうかはそのページに書かれておらず、シークレットを作り直しても同じ値を読むだけの可能性があるため、定期的な再作成は外しました。DuckDB は、`credential_chain` のシークレットが自分で更新されると記載しています。認証情報の期限切れでリクエストが失敗すると、DuckDB はチェーンをもう一度実行して、リクエストを 1 回だけ再試行します（`REFRESH 'auto'`、既定。[DuckDB ドキュメント](https://duckdb.org/docs/2.0/core_extensions/aws/credential_chain.html)、2026-12-25 に確認）。ハンドラーはこの挙動に任せています。ロールの認証情報が期限切れになった後（数時間後）のリクエストは測っていません（理由: 時間）。
- **遅延。** アクセスポイントでのウォームのクエリは、2026-12-24 に 50〜168 ms、2026-12-25 に 39〜48 ms で、2026-12-24 の通常の S3 バケットは 16〜53 ms でした（144 KB のファイル 1 つ、単発の実行）。差の原因は切り分けていません。

## プレビューのリスクとロールバック

- AWS は、一般提供までは本番ワークロードをエンジンバージョン 3 に残すよう案内しています。
- プレビュー中、対応リージョンの新しいワークグループは、既定で DuckDB エンジンになります。既存のワークグループは、エンジンが変わりません（[Athena の FAQ](https://aws.amazon.com/athena/faqs/)、2026-12-24 に確認）。インフラのコードでエンジンを明示します。CloudFormation の `AWS::Athena::WorkGroup` で、`WorkGroupConfiguration.EngineVersion.SelectedEngineVersion` に、DuckDB のワークグループでは `DuckDB`、それ以外ではエンジンバージョン 3 の値を明示します。
- ロールバック: ワークグループのエンジンバージョンをエンジンバージョン 3 に戻し、クエリをもう一度実行します。テーブルは Glue Data Catalog とアクセスポイントに残るので、データは移動しません。DuckDB エンジンがサポートしない文（[テーブル形式とメンテナンス](#テーブル形式とメンテナンス)を参照）は、同じテーブルに対してエンジンバージョン 3 で実行します。
- エンジンは 1 クエリにつき 1 文だけ受け付けます。`SET`、`ATTACH`、`INSTALL` などのセッション文はエンジン内ではサポートされず、クエリ結果は Athena が 24 時間管理します。

## 実測したこと、文書にあること、測っていないこと

実測したこと（144 KB の Parquet ファイル 1 つ、使い捨てボリュームと Internet-origin のアクセスポイント、`ap-northeast-1`、2026-12-24 の単発の実行）: ローカルの DuckDB 2.0.1 による読み取り、`glob`、書き込み。Athena の DuckDB エンジンの `SELECT`、CTAS、`INSERT`、`COPY`、Iceberg v2 の `CREATE`、`INSERT`、`UPDATE`、`DELETE`（結果をエンジンバージョン 3 が読めた）。Athena 拡張。DuckDB 2.0.1 の Lambda。証跡: [athena-duckdb](../../verification-pack/athena-duckdb/evidence/2026-12-24/evidence-record.yaml)、[duckdb-local](../../verification-pack/duckdb-local/evidence/2026-12-24/evidence-record.yaml)。
2026-12-25 の強化したテンプレートの実行で実測したこと（117 KB か 144 KB の Parquet ファイル 1 つ、使い捨てボリュームと Internet-origin のアクセスポイント）: 強化した Lambda のテンプレートとハンドラー（失敗側に倒れる経路を持つ、同梱して固定した拡張、`credential_chain` のシークレット、読み取り専用と書き戻しのポリシー、クエリ失敗のアラームを含むアラーム、`deploy.sh` での再デプロイとロールバック）と、`athena-workgroup.yaml` の DuckDB エンジンのワークグループ（[テンプレートとコードの設定](#テンプレートとコードの設定)）。証跡: [duckdb-local 2026-12-25b](../../verification-pack/duckdb-local/evidence/2026-12-25b/evidence-record.yaml)、[duckdb-local 2026-12-25](../../verification-pack/duckdb-local/evidence/2026-12-25/evidence-record.yaml)。
2026-12-25 に実測したこと（使い捨てボリュームと Internet-origin のアクセスポイント、`ap-northeast-1`、1 回の実行）: 基本の 300,000 行の Iceberg v2 テーブルを、4 セッションからの小さな `INSERT` 300 回と `DELETE` 40 回で断片化し、`OPTIMIZE` と `VACUUM` の前後に、エンジンバージョン 3 と DuckDB エンジンで照会しました。DPU の値と、10 個・30 個の同時クエリも測りました。証跡: [athena-duckdb-compaction](../../verification-pack/athena-duckdb-compaction/evidence/2026-12-25/evidence-record.yaml)。

AWS または Iceberg 仕様の文書にあり、ここでは測っていないこと: DPU のサイズとクォータ、サポートしない機能の一覧、Lake Formation の挙動、Iceberg v3 の記述（Athena SQL のガイダンスと DuckDB エンジンの発表で食い違っています）。

測っていないこと:

| 項目 | 理由 |
|---|---|
| 1.8 MB を超えるテーブル、31 個以上の同時クエリ、本番規模の費用 | 時間と予算 |
| データファイルが数千個、または delete ファイルが数万個あるテーブル | 時間（1 文が 1 コミット） |
| DuckDB エンジンが書いた delete ファイルと、そのコンパクション | 時間 |
| 144 KB を超えるファイルでの Lambda、Lambda の同時実行、`/tmp/duckdb_tmp` へのスピル | 時間と予算 |
| スキャンが NFS/SMB クライアントに与える影響 | 時間と予算 |
| DuckDB エンジンでの VPC-origin のアクセスポイント、VPC に接続した Lambda | 時間と予算 |
| アクセスポイントのロケーションでの Glue のテーブルオプティマイザー | 時間と予算 |
| DuckDB エンジンの呼び出しに対する CloudTrail のデータイベント、Iceberg v3 | 時間と予算 |
| DuckDB Scales、Redshift 拡張 | 範囲外（別の製品） |

## テンプレートとコードの設定

次の設定は `integrations/duckdb` に実装され、2026-12-25 に実行しました（[強化したテンプレートとハンドラー](../../integrations/duckdb/docs/ja/README.md#2026-12-25-の強化したテンプレートとハンドラー)、[証跡](../../verification-pack/duckdb-local/evidence/2026-12-25b/evidence-record.yaml)）。

| 設定 | 場所 | 状況 |
|---|---|---|
| `credential_chain` のシークレットで認証情報を渡す。シークレットは実行環境ごとに 1 回作り、期限切れは DuckDB の自動更新が受け持つ | `lambda/handler.py` | Lambda で実行。数時間後の期限切れは未測定 |
| `threads`、`memory_limit`、`s3_endpoint` を関数のメモリとリージョンから導く | `lambda/handler.py` | 1,024 MB と 3,008 MB で実行。`tests/` に単体テスト |
| `httpfs` と `aws` をレイヤーに同梱し、SHA-256 で固定。ビルドも関数も失敗側に倒れる（`AllowRuntimeExtensionInstall` で `INSTALL` を許可） | `lambda/build_layer.sh`、`lambda/extensions.sha256`、`lambda/handler.py` | 実行。1,024 MB のコールドスタートは 2,770〜2,916 ms（2026-12-24 の同梱なしは 1,523〜1,647 ms）。拡張を書き換えたレイヤーとファイルがないレイヤーは、どちらも `statusCode` 500 を返した。`AllowRuntimeExtensionInstall=true` では `INSTALL` で動いた |
| 読み取り専用の既定ポリシー、`EnableWriteBack`、関数のロググループだけへのログ権限 | `template.yaml` | 実行。`false` で書き込みが拒否され、`true` への更新後は許可 |
| レイヤーのバケットとキーをパラメーター化。`DeployInVpc`（既定 `false`） | `template.yaml` | `DeployInVpc=false` で実行。`true` は cfn-lint の確認だけ |
| 内容のハッシュ入りの成果物キー、レイヤーの `Retain`、`deploy.sh --skip-layer`、`--layer-key`、`--code-key` | `deploy.sh`、`template.yaml` | 実行。変更したハンドラーと作り直したレイヤーが再デプロイのあとで動き、ロールバックの 2 つの形も動いた |
| `Errors`、`Throttles`、p95 `Duration`、`QueryFailures`（`query_failed` へのメトリクスフィルター）のアラームと `ReservedConcurrentExecutions` | `template.yaml` | アラームは `OK` で作成。予約済み同時実行数を 1 に設定（[先の記録](../../verification-pack/duckdb-local/evidence/2026-12-25/evidence-record.yaml)）。失敗するクエリ 2 回で `QueryFailures` の合計が 2 になり、`QueryFailuresAlarm` が `ALARM` になった。`Errors` のアラームは `OK` のまま。ほかの関数のアラームを `ALARM` にした実行はなし |
| DuckDB エンジン、`EnforceWorkGroupConfiguration`、有効な値の一覧から選ぶ DPU の範囲、アラームを持つ `AWS::Athena::WorkGroup` | `athena-workgroup.yaml` | 実行。エンジンは `DuckDB`、DPU の範囲 1〜4 が返り、クエリ 1 件が成功した。一覧にない値は CloudFormation と cfn-lint が拒否し、最大値が最小値を下回る値は Athena が拒否した（スタックはロールバック） |

- **ノートブック。** `notebooks/01_local_queries.py`、`02_pushdown_verification.py`、`03_write_back.py` は、キーを SQL 文として設定する代わりに `credential_chain` のシークレットを作ります。確認したのはシークレットの作成だけ（ローカルの SSO 認証情報、アクセスポイントなし）で、データに対してノートブックは実行していません。`02_pushdown_verification.py` は読み取りバイト数を記録しません。この要望の部分は実装していません（理由: 時間）。
- **コードにないこと。** DuckDB の中で失敗したクエリは `statusCode` 500 として返り、Lambda のエラーとして数えられません。`QueryFailuresAlarm` が数えます（[監視と対応手順](#監視と対応手順)を参照）。`lock_configuration` の設定はハンドラーでは適用していません。
- **Lambda の配置。** 既定は VPC の外（`DeployInVpc=false`）で、Internet-origin のアクセスポイントに合います。VPC に接続した関数（`DeployInVpc=true`。どの実行でもデプロイしていません）では、S3 ゲートウェイエンドポイントが Internet-origin のアクセスポイントへのアクセスを妨げることがあります（[ネットワーク](fsx-ontap-s3ap-networking.md)）。NAT ゲートウェイを使うか、VPC-origin のアクセスポイントと S3 インターフェイスエンドポイントを使います。拡張を同梱すれば、VPC に接続した関数は、拡張のダウンロードのための外向きのインターネット通信が不要になります。
