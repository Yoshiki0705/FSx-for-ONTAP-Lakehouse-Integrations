# 主張一覧 × 判定表（段階 1 の初版）

対象: `integrations/snowflake/README.md`（EN）。JA は `docs/ja/README.md` で、同じ主張を持つ。JA の全文照合は段階 3 で行う。
判定: 公式仕様 / 公開事例 / 実機で観測 / 推定 / 未確認。出典は [desk-research-sources.md](desk-research-sources.md) の ID。
「要再現」は段階 2 で再実行する項目。

| # | 現行 README の主張 | 判定 | 根拠 | 修正案 |
|---|---|---|---|---|
| 1 | 冒頭「Validation Status: Verified」 | 実機で観測（2026-05-24、08-06） | 既存記録。公式サポートの記載は A-1〜A-4 のどこにもない | 「動作確認」と「公式サポート」を別の列にした表へ置き換える |
| 2 | 「Snowflake は FSx for ONTAP の S3 Access Points を公式にサポートしていない」（末尾の注記） | 公式仕様の不在（記載が見つからない） | A-1〜A-4。「非対応と明記されている」ではない | 冒頭へ移し、「公開文書に記載がない」と書く。「非対応」と断定しない |
| 3 | `AWS_ACCESS_POINT_ARN` なしは LIST のみ成功、SELECT は Access Denied | 実機で観測（1 回、2026-05-23） | 記録 05-23。原因（セッションポリシー）は同一ロールでの切り分けからの推定 | 段階 2 で再現。原因は「推定」と明記 |
| 4 | `AWS_ACCESS_POINT_ARN` ありで SELECT / External Table / COPY INTO / タグが動く | 実機で観測 | 05-24、08-06。パラメーター自体は A-2 で公式仕様 | 条件（リージョン、エディション、ONTAP 9.17.1、Internet オリジン）を併記 |
| 5 | 操作表「ListObjectsV2: 高レイテンシ（数十秒〜数分）」 | 実機で観測できず（撤回済み）。AWS は数十ミリ秒と記載 | A-9、`s3ap-list-latency` | 同じ README の制約 1 は撤回済みで、README 内で矛盾している。表の注記を現行の測定値に直す |
| 6 | Pre-signed URL は「AWS docs say unsupported, works in practice」 | 公式仕様（現行は Supported） | A-7 | 「AWS の現行の表で Supported」に直す。「at own risk」を削除 |
| 7 | PutObject は 1 リクエスト 5 GiB まで、マルチパートで 50 GiB まで | 公式仕様（50 GiB）、5 GiB は S3 の一般仕様 | A-7 | 50 GiB は A-7 に、単発 5 GiB は S3 の API 仕様に出典を付ける |
| 8 | S3 イベント通知は非対応 | 公式仕様（部分） | A-7: GetBucketNotificationConfiguration が Not supported。登録 API は表に載っていない | 「通知設定の取得 API が非対応。表は一部の一覧」と書く |
| 9 | Object Versioning 非対応 | 公式仕様 | A-7 | 変更なし。出典を付ける |
| 10 | `TO_FILE` は「Remote file not found」 | 実機で観測（過去） | 過去の記録。直近の再現なし | 要再現 |
| 11 | `PARSE_DOCUMENT` は動く | 実機で観測（過去） | 過去の記録 | 要再現 |
| 12 | データ形式表の書き込み列: Parquet/CSV/JSON/Iceberg が ✅ | 矛盾あり | 同じ README の観測表は Iceberg 書き込み ❌、アンロードは失敗（BLK-009、08-06） | Snowflake からの書き込みは「Managed Iceberg を標準 S3 の外部ボリュームへ書く場合のみ」と分けて書く |
| 13 | Iceberg 書き込みは conditional writes 非対応のため失敗 | 非対応は公式仕様。失敗との因果は推定 | A-7。失敗の再現とエラー原文は記録に見つからない | 段階 2 で再現し、エラー原文を記録 |
| 14 | 「AI テキスト処理はコピー不要」「External Table ならコピーなし」 | 推定（読み取り時にデータは Snowflake のコンピュートへ転送される） | 下記コピー表 | 「保管場所は FSx for ONTAP のまま。クエリ時に読み取られる」へ |
| 15 | AI Vision は COPY FILES で内部ステージへ | 実機で観測（過去） | 同じ README が「コピー不要」と並記 | コピー表で明示 |
| 16 | Cortex Search は 198 ms | 実機で観測（1 回、2026-05、実行記録なし） | `cortex-search-and-readiness-notes.md` 自身が「1 回の観測、サービス水準ではない」と書く | カードに条件を付ける。再測定して新旧を並べる |
| 17 | Dynamic Table: External Table → Dynamic Table、TARGET_LAG '1 hour'、FULL、May 2026 確認 | 矛盾。08-06 の記録で、External Table を元にした Dynamic Table は拒否された（標準テーブルへ COPY INTO してからは動く）。May 2026 の確認は証跡なしとして撤回済み | 08-06 記録 | カードの行を「標準テーブルへ COPY INTO してから」に直す。数値は 08-06 の 60 秒に合わせる |
| 18 | COPY INTO → Managed Iceberg → Databricks / Athena が読める（May 2026 確認） | 記録なし。08-06 は Snowflake での読み取りまでで、保存先は標準 S3 | 08-06 記録。FSx-for-ONTAP-Adoption-Playbook の [所在マップ（6155d6f）](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/6155d6f/docs/ja/reference/verification-evidence-locator.md) は Athena の読み取りをこの repo の互換性マトリクスへ案内する。その記録は Access Point 上の Iceberg を Athena が読む構成で、Snowflake の Managed Iceberg を外部エンジンが読む構成ではない。兄弟リポジトリ 15 件を検索したが、該当する記録はなかった。<!-- spoke-checked: aws-service --> | 保存先は標準 S3 と明記する。外部エンジンで読めた記録がなければ、読めたとは書かない。段階 2 で実際に読む |
| 19 | Task + COPY INTO で定期取り込み、検証済み | 要確認（記録の所在） | README が検証済みと書く。直接の記録は見つかっていない | 段階 2 で実装・実測 |
| 20 | Snowpipe の自動取り込みは使えない | 公式仕様（通知の非対応）と実機 | A-7 | 変更なし |
| 21 | 「FPolicy → Lambda → SNS → Snowpipe（30 秒未満）」を推奨本番パターンとして掲載 | 矛盾。同じ README が「AWS 側だけ検証、成果物に 6 件の欠陥」と書く | `snowpipe-verification-results.md` | 「構想。AWS 側の部分だけ検証」と書き、推奨の表現を外す |
| 22 | External Table は「リアルタイム（現在のファイル状態を読む）」 | 推定。ファイル一覧は REFRESH まで更新されない | A-3（S3 互換の External Table は手動の REFRESH）。同じ README が AUTO_REFRESH 不可と書く | 「追加・削除したファイルは REFRESH 後に反映」へ。段階 2 で確認 |
| 23 | 「External Table ならデータは FSx から出ない（コンプライアンス）」 | 推定 | クエリ時に転送される | 「保管場所」と「処理時の転送」を分けて書く | <!-- allow:naming: quotes the wording of the README before the fix -->
| 24 | 「Databricks Unity Catalog はセッションポリシーの制限で S3 Access Points 上にテーブルを作れない。Snowflake が検証済みパス」 | 実機で観測（2026-05、Databricks 側）。日付つきの過去値で、Databricks 側の最新化は別途予定 | 05-23 記録（比較の節） | 削除せず、「2026-05 時点の観測。Databricks 側は再検証予定」と日付と出典リンクを付ける。「Snowflake が検証済みパス」は「動作確認済み」に直す |
| 25 | 「8/10 の Cortex AI 機能が動く」 | 要確認（機能一覧の条件が README にない） | `ai-demo-guide.md` に行列あり。段階 2 で再実行 | 対象機能一覧、日付、ウェアハウスサイズを併記 |
| 26 | 「Storage Efficiency: 最大 65%」 | 範囲外（AWS 公式の記載の確認が別途必要） | — | 今回は触らず、未実施として記録 |
| 27 | 構成図「Snowpipe (via FPolicy + SNS)」 | 矛盾（#21 と同じ） | — | 図から外す、または「構想」の注記 |
| 28 | VPC スコープの Access Point は使えない（Snowflake は SaaS のため） | 推定 | A-9: VPC 限定の Access Point は VPC からの要求だけを受ける | 「Internet オリジンで検証した」と事実だけ書く。PrivateLink は未検証（Business Critical が必要） |

