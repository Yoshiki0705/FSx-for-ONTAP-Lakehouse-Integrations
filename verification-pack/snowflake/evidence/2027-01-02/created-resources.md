# 作成した検証リソースの一覧（2027-01-02 開始）

すべて使い捨て。削除は承認後に実行する。識別子は伏せている。

## AWS（ap-northeast-1）

| 種別 | 名前 | 作成方法 | 備考 |
|---|---|---|---|
| CloudFormation スタック | `snowflake-readme-reverify` | `integrations/snowflake/template.yaml` | タグ `purpose=snowflake-readme-revalidation`。IAM ロール `snowflake-reverify-snowflake-s3-role` とそのポリシーを含む |
| Access Point ポリシー（既存 Access Point への追加） | `<AP_NAME>` に文 `SnowflakeReadmeReverify` | `put-access-point-policy` | 元のポリシーは `~/.kiro-verify-backup/` に原文を保存。削除時は原文で上書きして戻す |
| オブジェクト | キー接頭辞 `snowflake-readme-verify/`（CSV 4、Parquet 2） | `put-object` | 既存ボリュームの中。削除時は接頭辞ごと消す |

## Snowflake

| 種別 | 名前 |
|---|---|
| リソースモニター | `KIRO_VERIFY_RM`（10 クレジット） |
| ウェアハウス | `KIRO_VERIFY_WH`（X-Small） |
| ロール | `KIRO_VERIFY_ROLE`（付与: CREATE DATABASE、CREATE STORAGE INTEGRATION、CREATE EXTERNAL VOLUME、EXECUTE TASK、ウェアハウスの USAGE と OPERATE） |
| ユーザー | `KIRO_SVC`（TYPE = SERVICE、キーペア認証） |
| ストレージ統合 | `FSXN_S3AP_REVERIFY` |
| データベース | `FSXN_S3AP_REVERIFY_DB`（スキーマ BRONZE。ステージ 2、ファイル形式 2、テーブル 2、External Table 3 を含む） |

## ローカル

| 種別 | 場所 |
|---|---|
| Snowflake CLI の venv | `~/.venvs/snowflake-cli`、`~/.venvs/pq312` |
| 接続設定と鍵 | `~/.snowflake/config.toml`、`~/.snowflake/keys/`、キーチェーンの項目 `snowflake-kiro-svc` |
| ポリシーの退避 | `~/.kiro-verify-backup/` |

## 追記（論点 E、F、テストスイートの実行後）

### AWS（ap-northeast-1）

| 種別 | 名前 | 備考 |
|---|---|---|
| CloudFormation スタック | `snowflake-readme-reverify-ev` | 標準 S3 バケット（Iceberg 用）と外部ボリューム用 IAM ロール。`template-external-volume.yaml` |
| CloudFormation スタック | `snowflake-readme-reverify-evap` | Access Point 用の外部ボリュームの IAM ロール。`template.yaml` |
| S3 バケット | スタック `snowflake-readme-reverify-ev` が作成（名前はローカルの `~/.kiro-verify-backup/bucket.txt`） | Iceberg のデータとメタデータ、Athena の結果を含む。削除前に空にする |
| Glue | データベース `snowflake_reverify`、テーブル `it_managed` | `aws glue create-table` で手動作成 |
| Access Point ポリシー | `<AP_NAME>` に文 `SnowflakeReadmeReverifyEvWrite` を追加 | 元の原文で上書きして戻す |
| オブジェクト（Access Point 上） | `snowflake-readme-verify/` の下: `page/`（1,100 件）、`test-suite/`、`iceberg/verify_*`（2 件）、`dir001/`、`parquet/`、`taskdir/`、ルートの CSV | 接頭辞ごと削除。`iceberg/verify_*` は外部ボリュームの検証が残した |

### Snowflake

| 種別 | 名前 |
|---|---|
| 外部ボリューム | `EV_REVERIFY_S3`（標準 S3）、`EV_REVERIFY_AP`（Access Point） |
| Iceberg テーブル | `IT_MANAGED`（作成済み）。`IT_ON_AP` は作成に失敗して存在しない |
| Task | `TASK_REFRESH`、`TASK_COPY`（いずれも停止済み） |
| テーブル、External Table | `T_noarn`、`T_arn`、`T_TASK`、`ET_noarn`、`ET_arn`、`ET_part`、`ET_TASK` |

### ローカル

