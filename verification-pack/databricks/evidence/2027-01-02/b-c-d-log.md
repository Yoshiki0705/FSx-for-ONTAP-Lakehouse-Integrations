# 段階 2 の実行ログ（論点 B、C、D）
実施日: 2027-01-02（JST）。識別子（アカウント ID、バケット名、Access Point の名前と別名、ワークスペースの URL、メールアドレス）は伏せている。

## 環境条件
| 項目 | 値 |
|---|---|
| Databricks | Trial（AWS）。Unity Catalog のメタストアのリージョンは us-west-2（ワークスペースのリージョンを選べなかった）。SQL Warehouse は Serverless Starter（Small、PRO）1 個。クラシックコンピュートは作成を試みたが、2 分待っても完了せず、クラスターは作られなかった |
| Databricks CLI | v1.34.0（OAuth、リポジトリ外に導入） |
| FSx for ONTAP | ap-northeast-1。Access Point は UNIX ユーザー（root）、ネットワークオリジンは Internet。ファイルシステムの ONTAP バージョンは今回取得していない |
| AWS | ap-northeast-1 の Access Point と標準 S3 バケット。Databricks の計算は us-west-2 なので、クロスリージョンの読み取りになる |
| 設定変更 | 一時資格情報を AWS CLI で使うため、メタストアの external_access_enabled を有効にした（既定は無効で、無効だと `External Data Access from non Databricks Compute environment is disabled` で拒否された） |

## B-1 外部ロケーションと外部ボリュームの作成と読み取り（Access Point の別名）
| 操作 | 結果 |
|---|---|
| ストレージ資格情報（IAM ロール、外部 ID は Databricks のアカウント UUID、自己引き受けあり） | 作成できた。API の応答の外部 ID はアカウント UUID |
| 外部ロケーション（URL は `s3://<AP_ALIAS>/<prefix>/`、検証あり） | 作成できた。`effective_enable_file_events: true` |
| 外部ボリューム | 作成できた |
| `LIST '/Volumes/.../ap_vol/'` | 失敗（1 回）。`[UNAUTHORIZED_ACCESS] ... operation: head, statusCode: 403` |
| `read_files('.../root.csv')` | 失敗。`/<prefix>/root.csv/_delta_log: Request failed, cloud: s3, operation: head, statusCode: 403` |
| `list_files('.../dir001')` | 失敗。`[LIST_FILES_AUTHORIZATION_ERROR.ON_PATH]` |
| `to_file(...)`（FILE EXTERNAL 列への挿入） | 失敗。`[TO_FILE_READ_UNAUTHORIZED]` |
| `CREATE TABLE ... USING CSV LOCATION 's3://<AP_ALIAS>/...'` | 失敗。`Unsupported path operation PATH_CREATE_TABLE on volume`（外部ボリュームと重なるパスだったため。外部ボリュームを削除した状態での再試行は未実施） |

IAM ロールには Access Point の ARN（`arn:aws:s3:<region>:<acct>:accesspoint/<name>` とその `/object/*`）を許可した。Access Point のポリシーにも、そのロールを許可する文を追加した。

## B-2 Access Point を指定するフィールド
| 確認先 | 結果 |
|---|---|
| 外部ロケーションの手動作成画面（2027-01-02） | 名前、ストレージ種別、URL、ストレージ資格情報、コメント、読み取り専用、フォールバックモード、暗号化アルゴリズム、ファイルイベント種別。access point に相当する項目はない |
| Databricks CLI v1.34.0 の `external-locations create` のオプション | `--comment`、`--enable-file-events`、`--fallback`、`--read-only`、`--skip-validation` など。access point に相当する項目はない |
| 公式の外部ロケーション文書（`.md` 版、全文） | access point と別名の記載が 0 件 |

## B-3 Databricks の外で、UC が発行した一時資格情報を AWS CLI で使った切り分け
`/api/2.0/unity-catalog/temporary-path-credentials`（PATH_READ）で発行した資格情報を、同じ端末から使った。資格情報の値は出力していない。

