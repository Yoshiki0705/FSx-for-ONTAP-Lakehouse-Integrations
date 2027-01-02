# 机上調査の出典（段階 1 途中）
取得日: 2027-01-02（JST）。

| # | 確認した内容 | 出典 | 読み取れたこと |
|---|---|---|---|
| A-1 | Databricks の外部ロケーション（S3）の文書に access point の記載があるか | [Create a storage credential and external location for S3](https://docs.databricks.com/aws/en/connect/unity-catalog/cloud-storage/s3/s3-external-location-manual.md)（全文 30,922 バイト） | access point と別名の語は 0 件。バケット名にドットを使えない、ACL を付けられない、などの要件が書かれている。FSx for ONTAP の記載もない |
| A-2 | FSx for ONTAP S3 Access Points の対応 API | [Access point compatibility](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.md)（全文 9,686 バイト） | Presign、CopyObject、UploadPartCopy、DeleteObjects、GetObjectAttributes は Supported。GetBucketNotificationConfiguration、ListObjectVersions、GetBucketPolicy、ACL 系、Object Lock 系、Annotation 系は Not supported。非対応機能に Object Versioning、Object Lock、Lifecycle、conditional writes。アップロードは 50 GiB まで。ETag は MD5 でない。CopyObject は同一リージョンで、S3 バケット → Access Point、Access Point → S3 バケット、Access Point 同士を記載。表は「一部の一覧」と断っている |
| A-3 | Databricks コミュニティの投稿「Unity Catalog External Location with Amazon S3 Access Points」 | 取得できず（HTTP 403） | 検索の抜粋（題と一文）しか見えない。根拠にしない。ブラウザで開けるか利用者に確認 |
| A-4 | Databricks のリリースノート、ストレージ資格情報、ボリューム、AI 関数の各文書 | 未取得 | 段階 1 の残り（タスク 1.3） |
| A-5 | 公式サインアップ案内（`/try-databricks`） | [Get Started with Databricks](https://www.databricks.com/try-databricks) | Trial は仕事用、最大 $400 の無料利用、期間は 4 週間、カード不要。Free Edition は個人用、期限なし、サーバーレスのみ、クラシックコンピュートなし、機能に制限（GPU、Clean Rooms、Lakebase、管理者機能など）。Free Edition は個人メールで登録し、データを学習に使う権利を Databricks が留保すると書かれている |