## 機能ごとのデータの置き場所（論点 D の初版）

| 機能 | 保管場所 | コピー | 備考 |
|---|---|---|---|
| External Table / ステージ上の SELECT | FSx for ONTAP | なし（クエリ時に読み取り） | 読み取ったデータは処理のため Snowflake のコンピュートへ転送される |
| Directory Table、GET_PRESIGNED_URL | FSx for ONTAP | なし | REFRESH は手動 |
| Cortex のテキスト関数（External Table 上） | FSx for ONTAP | なし（クエリ時に読み取り） | 要再現 |
| `PARSE_DOCUMENT`、Snowpark `SnowflakeFile.open` | FSx for ONTAP | なし（読み取り） | |
| AI Vision（TO_FILE） | 内部ステージにコピー | あり（COPY FILES） | |
| COPY INTO 標準テーブル | Snowflake | あり | |
| Cortex Search | Snowflake（COPY INTO 後のテーブル） | あり | |
| Dynamic Table | Snowflake（標準テーブル経由） | あり | External Table は元にできない |
| Managed Iceberg Table | 標準 Amazon S3（外部ボリューム） | あり | FSx for ONTAP にはない（08-06 記録） |
| COPY INTO @ステージ（アンロード） | FSx for ONTAP へ書こうとする | 書き込みは失敗し、完全なオブジェクトが残る | BLK-009 |

## 代替経路の比較（論点 H の初版。ネットワーク要件は A-3 から）

| 経路 | データの置き場所 | コピー | サポート状況 | 注意 |
|---|---|---|---|---|
| FSx for ONTAP → DataSync などのコピー → 標準 Amazon S3 → External Stage | 標準 S3 | あり | 標準 S3 は Snowflake の公式の対象。コピーツール側は各ツールの記載による | コピーの遅延と二重の保管費用 |
| FSx for ONTAP S3 Access Points → External Stage（`AWS_ACCESS_POINT_ARN`） | FSx for ONTAP | なし（クエリ時に読み取り） | Snowflake の公開文書に FSx for ONTAP の記載なし。動作は実機で観測 | 本 README の経路 |
| ONTAP S3 → S3 互換 External Stage / External Volume | ONTAP S3 | なし | Snowflake の一覧は StorageGRID のみ。ONTAP S3 の一覧は未確認。FSx for ONTAP で利用者が ONTAP S3 を使えるかは AWS 側が未確認（NetApp は 9.11 以降で対応と記載。Amazon 管理のサーバーへ利用者がバケットを作るのは想定外と NetApp KB に記載） | 公開テストスイートへの合格、virtual-hosted-style、有効な TLS、ポート番号なし、Snowflake サポートへの有効化依頼が要る |
