# X-4 汎用バケットから Access Points への CopyObject（再取得）

実行日時: 2027-01-02T16:05:52Z（UTC）、リージョン: ap-northeast-1。Access Point は FSx for ONTAP のボリュームにアタッチしたもの。バケット名と Access Point の別名は省略して表記する

## 準備: 汎用バケットの作成と、1 オブジェクトの配置
```
http://<bucket>.s3.amazonaws.com/
create-bucket exit=0
"8512cfe43c3efbe726b24328b32f5939"
put-object exit=0
```

## CopyObject: 汎用バケット → Access Points
```
{
    "ServerSideEncryption": "aws:fsx",
    "CopyObjectResult": {
        "ETag": "\"d3ea88291556371a9d6c5ed76ac78c0f-1\"",
        "LastModified": "2027-01-02T16:05:54+00:00"
    }
}
copy-object exit=0
```

## 読み戻し: Access Points 側のオブジェクト
```
{
    "ContentLength": 39,
    "ETag": "\"d3ea88291556371a9d6c5ed76ac78c0f-1\"",
    "StorageClass": "FSX_ONTAP",
    "ServerSideEncryption": "aws:fsx"
}
head-object exit=0
get-object exit=0
content identical
```

## 後始末

Access Points 側のオブジェクト、汎用バケット内のオブジェクトとバケットを削除した。削除後、Access Points 側の HeadObject は 404、`list-objects-v2` の `KeyCount` は null（対象のキーなし）、バケットの HeadBucket は 404 だった。
