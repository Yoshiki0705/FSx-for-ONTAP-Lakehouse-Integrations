# 主張一覧 × 判定表（段階 1 の初版）
作成日: 2027-01-02（JST）。対象は `integrations/databricks/README.md`、`docs/en/databricks-standard-s3-unstructured-poc.md`、`docs/en/blocker-tracker.md`（BLK-001）、`docs/en/compatibility-matrix.md` の Databricks の行。JA は同じ主張を持つ前提で、全文の照合は段階 3 で行う。
判定: 公式仕様 / 公開事例 / 実機で観測 / 推定 / 未確認。「要再現」は段階 2 で再実行する。出典 A-n は [desk-research-sources.md](desk-research-sources.md)。

| # | 現行の主張 | 判定 | 根拠 | 修正案 |
|---|---|---|---|---|
| 1 | README 冒頭「Experimental」。UC は access point 上で登録でき、読み取りは拒否される | 実機で観測（2026-08-12、1 環境） | BLK-001、`file-type/evidence/2026-08-12/` | 要再現。日付と環境を冒頭の表に置く |
| 2 | 「S3 Access Point ARNs are not a supported storage target for UC External Locations」 | 公式仕様の不在（外部ロケーション文書に access point の記載が 0 件。2027-01-02 取得） | A-1 | 「公式ドキュメントに記載がない」と書く。「非対応と明記されている」とは書かない。リリースノートと他の文書は未取得 |
| 3 | 登録は通り、読み取りは 403。原因は UC が発行するセッションポリシーがバケット形式の ARN | 実機で観測（エラー原文は access point ARN を名指し）。「UC のセッションポリシーがバケット形式」は推定を含む | BLK-001 | 要再現。エラー文が示す範囲と推定を分ける |
| 4 | 外部 ID は metastore ID ではなくアカウント UUID。IAM ポリシーは access point ARN を要する | 実機で観測（1 回） | BLK-001 | 要再現 |
| 5 | `access_point` フィールドは現行ドキュメントにないので文書から削除した | 公式仕様の不在（2026-12-31、2027-01-02） | A-1 | 維持。Part 2 は設定したと記述しており、UI と API の現行状態を段階 2 で確認 |
| 6 | README 本文に `access_point` フィールドを使う表・手順が残っている（84、179、222、322 行付近） | 矛盾（冒頭は削除、本文は使用） | README 内 | 日付つきの過去の観測に直すか削除 |
| 7 | 「partially. File-level read works under UC governance」（Partner Quick Reference） | 矛盾（冒頭は読み取り拒否） | README 内 | 削除して冒頭の表へ統一 |
| 8 | 勧める先として Snowflake External Table と Athena を挙げる | 推定（根拠が文中にない） | — | 用途別の選び方の表に置き換える。対等な書き方にする |
| 9 | インスタンスプロファイル + boto3 は動くが UC ガバナンスを迂回する | 実機で観測（2026-05、2026-08） | matrix | 要再現。迂回を「UC の権限と監査の対象外」と具体的に書く |
| 10 | NFS のカーネルマウントは seccomp で阻止 | 実機で観測（1 環境、Dedicated クラスター） | BLK-007 | ランタイム版と日付を付ける |
| 11 | 外部テーブルの CREATE TABLE は `UC_CLOUD_STORAGE_ACCESS_FAILURE` | 実機で観測（2026-08-12） | matrix | 要再現 |
| 12 | Delta の書き込みと MERGE は conditional writes 非対応とリネームのため不可 | conditional writes 非対応は公式仕様。Delta への影響は推定 | A-2 | 「推定」を明記 |
| 13 | Auto Loader のファイル通知モードは S3 イベント非対応のため不可 | 公式仕様（GetBucketNotificationConfiguration が Not supported）。登録 API は表にない | A-2 | 「通知設定の取得 API が非対応。表は一部の一覧」と書く |
| 14 | 標準 S3 へ置けば `ai_query`、`ai_parse_document`、`FILE EXTERNAL`、AI Functions、Genie が動く（2026-09-23、us-west-2 ワークスペース、Serverless SQL Warehouse Small） | 実機で観測（約 3 か月前）。モデル名は変わりうる | PoC 文書 | 要再現。現行のモデル名を確認。Vector Search は ONLINE に到達せず |
| 15 | PoC 冒頭の「Verified」と Evidence tier の語 | 表記の問題（読者向けの文に検証ラベル） | AGENTS.md、writing-style | 平易な語へ |
| 16 | PoC のワークスペースは us-west-2、バケットは ap-northeast-1 | 条件の記載あり。クロスリージョンの影響は未記載 | PoC 文書 | 影響を「測っていない」と書くか測る |
| 17 | 「互換表で Presign は Not supported」（PoC 2.4） | 古い。AWS の現行表は Presign: Supported | A-2 | 現行に直す |
| 18 | File Events は `s3:GetBucketNotification` がなく失敗 | 実機で観測（2026-09-23、CloudTrail 13 回） | PoC 2.3、2.5 | 維持 |
| 19 | DataSync が FSx for ONTAP → S3 の「唯一の検証済みの同期手段」 | 誤り。AWS の現行文書は CopyObject と UploadPartCopy を Access Point → S3 バケットを含む 3 方向で記載 | A-2 | 「唯一」を削除。サーバーサイドコピーは公式記載だけを書く |
| 20 | DataSync のコピー費用「約 $27/月/TB」 | 推定（条件なし、何の費用か不明） | BLK-001 の注記 | Pricing API の値と日付・リージョンを付けるか削除 |
| 21 | Databricks SQL Warehouse は `iceberg_rest` の接続型を持たない | 実機で観測（2026-05）。現行は未再確認 | matrix | 要再現 |
| 22 | Spark クラスターで S3 Tables を Iceberg REST で読める | 未確認（matrix 自身が「Not yet tested」） | matrix | 「未確認」に統一 |
| 23 | Glue HMS Federation で S3 Tables を読める（GA の経路） | 未確認（実行ガイドは本リポジトリの `integrations/iceberg-metadata-catalog/databricks/foreign-iceberg-execution-guide.md`（2026-06-21）にあるが、実行結果の記録は見つかっていない）<!-- spoke-checked: aws-service --> | 同ガイド | 段階 2 で実行するかを G2 で判断 |
| 24 | Snowflake の Managed Iceberg（標準 S3）を Databricks から読める | 未確認（記録なし。Snowflake 側の判定表 #18 も同じ） | — | 段階 2 で実際に読む |
| 25 | OpenSharing: プロトコル層は動作確認、Databricks の受信側は未対応で、年末の提携で対応見込み | プロトコル層は実機で観測（2026-07、2026-12-31）。受信側の見込みは根拠なし | README | 見込みの文は削除 |
| 26 | FILE MANAGED はコピーされ、タグが読めず、DROP TABLE 後もファイルが残る（ベータ） | 実機で観測（2026-08-12） | matrix | ベータは変わりうる。要再現 |
| 27 | ListObjectsV2 の遅延は 1.3〜1.4 倍 | 実機で観測（条件は BLK-006 の節） | BLK-006 | 条件を冒頭の表に引用するか、リンクにする |
| 28 | Help Center にアクセスできず、サポートケースではなく本リポジトリで報告した | 事実だが、新アカウントで状況が変わる | BLK-001 | 新アカウントで確認して更新 |

