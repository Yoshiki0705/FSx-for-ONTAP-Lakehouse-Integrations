# S3 互換テストスイートの実行結果
実施: 2027-01-02。スイート: snowflakedb/snowflake-s3compat-api-test-suite、コミット 0fe360f。対象: FSx for ONTAP の S3 Access Points（別名をバケット名に使用）、エンドポイント `s3.ap-northeast-1.amazonaws.com`、`--skip-large`（5 GB の単発 PUT は未実施）。
## ローカルでの変更（スイートの判定ロジックは変えていない）

このマシンの認証は SSO の一時認証情報で、スイートは静的キーしか受け取らない。長期キーは作らない方針のため、次の 2 点だけ変更した。

1. 認証情報の受け渡しにセッショントークンを追加（`AWS_SESSION_TOKEN` があれば `AwsSessionCredentials` を使う）。
2. 書き込み先の接頭辞を `test-suite/ops` から `snowflake-readme-verify/test-suite/ops` へ変更（承認済みの範囲に収めるため）。

負の認証テスト（無効なキー）にも同じトークンが付くため、それらの結果は厳密ではない（README の注記では 4xx なら合格）。
## 結果（9 項目）

| 項目 | 結果 |
|---|---|
| getBucketRegion | 合格 |
| getObject | 合格 |
| getObjectMetadata | 失敗: 期待した ETag と、取得した ETag が一致しない |
| putObject | エラー: ユーザーメタデータ付きの PutObject が 403 Access Denied |
| listObjectsV2（1,100 件） | 合格 |
| deleteObject | 合格 |
| deleteObjects | 合格 |
| copyObject | 失敗: 期待した ETag と、取得した ETag が一致しない |
| generatePresignedUrl | 合格 |

6 項目が合格、2 項目が失敗、1 項目がエラー。
## 観測

- ETag の失敗は 2 項目とも同じ型: 期待値と実際の値が、どちらも `<32 桁の 16 進>-1` の形で、値が異なる。AWS の公式ドキュメントは、この Access Point の ETag が MD5 ダイジェストではないと記載している。
- 後始末の `DeleteObjects` が、1 件のキーに `InvalidArgument` を返した（ログ抜粋は下）。

## スイートの出力（抜粋）

```
S3Compat API Test Cleanup fail. com.snowflake.s3compatapitestsuite.compatapi.S3CompatApiException: DeleteObjects failed for 1 objects, first: S3Error(Key=snowflake-readme-verify/test-suite/ops/GET_OBJECT_TEST/src/main/resources/test1.txt, Code=InvalidArgument, Message=Invalid Argument)
com.snowflake.s3compatapitestsuite.compatapi.S3CompatApiException: DeleteObjects failed for 1 objects, first: S3Error(Key=snowflake-readme-verify/test-suite/ops/GET_OBJECT_TEST/src/main/resources/test1.txt, Code=InvalidArgument, Message=Invalid Argument)
[ERROR] Tests run: 9, Failures: 2, Errors: 1, Skipped: 0, Time elapsed: 10.227 s <<< FAILURE! - in com.snowflake.s3compatapitestsuite.compatapi.S3CompatApiTest
[ERROR] getObjectMetadata  Time elapsed: 1.473 s  <<< FAILURE!
org.opentest4j.AssertionFailedError: expected: <2328c5642a4d997bf3e7a0e6bd2cc0a9-1> but was: <91f08e3e66df6de70ee16cbb170ed667-1>
[ERROR] copyObject  Time elapsed: 0.626 s  <<< FAILURE!
org.opentest4j.AssertionFailedError: expected: <d639c6d3e6388f8395b58697e63203a6-1> but was: <85792714b945b107ffd12898b8cf8673-1>
com.snowflake.s3compatapitestsuite.compatapi.S3CompatApiException: Access Denied (Service: S3, Status Code: 403, Request ID: VFS4NMD44V6YB1V3, Extended Request ID: <masked>) (SDK Attempt Count: 1)
Caused by: software.amazon.awssdk.services.s3.model.S3Exception: Access Denied (Service: S3, Status Code: 403, Request ID: VFS4NMD44V6YB1V3, Extended Request ID: <masked>) (SDK Attempt Count: 1)
[ERROR]   S3CompatApiTest.copyObject:390 expected: <d639c6d3e6388f8395b58697e63203a6-1> but was: <85792714b945b107ffd12898b8cf8673-1>
[ERROR]   S3CompatApiTest.getObjectMetadata:266 expected: <2328c5642a4d997bf3e7a0e6bd2cc0a9-1> but was: <91f08e3e66df6de70ee16cbb170ed667-1>
[ERROR] Tests run: 9, Failures: 2, Errors: 1, Skipped: 0
[ERROR] BUILD FAILURE
```

## ローカル差分

```diff
diff --git a/s3compatapi/src/main/java/com/snowflake/s3compatapitestsuite/EnvConstants.java b/s3compatapi/src/main/java/com/snowflake/s3compatapitestsuite/EnvConstants.java
index e30c47c..cc9f3ac 100644
--- a/s3compatapi/src/main/java/com/snowflake/s3compatapitestsuite/EnvConstants.java
+++ b/s3compatapi/src/main/java/com/snowflake/s3compatapitestsuite/EnvConstants.java
@@ -17,7 +17,7 @@ public class EnvConstants {
     /**
      * A prefix under region {@value  BUCKET_AT_REGION_1}
      */
-    public static final String PREFIX_FOR_BUCKET_AT_REG_1 = "test-suite/ops";
+    public static final String PREFIX_FOR_BUCKET_AT_REG_1 = "snowflake-readme-verify/test-suite/ops";
     /**
      * A local file for testing.
      */
diff --git a/s3compatapi/src/main/java/com/snowflake/s3compatapitestsuite/compatapi/S3CompatStorageClient.java b/s3compatapi/src/main/java/com/snowflake/s3compatapitestsuite/compatapi/S3CompatStorageClient.java
index 1f9525b..aab6814 100644
--- a/s3compatapi/src/main/java/com/snowflake/s3compatapitestsuite/compatapi/S3CompatStorageClient.java
+++ b/s3compatapi/src/main/java/com/snowflake/s3compatapitestsuite/compatapi/S3CompatStorageClient.java
@@ -133,6 +133,10 @@ public class S3CompatStorageClient implements StorageClient {
         if (credentials == null) {
             return AnonymousCredentialsProvider.create();
         }
+        String tok = System.getenv("AWS_SESSION_TOKEN");
+        if (tok != null && !tok.isEmpty()) {
+            return StaticCredentialsProvider.create(software.amazon.awssdk.auth.credentials.AwsSessionCredentials.create(credentials.getAccessKey(), credentials.getSecretKey(), tok));
+        }
         return StaticCredentialsProvider.create(AwsBasicCredentials.create(credentials.getAccessKey(), credentials.getSecretKey()));
     }
 
```
