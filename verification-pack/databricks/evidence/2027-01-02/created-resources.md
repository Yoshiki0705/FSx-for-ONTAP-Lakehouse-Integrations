# 作成した検証リソースの一覧（2027-01-02 開始）
識別子は伏せている。削除は G4 の承認後、2027-01-02 に実行した。各行の「削除の状態」は、削除後に一覧の API で読み戻した結果。タグ `purpose=databricks-readme-revalidation`（AWS の IAM ロール）。

## AWS（ap-northeast-1）
| 種別 | 名前 | 備考 | 削除の状態 |
|---|---|---|---|
| IAM ロール | `databricks-reverify-ap-role` | インラインポリシー `access`。信頼ポリシーに UC マスターロールと自己引き受け | 削除済み（2027-01-02。インラインポリシーを先に削除。get-role が NoSuchEntity、名前の接頭辞の一覧が 0 件） |
| IAM ロール | `databricks-reverify-s3-role` | 同上。対象は標準 S3 のバケット | 削除済み（2027-01-02。インラインポリシーを先に削除。get-role が NoSuchEntity、名前の接頭辞の一覧が 0 件） |
| IAM ロール | `databricks-reverify-ctl-role` | 対照用。2 リージョンのバケットと Access Point | 削除済み（2027-01-02。インラインポリシーを先に削除。get-role が NoSuchEntity、名前の接頭辞の一覧が 0 件） |
| IAM ロール | `databricks-reverify-probe-role` | 手動のセッションポリシー試験用。信頼先は同じアカウント | 削除済み（2027-01-02。インラインポリシーを先に削除。get-role が NoSuchEntity、名前の接頭辞の一覧が 0 件） |
| IAM ロール | `databricks-reverify-glue-role` | Glue の読み取り用（サービス資格情報） | 削除済み（2027-01-02。インラインポリシーを先に削除。get-role が NoSuchEntity、名前の接頭辞の一覧が 0 件） |
| S3 バケット、Access Point | 対照用のバケットを ap-northeast-1 と us-west-2 に 1 つずつ、各 1 つの Access Point | 中身は 2 オブジェクト。バケットを空にしてから削除 | 削除済み（2027-01-02。Access Point、オブジェクト、バケットの順。head-bucket が 404、一覧が 0 件） |
| Glue データベース | `databricks_reverify`（テーブル 3 つ） | 検証用。削除する | 削除済み（2027-01-02。get-database が EntityNotFoundException） |
| Lake Formation の権限 | `databricks-reverify-glue-role` へ、`snowflake_reverify` の DESCRIBE と `it_managed` の SELECT / DESCRIBE、`databricks_reverify` とその 3 テーブルの同じ権限 | 取り消す | 取り消し済み（2027-01-02。10 件。list-permissions でこのロールの付与が 0 件） |
| Access Point ポリシーの文 | `DatabricksReadmeReverify`、`DatabricksReadmeReverifyProbe` | Snowflake 側の検証で作られた Access Point（UNIX 型、UNIX スタイルのボリューム上）のポリシーへ追加した。この Access Point は Snowflake 側が削除するため、元に戻す必要はない | 残置。Access Point ごと Snowflake 側が削除する |
| オブジェクト（上の Access Point のボリューム） | 接頭辞 `databricks-readme-verify/`（7 件） | 接頭辞ごと削除 | 削除済み（2027-01-02。7 件。接頭辞の一覧が 0 件） |
| オブジェクト（標準 S3） | 接頭辞 `databricks-readme-verify/`（7 件） | 接頭辞ごと削除。バケット自体は Snowflake 側の一覧に属する | 削除済み（2027-01-02。7 件。接頭辞の一覧が 0 件。バケットは残置） |

## Databricks（Trial）
| 種別 | 名前 | 削除の状態 |
|---|---|---|
| ストレージ資格情報 | `reverify_ap_cred`、`reverify_s3_cred`、`reverify_ctl_cred` | 削除済み（2027-01-02） |
| サービス資格情報 | `reverify_glue_svc`、`reverify_glue_svc2` | 削除済み（2027-01-02） |
| 接続と外部カタログ | `reverify_glue3`、`reverify_glue_cat3` | 削除済み（2027-01-02） |
| Genie スペース | `reverify-genie` | 削除済み（2027-01-02） |
| Vector Search | エンドポイント `reverify-vs`、索引 `workspace.reverify.docs_idx` | 削除済み（2027-01-02。索引、エンドポイントの順） |
| 外部ロケーション | `reverify_ap_loc`、`reverify_s3_loc`、`reverify_ice_loc`（読み取り専用）、`ctl_ap_apne1`、`ctl_ap_usw2`、`ctl_b_apne1`、`ctl_b_usw2` | 削除済み（2027-01-02。権限の付与も外部ロケーションとともに消えた） |
| スキーマ | `workspace.reverify`（外部ボリューム `ap_vol`、`s3_vol`、テーブル `files_ext`、`files_ap`、`inspections`、`docs` を含む） | 削除済み（2027-01-02。削除済みの表が取り消し期間に残っていたため CASCADE で削除） |
| ワークスペースのノートブックと実行 | `/Users/<user>/reverify/` のノートブック 2 つ、ジョブの実行 3 件 | 削除済み（2027-01-02） |
| 権限の付与 | 3 つの外部ロケーションに、作成者へ EXTERNAL_USE_LOCATION、READ_FILES、WRITE_FILES | 外部ロケーションの削除で消えた（2027-01-02） |
| 設定の変更 | メタストアの external_access_enabled を有効化（元の値は無効。戻す） | 元に戻した（2027-01-02。external_access_enabled が false であることを読み戻した） |

## ローカル
CLI、接続設定、一時ファイルは、リポジトリの外の非公開の場所にあった。2027-01-02 に削除した（CLI はログアウトしてから削除し、OS のキーチェーンの項目が消えたことを確認した）。Snowflake 側の退避ファイルには触れていない。