| 種別 | 場所 |
|---|---|
| S3 互換テストスイートの複製と差分 | `/tmp/s3compat-suite`、`/tmp/s3compat-local-patch.diff` |
| Java/Maven が作成した成果物 | `/tmp/s3compat-suite/target`、`~/.m2`（Maven の通常のキャッシュ） |

### 追記（ガバナンス、AI 関数、検証データ）

| 種別 | 名前 |
|---|---|
| Snowflake のポリシーとタグ | マスキングポリシー `MP_TEXT`、行アクセスポリシー `RAP_ID` と `RAP_VAR`、タグ `TG_CLASS`（`ET_REVIEWS` と `V_REVIEWS` に適用） |
| Snowflake のその他 | ステージ `ST_INT`（内部）、テーブル `IOT_T`、Cortex Search サービス `SVC_IOT`（サービス提供は一時停止）、Dynamic Table `DT_FROM_TABLE`（停止）、External Table `ET_REVIEWS`、ビュー `V_REVIEWS` |
| Access Point 上のオブジェクト | `snowflake-readme-verify/` の下: `ai/`、`etagcheck/` |

### 追記（追加検証）

| 種別 | 名前 |
|---|---|
| FSx for ONTAP のボリューム | `snowflake_reverify_unix`（1 GiB、UNIX スタイル） |
| S3 Access Point | `snowflake-reverify-unix`（NTFS ボリューム向け。認可で拒否され使えない）、`snowflake-reverify-unix2`（上記ボリューム向け） |
| CloudFormation スタック | `snowflake-readme-reverify-unix` |
| Snowflake | ストレージ統合 `FSXN_S3AP_REVERIFY_UNIX`、外部ボリューム `EV_REVERIFY_UNIXAP`、ステージ `UX_noarn` と `UX_arn`、テーブル `TU_noarn` と `TU_arn`、External Table `EU_noarn` と `EU_arn` |
| 標準 S3 のバケット内 | `copytest/`（サーバーサイドコピーの試験） |
| Access Point 上 | `snowflake-readme-verify/copytest/`、`iceberg2/verify_*` |
| アカウント設定の変更 | `CORTEX_ENABLED_CROSS_REGION` を `DISABLED` に変更し、`ANY_REGION` に戻した（読み戻しで確認） |

## 削除の状態（2027-01-02、日本時間）

Databricks 側の検証リソースの削除が終わった後に、次の順で削除した。削除のたびに、一覧の API か SQL で、消えたことを読み戻した。

| 対象 | 状態 | 読み戻し |
|---|---|---|
| Glue データベース `snowflake_reverify`（テーブル 1 つ） | 削除済み | `EntityNotFoundException` |
| 標準 S3 のバケット（Iceberg、Athena の結果、コピーの試験） | 中身（9 オブジェクト、19 の削除マーカー）とバケットを削除済み | `head-bucket` が 404。`snowflake-reverify` で始まるバケットは 0 件 |
| Access Point 2 つ（NTFS ボリューム向けと UNIX スタイルのボリューム向け） | 削除済み | Amazon FSx の一覧と S3 Control の一覧で 0 件 |
| 既存の Access Point のポリシー | 退避した原文で上書き | 原文と同一（1 文）。Databricks 側の文はなかった |
| Access Point 上のオブジェクト（接頭辞 `snowflake-readme-verify/` の 1,125 件と、S3 互換スイートが残した 1 件） | 削除済み | 接頭辞の一覧が 0 件。元からあった 1 ファイルは残した |
| CloudFormation スタック 4 つ | 削除済み | スタック 0 件、`snowflake-reverify` で始まる IAM ロール 0 件 |
| Snowflake: データベース、外部ボリューム 3 つ、ストレージ統合 2 つ | 削除済み | `SHOW` が 0 件 |
| Snowflake: サービスユーザー、ウェアハウス、リソースモニター、ロール | 削除済み | サービスユーザーでの接続が失敗（`JWT token is invalid`）。`SHOW DATABASES` は 0 件 |
| `CORTEX_ENABLED_CROSS_REGION` | 元の値 `ANY_REGION` のまま | 読み戻しで確認 |
| ローカルの環境、接続設定、一時ファイル、退避した原文 | 削除済み | — |
| FSx for ONTAP のボリューム `snowflake_reverify_unix`（1 GiB、UNIX スタイル） | 削除済み。最終バックアップは作っていない（`SkipFinalBackup=true`） | 名前の一覧で 0 件。このボリュームから作られたバックアップは 0 件 |
| 鍵ペア（Snowflake のサービスユーザー用）とキーチェーンの項目 | 削除済み | キーチェーンの項目は存在しない |
