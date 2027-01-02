# エンジン選定ガイド

[English](../en/engine-selection-guide.md) | **日本語**

> FSx for ONTAP S3 Access Point のユースケースに応じて、コスト・ガバナンス・AI 対応度から適切な分析エンジンを選択するためのガイド。

---

## クイック判断テーブル

| 主要な質問 | 推奨エンジン | アクセスパターン | ガバナンス | AI 対応度 | PoC コスト (1日) |
|---|---|---|---|---|---|
| 「NAS データを最安で検索したい」 | DuckDB Lambda | ロード不要 | IAM ロール、アクセスポイントポリシー、ファイルシステムユーザー。列・行の制御はなし | 発見 / プロファイリング | ~$0.01 |
| 「サーバーレス SQL、インフラ不要」 | Athena | ゼロコピー | Glue + Lake Formation | 発見 → キュレーション | ~$0.05 |
| 「DuckDB 方言のサーバーレス SQL」（プレビュー） | Athena の DuckDB エンジン | ロード不要 | Glue（プレビューでは Lake Formation 管理のロケーションを読めない） | 発見 → キュレーション | DPU ミリ秒で課金。[DuckDB エンジンのクエリ費用の見積もり](#duckdb-エンジンのクエリ費用の見積もり)と[実測した 1 回](../../integrations/duckdb/docs/ja/README.md#reinvent-2026-以降の-aws-上の-duckdb)を参照 |
| 「Spark ETL で書き戻しが必要」 | EMR Serverless | ゼロコピー (読み取り) + FSx for ONTAP に書き込み | IAM | Parquet / Iceberg 作成 | ~$0.50 |
| 「DWH JOIN + エンタープライズガバナンスが必要」 | Redshift Spectrum + Lake Formation | ゼロコピー | Lake Formation (列/行/タグ) | ガバナンス付き分析 | ~$1.50 |
| 「NAS データで AI（要約、RAG、感情分析）」 | Snowflake External Table + Cortex | ゼロコピー | Snowflake RBAC + Tags | AI 対応 (Cortex AI 即時利用可) | ~$5 |
| 「Databricks 利用中、フル UC + ML が必要」 | DataSync → S3 → UC | S3 同期あり | Unity Catalog (フル) | フル ML/AI (Mosaic AI, Feature Store) | ~$10 |
| 「FSx for ONTAP に Iceberg や Delta を書ける？」 | Iceberg: Athena と Glue Data Catalog なら可（小さなテーブルで実測）。Delta Lake: 不可（HTTP 501）。Hudi: 未検証 | 読み取り: ゼロコピー。書き込み: 書き手による（[テーブル形式](#オープンテーブルフォーマットの考慮事項)） | エンジンに依存 | エンジンに依存 | ~$0.50 |

---

## FSx for ONTAP + S3 AP が適するケース (vs S3 のみ)

| 検討事項 | S3 のみ | FSx for ONTAP + S3 AP |
|---|---|---|
| 既存 NFS/SMB ワークロード | マイグレーションまたはデュアルパス維持が必要 | 変更不要 — 既存アプリは NFS/SMB を継続 |
| ストレージ効率 | 重複排除/圧縮なし | ONTAP 重複排除 + 圧縮 (1.5–2x 典型) |
| ポイントインタイムリカバリ | S3 Versioning (オブジェクト単位、大規模で高コスト) | ONTAP Snapshot (ボリューム単位、瞬時、スペース効率良) |
| 開発/テストデータプロビジョニング | フルコピーが必要 | FlexClone (瞬時ゼロコピークローン) |
| マルチプロトコルアクセス | S3 のみ | NFS + SMB + S3 で同一データに同時アクセス |
| アプリケーション変更の要否 | 必要 (S3 SDK に書き換え) | 不要 (NFS/SMB そのまま、S3 AP は追加的) |

---

## エンジン別アーキテクチャパターン

### パターン A: 読み取り専用分析 (Athena, DuckDB, Redshift Spectrum)

```
分析エンジン → (S3 API) → S3 Access Point → FSx for ONTAP Volume
```

- External Table / External Stage として登録
- Parquet、CSV、JSON、ORC ファイルを直接クエリ
- FSx for ONTAP への書き戻し不要

### パターン B: 読み書き ETL (EMR Spark, Glue)

```
FSx for ONTAP → S3 AP → EMR/Glue (変換) → S3 AP → FSx for ONTAP (キュレーション済み)
```

- Raw → Bronze → Silver → Gold（メダリオン）
- Parquet/CSV の書き戻しは動作。Iceberg は書き手によって変わり、Delta Lake は動作しない（[テーブル形式](#オープンテーブルフォーマットの考慮事項)）

### パターン C: 外部プラットフォーム + S3 AP ARN (Snowflake)

```
Snowflake → External Stage (AWS_ACCESS_POINT_ARN) → S3 AP → FSx for ONTAP
```

- ステージ設定で明示的に AP ARN を指定
- SELECT + External Table の完全サポートを確認済み（[実測記録](../../verification-pack/snowflake/evidence/2026-05-24/evidence-record.yaml)、ap-northeast-1）

### パターン D: 同期ベース (Databricks)

```
FSx for ONTAP → DataSync → S3 → Unity Catalog (Delta テーブル)
```

- プラットフォームが S3 AP ARN を直接利用できない場合に使用
- レイテンシ追加（同期間隔）だがフルプラットフォーム機能が利用可能

### パターン E: OpenSharing（ゼロコピーガバナンスアクセス）— provider 側は検証済み、ネイティブ recipient は未検証

```
FSx for ONTAP → OpenSharing Server → Catalog → Lakehouse Compute
```

- provider 側は検証済み: OpenSharing サーバーが prefix 単位に絞った STS credential（ディレクトリアクセス）を発行し、recipient はその credential で FSx for ONTAP の S3 Access Points を直接読める。Presigned URL も動作したが、補助の経路（[詳細](opensharing-integration-analysis.md)）
- 未検証: FSx for ONTAP の S3 Access Points を裏にした share を、Unity Catalog の recipient がネイティブに消費できるか
- リファレンスサーバー: [opensharing-server](../../integrations/opensharing-server/README.md)
- [OpenSharing 統合分析](opensharing-integration-analysis.md) を参照

---

## オープンテーブルフォーマットの考慮事項

FSx for ONTAP S3 Access Points は条件付き書き込み (`If-None-Match`) をサポートしていません。これによる各フォーマットの挙動は次のとおりです。

| フォーマット | 読み取り | 書き込み |
|---|---|---|
| Delta Lake | 動作 | HTTP 501 を返す |
| Apache Iceberg、カタログ = AWS Glue Data Catalog、書き手 = Athena エンジンバージョン 3 または Athena の DuckDB エンジン（プレビュー） | 動作（2026-08-06 と 2026-12-24、小さなテーブル） | 動作。コミットはカタログ上のポインタ更新で、アクセスポイントへの条件付き書き込みではない（[Iceberg 仕様](https://iceberg.apache.org/spec/)「Metastore Tables」）。データ、delete、メタデータのファイルがアクセスポイント上にあった |
| Apache Iceberg、書き手 = EMR Serverless の Spark + S3FileIO | 未検証 | 失敗（エイリアスで `NullPointerException`、2026-08） |
| Apache Hudi | 未検証 | 未検証 |

推奨アプローチは、書き手を先に選ぶことです。測定した実行では、Athena と Glue Data Catalog の組み合わせがアクセスポイントに Iceberg を書けました。書き手がこれ以外の場合や Delta Lake の場合は、FSx for ONTAP から S3 Access Points 経由でソースデータを読み取り、マネージドテーブルはネイティブ S3 に書き込みます。詳細と証跡は[互換性マトリクス](compatibility-matrix.md)にあります。

### Iceberg のフォーマットバージョン

Athena のエンジンバージョン 3 は Iceberg v2 のテーブルを作ります（[AWS ドキュメント](https://docs.aws.amazon.com/athena/latest/ug/querying-iceberg-creating-tables.html)）。Iceberg v3 は position delete ファイルを deletion vector に置き換えます（[Iceberg 仕様](https://iceberg.apache.org/spec/)）。AWS は、エンジンバージョン 3 が v3 のテーブルを読み書きできないこと、v2 から v3 へのアップグレードが一方向であることを記載しています（[AWS 規範ガイダンス、2026-12-25 に確認](https://docs.aws.amazon.com/prescriptive-guidance/latest/apache-iceberg-on-aws/working-with-iceberg-tables-by-using-athena-sql-queries.html)）。AWS の発表記事は、DuckDB エンジンが v3 を読み書きできると述べています（[記事、2026-12-25 に確認](https://dev.to/aws/duckdb-meet-amazon-athena-2lj4)）。この 2 つは別のエンジンについての記述で、このリポジトリはどちらも試していません。エンジンバージョン 3 は、DuckDB エンジンが書いたテーブルに `OPTIMIZE` と `VACUUM` を実行できるエンジンでもあります。エンジンバージョン 3 が読む、またはメンテナンスする必要があるテーブルは、format-version 2 のままにしてください。このリポジトリは v2 だけを試しました。未実施: アクセスポイント上の v3 テーブル、v3 に対する DuckDB エンジン、v3 に対する DuckDB 2.0.1 の `iceberg` 拡張。

### このリポジトリで使う名前

- **Athena の DuckDB エンジン**: ワークグループのエンジン（プレビュー）。
- **DuckDB の Athena 拡張**: ノートブックやノート PC から、そのワークグループを `ATTACH` する DuckDB の拡張。
- **Lambda 上の DuckDB**: 自分の関数に入れるオープンソースのライブラリ。

プレビューの設計と運用の要点は、[DuckDB の設計と運用](duckdb-design-and-operations.md)にあります。

### Iceberg によるマルチプラットフォームブリッジ

Snowflake と Databricks を両方使う環境では、オープン Iceberg フォーマットでクロスプラットフォーム共有が可能:

```
FSx for ONTAP (ソース) → S3 AP / DataSync → S3 → Snowflake Managed Iceberg Table
                                                          ↓
                                                同一 Iceberg on S3
                                                          ↓
                                    Athena (Glue のテーブル経由で読み取り)
```

2027-01-02 に、小さなテーブルで測定しました。Snowflake が Managed Iceberg テーブルを標準 S3 のバケットに書き、Athena が Glue のテーブル経由で同じ行を読みました。2027-01-03 には、Databricks の Unity Catalog が、Snowflake のカタログのフェデレーション（Snowflake への接続に作る外部カタログ）で同じ種類のテーブルを読み、同じ値を返しました。それ以前の、Glue に手作業で登録したテーブル定義では、テーブルとして読めていませんでした。この経路では Databricks がファイルを直接読むため、Snowflake のマスキングポリシーと行アクセスポリシーは適用されず、Unity Catalog の行フィルターと列マスクは適用されました（[検証記録](../../verification-pack/snowflake/evidence/2027-01-03/iceberg-federation-log.md)）。EMR は試していません。図には、2027-01-02 に確認したエンジンを描いています。データの所有権はバケットの所有者に残り、各プラットフォームが独自のガバナンスレイヤーを適用します。

---

## コスト比較サマリ

| エンジン | 月額コスト (アイドル) | クエリ単価 | 適する用途 |
|---|---|---|---|
| DuckDB Lambda | $0 | ~$0.00001（計算値。条件は表の下） | アドホック探索、プロファイリング |
| Athena | $0 | $5/TB スキャン | サーバーレス SQL、低頻度クエリ |
| Athena の DuckDB エンジン（プレビュー） | $0 | 1 DPU 時間あたり 0.35 USD（[Athena の料金ページ](https://aws.amazon.com/athena/pricing/)の例の単価、2026-12-25 に確認）、ミリ秒単位、最小 100 ミリ秒 | DuckDB 方言のサーバーレス SQL。Delta Lake、Hudi、ORC、Lake Formation 管理のロケーションはエンジンバージョン 3 に残す |
| EMR Serverless | $0 | ~$0.05/ジョブ (小規模) | ETL、Spark ワークロード |
| Redshift Spectrum | クラスターコスト | $5/TB スキャン | エンタープライズ DWH + ガバナンス |
| Snowflake | クレジットベース | ~$2/クレジット | マルチクラウド、AI/Cortex |
| Databricks (DataSync 経由) | クラスター/サーバーレス | DBU ベース | フル ML/AI プラットフォーム |

DuckDB Lambda のクエリ単価は、arm64 の Lambda の GB 秒単価にリクエスト料金を足し、1,024 MB の関数が 0.05〜1.7 秒動くとして計算しました（144 KB のファイルでの 2026-12-24 の測定値）。アクセスポイントのリクエスト料金と NAT Gateway は含みません。計算値で、実測ではありません。Lambda の単価は今回の編集では調べていません。

ストレージ側の費用: ファイルシステムのプロビジョンドスループットキャパシティは、クエリを実行するかどうかにかかわらず課金されます。分析のスキャンが NFS や SMB のクライアントに必要なスループットを使うと、増やした MBps もクエリの費用になります。[ライブのボリュームか、コピーか](duckdb-design-and-operations.md#ライブのボリュームとコピーの選択)を参照してください。

### DuckDB エンジンのクエリ費用の見積もり

費用 = 使用した DPU × 実行秒 × 0.35 ÷ 3,600（最小 100 ミリ秒。[Athena の料金](https://aws.amazon.com/athena/pricing/)、2026-12-25 に確認）。Athena はワークグループの DPU の範囲の中で計算サイズを選ぶため、テーブルのレイアウトで請求額が変わります。公開されている 1 件の測定（東京、TPC-DS SF10 の Iceberg v2 テーブル、[出典](https://nttdocomo-developers.jp/entry/2026/12/24/090000_14)、2026-12-25 に確認。ここでは再現していません）では、コンパクション前（データファイル 1,498、delete ファイル 51,875）に 12 DPU で約 100 秒、1 クエリ約 0.116 USD でした。`OPTIMIZE ... REWRITE DATA USING BIN_PACK` の後は 1.5〜1.9 秒、約 0.00008 USD でした。出典は、コンパクション後は 1 クエリあたり 1 DPU 秒未満と報告しているため、式では約 0.0001 USD 以下になります。0.00008 USD は出典の数字です。同じクエリのエンジンバージョン 3 は、スキャン量で 0.00005〜0.0004 USD でした。このリポジトリはこれらの数値を測っていません。このリポジトリの実行では DPU の値が返らなかったためです（[運用ページ](duckdb-design-and-operations.md#コストと制御)を参照）。

詳細なコストモデリングは [コスト見積もり](../adoption-guide/cost-estimation-ja.md) を参照。

---

## 関連リソース

- [互換性マトリクス](compatibility-matrix.md) — プラットフォーム対応状況の詳細
- [アーキテクチャ](architecture.md) — システムアーキテクチャ全体
- [業界別ソリューションカタログ](industry-solution-catalog.md) — 26 業界の推奨パターン
- [PoC 実行ガイド](../implementation-guide/poc-execution-guide-ja.md) — ステップバイステップのデプロイ手順