| 対象 | 操作 | 結果 |
|---|---|---|
| Access Point（ap-northeast-1） | `list-objects-v2` | 失敗。`is not authorized to perform: s3:ListBucket on resource: "arn:aws:s3:ap-northeast-1:<acct>:accesspoint/<name>" because no session policy allows the s3:ListBucket action` |
| Access Point | `get-object`（root.csv） | 失敗。`... s3:GetObject on resource: "arn:aws:s3:ap-northeast-1:<acct>:accesspoint/<name>/object/<prefix>/root.csv" because no session policy allows the s3:GetObject action` |
| 標準 S3（同じ種類のロール、同じ手順） | `list-objects-v2`、`get-object` | どちらも成功（一覧 3 件、36 バイトのオブジェクトを取得） |

判定: 拒否の層は、発行されるセッションポリシーである。AWS のエラー文が「どのセッションポリシーも許可していない」と名指しする。セッションポリシーの中身は、B-5 で CloudTrail から読んだ。
インスタンスプロファイル + boto3 の経路は、クラシックコンピュートが使えなかったため、今回は実行していない。

## C 標準 S3 の外部ボリューム上の AI 関数（us-west-2、Serverless SQL Warehouse Small、2027-01-02）
| 関数 | 結果 |
|---|---|
| `list_files`、`read_files`（CSV） | 成功 |
| `ai_query('databricks-llama-4-maverick', ..., files => content)`（画像） | 成功。画像の内容を 1 文で説明した |
| `ai_parse_document(content)`（PDF） | 成功。見出しと本文の要素を抽出 |
| `ai_analyze_sentiment`、`ai_classify`（CSV 3 行） | 成功 |
| `ai_gen` | 成功 |
| `ai_query('databricks-meta-llama-3-3-70b-instruct', ...)` | 成功 |
| `ai_query('databricks-claude-3-7-sonnet', ...)` | 失敗。`does not exist or is not accessible`（2026-09 の PoC でも存在せず） |
| FILE EXTERNAL 列（`CREATE TABLE ... (file FILE EXTERNAL)`、`INSERT ... to_file(path)`） | 成功。`DESCRIBE` は `file external`。`ai_parse_document(file)` も成功。列の型の宣言が必須で、宣言しない CTAS は `FILE_TYPE_UNKNOWN_WRITE` で失敗 |
| Genie | 下の C-2 を参照 |
| Vector Search | 下の C-3 を参照 |

モデルのエンドポイントは 52 個が一覧に出る。2026-09 の PoC で使ったモデル名は `databricks-llama-4-maverick`、`databricks-meta-llama-3-3-70b-instruct`、`databricks-gte-large-en` が現在も存在し、`databricks-claude-3-7-sonnet` は存在しない。クロスリージョン推論の設定を変えずに動いた。標準 S3 は ap-northeast-1 で、計算は us-west-2 である。

## B-4 対照: 汎用バケットの Access Point（レビューの助言で追加）
目的: 拒否が FSx for ONTAP に固有か、S3 の Access Point 全般かを分ける。同一リージョン（us-west-2）の対照も兼ねる。
準備: 使い捨ての汎用バケットを ap-northeast-1 と us-west-2 に 1 つずつ作り、それぞれに Access Point を 1 つ作った。1 つの IAM ロール（1 つのストレージ資格情報）に、2 つのバケットと 2 つの Access Point の読み取りを許可した。外部ロケーションを 4 つ作った（Access Point の別名 2 つ、バケット 2 つ）。

| 外部ロケーションの URL | `read_files` | `list_files` | 一時資格情報 + AWS CLI |
|---|---|---|---|
| 汎用バケットの Access Point の別名（ap-northeast-1） | 失敗（`[UNAUTHORIZED_ACCESS] ... statusCode: 403`） | 失敗（`LIST_FILES_AUTHORIZATION_ERROR`） | 失敗。`no session policy allows`。リソースは元のバケットの ARN |
| 汎用バケットの Access Point の別名（us-west-2、コンピュートと同一リージョン） | 失敗（403） | 失敗 | 失敗。同上 |
| 汎用バケット（ap-northeast-1） | 成功（3 行） | 成功（2 件） | 成功 |
| 汎用バケット（us-west-2） | 成功（3 行） | 成功（2 件） | 成功 |

判定: 汎用バケットの Access Point でも同じ拒否が起きた。FSx for ONTAP に固有ではない。同一リージョンでも拒否されたので、リージョンの違いは原因ではない。

## B-5 Unity Catalog が発行したセッションポリシー（CloudTrail）
CloudTrail の管理イベント履歴（us-west-2、`AssumeRole`）を検索した。検証用のロールに対する `AssumeRole` は 27 件あり、うち 10 件に `policy`（セッションポリシー）が記録されていた。データ読み取り用の文の例（識別子は伏せた）:

