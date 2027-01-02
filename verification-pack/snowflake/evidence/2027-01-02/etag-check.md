# ETag とメタデータ付き PUT の確認（AWS CLI）

実施: 2027-01-02。`<AP_ALIAS>` を指定した `s3api` の呼び出し。

| 項目 | 値 |
|---|---|
| ローカルファイルの MD5 | dc1155e1d30e917b99cc35f609b703a5 |
| PutObject の ETag | "31247f2a74aed98cdeb650ebc894c759-1" |
| HeadObject（2 回）、ListObjectsV2、GetObject の ETag | PutObject と同じ値 |
| `--metadata k=v` 付きの PutObject | 成功（ETag は別の値、`ServerSideEncryption: aws:fsx`） |
| `--content-type` 付きの PutObject | 成功 |

観測: 同じオブジェクトの ETag は、どの呼び出しでも同じ値だった。値は MD5 と一致せず、1 回の PutObject でも `-1` の接尾辞が付く。ユーザーメタデータ付きの PutObject は、AWS CLI では成功した。S3 互換テストスイートの `putObject` の 403 は、メタデータのヘッダーだけが原因とは言えない。