## 機能ごとのデータの置き場所（初版、段階 2 で確定）
| 機能 | 保管場所 | コピー | 備考 |
|---|---|---|---|
| 標準 S3 の外部ボリューム上の AI 関数 | 標準 S3 | FSx for ONTAP から標準 S3 へのコピーが前提 | DataSync など |
| FILE MANAGED | Databricks 管理のストレージ | あり | 元のファイル名が失われる。ベータ |
| FILE EXTERNAL | 標準 S3（外部ボリューム） | なし（参照のみ） | Access Point 上では読めなかった（2026-08-12） |
| インスタンスプロファイル + boto3 | FSx for ONTAP | なし（ドライバーノードが読む） | UC のガバナンスの外 |
| OpenSharing の資格情報発行 | FSx for ONTAP | なし（ノートブックが読む） | 受信側は未対応 |
| Iceberg（Snowflake の Managed Iceberg、標準 S3） | 標準 S3 | — | Databricks から読めるかは未確認 |

## 代替経路の比較（初版）
| 経路 | データの置き場所 | コピー | サポート状況 | 注意 |
|---|---|---|---|---|
| FSx for ONTAP → DataSync → 標準 S3 → Unity Catalog | 標準 S3 | あり | 標準 S3 は Databricks の公式の対象。DataSync 側は AWS の記載による | コピーの遅延と二重の保管費用 |
| Access Point → S3 サーバーサイドコピー → 標準 S3 | 標準 S3 | あり | AWS の現行文書が同一リージョンの CopyObject と UploadPartCopy を記載。実行結果は公開文書に書かない | 権限と暗号化は AWS 文書の記載どおり |
| Access Point → 外部ロケーション | FSx for ONTAP | なし | Databricks の公開文書に記載なし。読み取りは 2026-08-12 に拒否 | 段階 2 で再確認 |
| Access Point → インスタンスプロファイル + boto3 | FSx for ONTAP | なし | UC のガバナンスの外 | PoC 限定 |