```
{"Effect":"Allow","Action":["s3:GetBucketLocation"],"Resource":["arn:aws:s3:::<AP_ALIAS>"]},
{"Effect":"Allow","Action":["s3:ListBucket"],"Resource":["arn:aws:s3:::<AP_ALIAS>"],
 "Condition":{"StringLike":{"s3:prefix":["<prefix>/*","<prefix>"]}}},
{"Effect":"Allow","Action":["s3:GetObject", ...],"Resource":["arn:aws:s3:::<AP_ALIAS>/<prefix>/*", ...]}
```

判定: セッションポリシーのリソースは、Access Point の別名をバケット名として書いた ARN である（実機で観測）。他に、ファイルイベント用の SQS と SNS の文を含むセッションポリシーも記録されていた。

## B-6 同じ形のセッションポリシーを手で付けた場合
目的: AWS 側の評価を、Databricks を通さずに確かめる。同じ読み取り権限を持つ検証用ロールを作り、FSx for ONTAP の Access Point のポリシーにも、このロールを許可する文を追加した。管理者の SSO セッションから `sts assume-role` で引き受け、`get-object` を 1 回ずつ実行した。

| 対象 | セッションポリシー | 結果 |
|---|---|---|
| FSx for ONTAP の Access Point | なし | 成功（36 バイト） |
| FSx for ONTAP の Access Point | 別名をバケット名とした ARN | 拒否 |
| FSx for ONTAP の Access Point | Access Point の ARN | 成功 |
| 汎用バケットの Access Point（us-west-2） | なし | 成功 |
| 汎用バケットの Access Point | 別名をバケット名とした ARN | 拒否 |
| 汎用バケットの Access Point | Access Point の ARN だけ | 拒否 |
| 汎用バケットの Access Point | 元のバケットの ARN だけ | 拒否 |
| 汎用バケットの Access Point | Access Point の ARN と元のバケットの ARN の両方 | 成功 |
| 汎用バケット（対照） | バケットの ARN | 成功 |

判定: Unity Catalog が発行する形（別名をバケット名とした ARN）のセッションポリシーは、どちらの Access Point でも読み取りを許さない（実機で観測）。FSx for ONTAP の Access Point は Access Point の ARN で、汎用バケットの Access Point は 2 つの ARN の両方で許可された。

