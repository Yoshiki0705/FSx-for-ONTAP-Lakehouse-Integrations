🌐 [English](../en/governance-and-readiness-notes.md) | **日本語**

# FSx for ONTAP S3 Access Points を使う Databricks のガバナンスと AI 準備の補足

このページは、記事 [Databricks and FSx for ONTAP S3 Access Points](https://dev.to/aws-builders/databricks-and-fsx-for-ontap-s3-access-points-a-layer-by-layer-validation-of-observed-boundaries-p4d) を短くしたときに本文から外した、ガバナンス、ML の境界、準備の確認項目の置き場です。Amazon FSx for NetApp ONTAP のデータを S3 Access Points 経由で Databricks から読む概念実証（PoC）向けの設計上の指針で、法務・コンプライアンス・規制上の判断ではありません。チェックリストはご自身のレビューの手がかりであり、認証ではありません。

測定に基づく記述は、行ごとに出典を示します。測定は [`verification-pack/databricks/`](../../../../verification-pack/databricks/) に記録した環境（AWS 上の Databricks、DBR 17.3 LTS、東京リージョン、2026-05 〜 2026-08）で行いました。このページの作成時（2026-12-23）に再測定はしていません。

## アクセス経路ごとのガバナンス

| アクセス経路 | Unity Catalog が統制するもの | 検証での状態 | 出典 |
|---|---|---|---|
| アクセスポイントのエイリアスに対する External Location | 権限、リネージ、タグ、マスク（読み取りが通る場合） | 登録は成功、読み取りはダウンスコープされたセッションポリシーで拒否 | [BLK-001](../../../../docs/ja/blocker-tracker.md)、[`access-point-field-test-result.json`](../../../../verification-pack/databricks/uc-external-location/access-point-field-test-result.json) |
| ドライバーノードでの Instance Profile + boto3 | Unity Catalog の統制外。IAM ロールとアクセスポイントで制限 | ドライバーノードでのファイル読み取りは成功 | [Analytics & AI デモガイド](ai-demo-guide.md)（現在のステータス一覧） |
| Executor 規模での Instance Profile + boto3 | 同上 | 未検証。managed VPC での試行は timeout、customer-managed VPC での実行は未実施 | [`executor-scale-managed-vpc-result.json`](../../../../verification-pack/databricks/instance-profile-boto3/executor-scale-managed-vpc-result.json) |
| ノートブックの `%sh` セルからのカーネル NFS マウント | ファイルシステム層で、Unity Catalog の統制外 | `tmpfs` はマウントできたが、`mount` は `access denied by server`。init スクリプトとユーザー空間クライアントでのマウントは未実施 | 上記の記事（Approach 2 と 3） |

CloudTrail のデータイベントなど、有効にした AWS 側の監査イベントには、インスタンスプロファイルによる S3 API 呼び出しが残ります。Unity Catalog のリネージ、テーブル単位の権限、Databricks のその他のガバナンス機能の代わりにはなりません。

ほかの読み取り経路（Athena、Glue、EMR Serverless、Amazon Bedrock Knowledge Bases）は、AWS IAM、アクセスポイント、各サービスのロールで統制されます。比較は [エンジン選択ガイド](../../../../docs/ja/engine-selection-guide.md) を参照してください。

## Unity Catalog を経由しない場合の ML の境界

boto3 でオブジェクトを読んでも、それだけでは後段の ML ワークフローがガバナンスの下に入りません。Instance Profile 経路で読んだデータを ML や GenAI に使うときは、次を行います。

- 派生データセットは、Unity Catalog の管理ロケーションなどガバナンスされたストレージに登録する
- 実験は [MLflow](https://docs.databricks.com/en/mlflow/index.html) で追跡する
- 該当する場合、モデルは [Unity Catalog](https://docs.databricks.com/aws/en/catalog-explorer/explore-models) に登録する。Unity Catalog はそこでモデルのアクセス制御、監査、リネージを提供すると記載しているため、生データの読み取り経路が統制外でも、モデルのライフサイクルは統制できる
- 元データのアクセス経路（アクセスポイントのエイリアス、プレフィックス、時刻）を記録する
- 学習データのリネージを Databricks 内で取得するか、外部で管理するかを記録する
- Unity Catalog のガバナンスと両立するアクセスモードの計算リソースを使う

## AI と RAG のデータ準備チェックリスト

FSx for ONTAP 上のデータを AI、RAG、GenAI のパイプラインに向ける前に答える項目です。

- [ ] 文書を機密度で分類しているか
- [ ] ファイル単位の権限を維持するか、パイプライン用に作り直すか
- [ ] 絞り込みと検索のためのメタデータ（ファイル種別、日付、所有者）があるか
- [ ] 鮮度の要件（リアルタイム、日次、週次）を決めているか
- [ ] 読み取り専用で足りるか、書き戻しが必要か
- [ ] 生成物を後段で使う前に、人のレビューが要るか
- [ ] 検索結果を権限に応じて絞る必要があるか（各ユーザーは読める文書だけを見る）

権限に応じた検索が必要なときは、構築の前に次のどれかを選びます。

- ソース側で強制する: ユーザーまたはグループごとにアクセスポイントを分け、それぞれにスコープ済みのファイルシステムユーザーを割り当てる
- 権限を作り直す: ファイル単位の ACL を検索可能なメタデータストアに取り出し、クエリ時に絞り込む
- 検索後に、認証済みユーザーのグループ情報で絞り込む
- 認可モデルの責任者が承認するまで進めない

Unity Catalog を経由しない経路で PoC を行う場合に記録しておく承認項目は、許可するプレフィックス、許可する操作、ログの要件、有効期限、承認記録の保管場所、インシデント時の連絡先、承認を見直す日です。

## 本番向け ONTAP 堅牢化チェックリスト

検証は堅牢化した構成ではなく、テスト用の設定で行いました。記録に残る Executor 規模の実行では、アクセスポイントのファイルシステムユーザーは `root` でした。本番で使う前に、次を確認します。

- [ ] エクスポートポリシーのクライアント範囲を分析用サブネットに限定する
- [ ] `rw=any` と `superuser=any` を避け、セキュリティフレーバーを明示する
- [ ] アクセスポイントのファイルシステムユーザーを、root（UID 0）ではなく最小権限の NAS ユーザーに割り当てる
- [ ] アクセスポイントが有効な間の NFS と SMB の ACL の挙動を確認する
- [ ] S3 API のアクセスがファイル単位の権限に従うことを確認する
- [ ] 必要に応じて ONTAP の監査証跡を取得する（[ONTAP FPolicy](https://docs.netapp.com/us-en/ontap/nas-audit/index.html)）
- [ ] ジャンクションパスとボリュームの範囲を文書化する
- [ ] スループットの競合が懸念なら、分析用ボリュームを本番の NFS・SMB ボリュームから分ける

## Databricks PoC の事前確認の質問

1. 対象のファイルは NFS、SMB、またはその両方のどれにあるか
2. ワークロードは、読み取り専用の分析、非構造化オブジェクトの処理、Delta への書き込みのどれか
3. Unity Catalog のリネージは必須か
4. 規制対象のデータセット（例: PHI、PII、金融）か
5. PoC を、専用のインスタンスプロファイルと限定したプレフィックスで実行できるか
6. 必要な同時実行数とデータ量はいくらか
7. Executor 規模の Spark 処理が必要か、ドライバーのみで足りるか
8. FSx for ONTAP のスループットへの影響が見えたとき、許容できるロールバックは何か
9. Unity Catalog を経由しない経路を誰が承認するか
10. セキュリティレビューが求める証跡は何か

ベンダーに依存しない初回ミーティング用の一覧は [Discovery Questions](../../../../poc-templates/templates/ja/discovery-questions.md) を参照してください。