## 段階 2 の結果（2027-01-02、[b-c-d-log.md](b-c-d-log.md)）
| # | 結果 |
|---|---|
| 1、3 | 再現した。新しいアカウント（メタストア us-west-2）で、登録は成功し、`LIST`、`read_files`、`list_files`、`to_file` がすべて失敗。AWS の一時資格情報を使った切り分けで、AWS のエラー文が「セッションポリシーが許可していない」と名指しした。判定: 実機で観測（2 つの日付、2 つの環境） |
| 3 | CloudTrail の `AssumeRole` の記録で、セッションポリシーのリソースが別名をバケット名とした ARN だと確認した（B-5）。推定から実機で観測に変わった。汎用バケットの Access Point でも同じ拒否（B-4）で、FSx for ONTAP に固有ではない |
| 11 | 再現していない。`CREATE TABLE ... LOCATION` は外部ボリュームとのパスの重なりで別のエラー（`PATH_CREATE_TABLE on volume`）になった |
| 4 | 再現した。資格情報の応答の外部 ID はアカウント UUID。IAM ロールは Access Point の ARN を許可した |
| 5、6 | `access_point` フィールドは、画面、CLI v1.34.0、公式文書のいずれにもない。README 本文の記述は日付つきの過去の観測に直した |
| 9 | 再現していない（クラシックコンピュートがない）。2026-05 の過去の観測として日付つきで書く |
| 14 | 再現した（2027-01-02、標準 S3）。`ai_query`（画像）、`ai_parse_document`、FILE EXTERNAL、`ai_classify`、`ai_analyze_sentiment`、`ai_gen`。Genie と Vector Search は C-2、C-3 で再実行。`databricks-claude-3-7-sonnet` は存在しない。モデル名 `databricks-llama-4-maverick` と `databricks-meta-llama-3-3-70b-instruct` は現在も存在 |
| 16 | 標準 S3（ap-northeast-1）を us-west-2 の計算から読めた。クロスリージョン推論の設定は不要だった。データ転送の影響（遅延、費用）は測っていない |
| 19 | 修正済み（「唯一」を削除）。同じ主張が他の 6 文書にあり、4 文書（EN と JA）は修正 |
| 24 | データファイルは読めた。Iceberg テーブルとしては、試した 3 経路（`USING ICEBERG LOCATION`、サーバーレスの `format("iceberg")`、Glue の外部カタログと 4 通りのテーブル定義）で読めなかった。Databricks は Glue 経由の Iceberg を文書化しているので、原因はテーブルの登録のしかたにある可能性がある |
| 14（Genie、Vector Search） | Genie: 1 つの質問に 3 回とも同じ SQL と結果。不合格の件数は期待値と一致し、指摘の合計は期待値と違った（C-2）。Vector Search: 索引は約 19 分で検索できる状態になり、2 つの問い合わせのうち 1 つで期待の行が 1 位（C-3） |

## 未実施・未確認の一覧
| 項目 | 理由 | 必要なもの |
|---|---|---|
| Instance Profile + boto3 の再測定 | この Trial でクラシックコンピュートを作れなかった（作成コマンドが 2 分で完了せず、クラスターは作られなかった） | クラシックコンピュートが使えるワークスペース |
| Iceberg のライブラリで Glue に登録したテーブルでの読み取り | 手作りの定義 4 通りでは読めなかった。ライブラリ経由の登録は試していない | Athena などで登録したテーブル |
| FSx for ONTAP と同一リージョンのワークスペースでの再現 | Trial でリージョンを選べなかった。代わりに、汎用バケットの Access Point を us-west-2 に作り、同一リージョンでも拒否されることを確認した（B-4） | — |
| Databricks のリリースノート、ストレージ資格情報、ボリュームの各文書の全文 | 時間の都合で外部ロケーション文書のみ全文 | 段階 3 の前に追加で読む |
| AWS の Quotas と Performance の全文 | 今回の主張に上限値や性能値を新しく書かなかった | 数値を書く場合は先に読む |
| 公式文書の「唯一」表記の他の箇所 | `known-challenges`（SnapMirror の記述で意味が違う）など。DataSync の表記の修正は 5 文書で実施 | — |
| Databricks へのサポートケース | 起票しない方針（2027-01-02） | — |