## D-2 Glue HMS フェデレーション（外部カタログ）
公式文書: [Hive metastore federation の対応表](https://docs.databricks.com/aws/en/query-federation/hms-federation-concepts.md)（2027-01-02 に全文を取得）は、AWS Glue の Iceberg テーブルを対象に含め、DBR 16.4 LTS 以降と、すべての SQL Warehouse を挙げている。

手順と結果（SQL Warehouse、Serverless Starter）:
1. Glue の読み取り用 IAM ロールとサービス資格情報を作り、`CREATE CONNECTION ... TYPE glue`（ap-northeast-1）と `CREATE FOREIGN CATALOG`（許可パスは Iceberg の接頭辞）を作成した。成功。
2. `SHOW SCHEMAS` は、ロールに `default` データベースの `glue:GetDatabase` がなく失敗した。ポリシーを直した後も、同じサービス資格情報のままでは同じエラーが続いた（CloudTrail では、ポリシーの修正後に Glue の呼び出しが記録されていない）。サービス資格情報を作り直すと成功した。
3. `SELECT` は、Lake Formation の権限不足（`Insufficient Lake Formation permission(s): Required Describe`）で失敗した。検証用ロールにデータベースの DESCRIBE と、テーブルの SELECT と DESCRIBE を付与した。
4. その後の `SELECT` は失敗した。Glue のテーブル定義（Snowflake の検証で `aws glue create-table` で手作業で作成。`table_type=ICEBERG` と `metadata_location` を持ち、入出力形式は空）を、Databricks は Hive のテーブルとして扱った（`Provider: hive`、`Failed to instantiate org.apache.hadoop.mapred.FileInputFormat`）。
5. 検証用の Glue データベースに、同じメタデータを指す定義を 3 通り追加した。Iceberg の Hive 用入出力形式と storage handler を付けた定義は `Error in loading storage handler`、storage handler を外した定義は `UNSUPPORTED_HIVE_TABLE_READ_ON_DBSQL`、小文字の `table_type=iceberg` は手順 4 と同じエラーで失敗した。サーバーレスのジョブでも手順 4 と同じエラーだった。

判定: Glue の外部カタログから、このテーブルを Iceberg として読めなかった（4 通りの定義）。Databricks は Glue の Iceberg テーブルの読み取りを文書化しているので、原因はテーブルの登録のしかた（Iceberg のライブラリが Glue へ書く場合と違う手作りの定義）にある可能性がある。Iceberg のライブラリ（Athena の `CREATE TABLE ... TBLPROPERTIES ('table_type'='ICEBERG')` など）で登録したテーブルでは試していない。

## C-2 Genie（2027-01-02）
対象: 管理テーブル `inspections`（6 行: ロット、拠点、合否、軽微な指摘の数）。Genie スペースを API で作り、同じ質問を 3 回した。
質問: "For each site, how many lots failed inspection and what is the total number of minor findings?"
通常の SQL で先に計算した値: osaka は不合格 1、指摘の合計 5。tokyo は不合格 1、指摘の合計 10。

| 回 | 生成された SQL の要点 | 結果 |
|---|---|---|
| 1 | `WHERE result ILIKE '%fail%'` で絞ってから、件数と指摘の合計 | osaka 1 / 4、tokyo 1 / 5 |
| 2 | 同上（並び順だけ違う）。回答の文で「'fail' と完全一致で絞るか」を聞き返した | 同上 |
| 3 | 同上（`COUNT(DISTINCT lot)`） | 同上 |

判定: 3 回とも同じ SQL の形と結果を返した。不合格の件数は期待値と 3 回とも一致した。指摘の合計は、質問の解釈が「不合格のロットの指摘」になり、全ロットの合計（期待値）とは 3 回とも違った。質問の言い回しを変えた試験はしていない。

## D Iceberg
対象: Snowflake の Managed Iceberg テーブル（標準 S3 の `iceberg/` 接頭辞、データ 1 ファイル、メタデータ 2 世代）。読み取り専用の外部ロケーションを作って試した。

| 操作 | 結果 |
|---|---|
| `read_files('<データの Parquet>')` | 成功（3 行） |
| `CREATE TABLE ... USING ICEBERG LOCATION '<テーブルのディレクトリ>'` | 失敗。`[MANAGED_ICEBERG_OPERATION_NOT_SUPPORTED] Managed Iceberg tables do not support REPLACE on external tables` |
| サーバーレスのジョブで `spark.read.format("iceberg").load(<メタデータ JSON または テーブルのディレクトリ>)` | 失敗。`iceberg is not a valid Spark SQL Data Source` |
| Glue HMS Federation | D-2 を参照。外部カタログは作れたが、テーブルとしては読めなかった |
| Access Point 上の Iceberg | 読めない。B-1 と同じ拒否が先に起きるため、Iceberg 固有の試行は行っていない。書き込みは AWS の現行表で conditional writes が非対応 |

判定: 試した 3 経路（データファイルの直接読み取りを除く）では、Iceberg テーブルとして読めなかった。読めないと書けるのは、この 3 経路と、この Glue テーブル定義に限る。

## C-3 Vector Search（2027-01-02）
対象: レビュー 5 行（英語 4、日本語 1）の Delta 表（Change Data Feed を有効化）。標準のエンドポイントと、埋め込みモデル `databricks-gte-large-en` の Delta Sync 索引（TRIGGERED）。
所要時間: エンドポイントの作成（09:24 UTC）から、索引が `ONLINE_NO_PENDING_UPDATE`、5 行になるまで約 19 分。

| 問い合わせ | 1 位（スコア） | 2 位（スコア） | 期待した行 |
|---|---|---|---|
| "the delivery was damaged and I want my money back" | 配送の遅れと破損で返金を求める行（0.755） | CSV の出力が失敗する行（0.425） | 1 位と同じ |
| "faster image ingestion" | サポートの対応が速かった行（0.515） | 画像の取り込みが速くなった日本語の行（0.469） | 日本語の行 |

判定: 索引の作成と検索は動いた（1 回）。英語の埋め込みモデルで、日本語の行を英語で問い合わせたときは 2 位だった。Databricks CLI v1.34.0 の `vector-search-indexes query-index` は、HTTP 200 の応答を解析できずにエラーを出した（応答の本体は、デバッグ出力に全部出ている）。
