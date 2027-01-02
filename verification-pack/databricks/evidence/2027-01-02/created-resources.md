# 作成した検証リソースの一覧（2027-01-02 開始）
識別子は伏せている。削除は G4 の承認後に実行する。タグ `purpose=databricks-readme-revalidation`（AWS の IAM ロール）。

## AWS（ap-northeast-1）
| 種別 | 名前 | 備考 |
|---|---|---|
| IAM ロール | `databricks-reverify-ap-role` | インラインポリシー `access`。信頼ポリシーに UC マスターロールと自己引き受け |
| IAM ロール | `databricks-reverify-s3-role` | 同上。対象は標準 S3 のバケット |
| IAM ロール | `databricks-reverify-ctl-role` | 対照用。2 リージョンのバケットと Access Point |
| IAM ロール | `databricks-reverify-probe-role` | 手動のセッションポリシー試験用。信頼先は同じアカウント |
| IAM ロール | `databricks-reverify-glue-role` | Glue の読み取り用（サービス資格情報） |
| S3 バケット、Access Point | 対照用のバケットを ap-northeast-1 と us-west-2 に 1 つずつ、各 1 つの Access Point | 中身は 2 オブジェクト。バケットを空にしてから削除 |
| Glue データベース | `databricks_reverify`（テーブル 3 つ） | 検証用。削除する |
| Lake Formation の権限 | `databricks-reverify-glue-role` へ、`snowflake_reverify` の DESCRIBE と `it_managed` の SELECT / DESCRIBE、`databricks_reverify` とその 3 テーブルの同じ権限 | 取り消す |
| Access Point ポリシーの文 | `DatabricksReadmeReverify`、`DatabricksReadmeReverifyProbe` | Snowflake 側の検証で作られた Access Point（UNIX 型、UNIX スタイルのボリューム上）のポリシーへ追加した。この Access Point は Snowflake 側が削除するため、元に戻す必要はない |
| オブジェクト（上の Access Point のボリューム） | 接頭辞 `databricks-readme-verify/`（7 件） | 接頭辞ごと削除 |
| オブジェクト（標準 S3） | 接頭辞 `databricks-readme-verify/`（7 件） | 接頭辞ごと削除。バケット自体は Snowflake 側の一覧に属する |

## Databricks（Trial）
| 種別 | 名前 |
|---|---|
| ストレージ資格情報 | `reverify_ap_cred`、`reverify_s3_cred`、`reverify_ctl_cred` |
| サービス資格情報 | `reverify_glue_svc`、`reverify_glue_svc2` |
| 接続と外部カタログ | `reverify_glue3`、`reverify_glue_cat3` |
| Genie スペース | `reverify-genie` |
| Vector Search | エンドポイント `reverify-vs`、索引 `workspace.reverify.docs_idx` |
| 外部ロケーション | `reverify_ap_loc`、`reverify_s3_loc`、`reverify_ice_loc`（読み取り専用）、`ctl_ap_apne1`、`ctl_ap_usw2`、`ctl_b_apne1`、`ctl_b_usw2` |
| スキーマ | `workspace.reverify`（外部ボリューム `ap_vol`、`s3_vol`、テーブル `files_ext`、`files_ap`、`inspections`、`docs` を含む） |
| ワークスペースのノートブックと実行 | `/Users/<user>/reverify/` のノートブック 2 つ、ジョブの実行 3 件 |
| 権限の付与 | 3 つの外部ロケーションに、作成者へ EXTERNAL_USE_LOCATION、READ_FILES、WRITE_FILES |
| 設定の変更 | メタストアの external_access_enabled を有効化（元の値は無効。戻す） |

## ローカル
CLI、接続設定、一時ファイルは、リポジトリの外の非公開の場所にある。一時ファイルには伏せていない識別子があり、削除時に消す。
