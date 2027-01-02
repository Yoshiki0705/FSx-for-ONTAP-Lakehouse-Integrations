# Snowflake が IAM ロールを引き受けるときのセッションポリシー（CloudTrail）

確認日: 2027-01-02（日本時間）。CloudTrail の `AssumeRole` の記録（リージョン us-east-1。Snowflake の STS の呼び出しは、このリージョンに記録された）。`requestParameters.policy` のセッションポリシーの `Resource` を、ロールと時刻ごとに整理した。識別子は伏せている。

| ステージの設定 | セッションポリシーの Resource | Action |
|---|---|---|
| `AWS_ACCESS_POINT_ARN` なし（ストレージ統合のロール） | `*`、`arn:aws:s3:::<AP_ALIAS>`、`arn:aws:s3:::<AP_ALIAS>/*`（別名をバケット名にした ARN） | `s3:GetO*`、`s3:ListB*`、`s3:PutO*`、`s3:DeleteO*`、`kms:Decrypt`、`kms:GenerateDataKey` |
| `AWS_ACCESS_POINT_ARN` あり（同じロール） | 上記に加えて、`arn:aws:s3:ap-northeast-1:<ACCOUNT_ID>:accesspoint/<AP_NAME>` と `.../accesspoint/<AP_NAME>/object/*` | 同じ |
| クエリの読み取りだけの引き受け（ARN あり） | 上記の Resource のうち、`snowflake-readme-verify/*` に絞ったもの（バケット形式と access point 形式の両方） | `s3:GetO*`、`s3:ListB*`、`kms:Decrypt`、`kms:GenerateDataKey` |
| UNIX 型 AP 用のロール（ARN あり） | `arn:aws:s3:::<AP_ALIAS>` と `.../*` に加えて、`accesspoint/<AP_NAME>` と `.../object/*` | 同じ |

観測: ARN なしのステージのセッションポリシーには、access point の ARN がない。LIST は `arn:aws:s3:::<AP_ALIAS>`（バケット形式）に一致して成功し、SELECT は access point の ARN で認可されるため、セッションポリシーで拒否される、と読める。この解釈を Snowflake は文書化していない。記録は、セッションポリシーの内容までを示す。
