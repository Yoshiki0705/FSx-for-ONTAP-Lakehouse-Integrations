> 🌐 Language: **日本語** | [English](../en/demo-guide-06-flexcache-gcnv.md)

# Demo Guide 06: FlexCache（FSx for ONTAP → Google Cloud NetApp Volumes）

> **所要時間**: 約90分（VPN 構成済みの場合）
> **コスト**: ~$15–25（AWS + GCP 合算、検証後に削除する場合）
> **対象読者**: GCP ネイティブストレージと AWS データ連携を検討するエンジニア
> **ONTAP バージョン**: FSx for ONTAP 9.17.1 以降 / Google Cloud NetApp Volumes（Google 管理、バージョン自動）

---

## このガイドの検証の状態

手順レベルのガイドです。このガイドの手順そのものは、実環境では実行していません。

- **別リポジトリの測定**: 2026-12-17 に、別リポジトリ（S3-Burst-on-ONTAP-Files）で、FSx for ONTAP を Origin、Google Cloud NetApp Volumes（ONTAP モード）を Cache とするピアリングと、FlexCache 経由の NFS / SMB / S3 Access Points の測定を、実機で 1 回実施しました。記録は [S3-Burst-on-ONTAP-Files の `docs/ja/verification/flexcache-gcnv-data-path.md`](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/blob/fcb52268a8da28bed411bbb90124d6e91455a0b9/docs/ja/verification/flexcache-gcnv-data-path.md) にあります。この測定は、このガイドの手順を実行したものではありません。
- **手順の根拠**: コマンドとアーキテクチャは、公式ドキュメントと、Guide 01/02（同一リージョン / クロスリージョンの FSx for ONTAP）で検証済みのパターンに基づいています。
- **手順と食い違う点**: 測定の環境は、Step 2 のサービスレベル、クラスタピアの作成方法などで、このガイドの手順と違います。違う点は Step 3 と Step 5 の「注意」に書きました。
- **未実施の検証**: 完全な検証には、外部環境が必要です。必要な項目は [BACKLOG](../BACKLOG.md) の項目 7〜12 にあり、このガイドに当たるのは項目 9（Google Cloud NetApp Volumes の検証、Guide 06 と 11）です。項目 9 は、BACKLOG では未完了のままです。


## このデモで検証すること

```
AWS Cloud (ap-northeast-1)                  Google Cloud (us-central1)
┌────────────────────────────┐              ┌────────────────────────────┐
│  Lambda ──S3 API──▶ S3 AP  │              │                            │
│        │                   │              │  Google Cloud NetApp       │
│        ▼                   │  HA VPN      │  Volumes                   │
│   Origin Volume            │◄════════════▶│    FlexCache Cache Volume  │
│   (FSx for ONTAP)         │  Intercluster│           │                │
│                            │              │    NFSv3 mount             │
│                            │              │   (GCE instance)           │
└────────────────────────────┘              └────────────────────────────┘
```

```mermaid
flowchart LR
    subgraph AWS["AWS Cloud"]
        Lambda["Lambda"]
        S3AP["S3 AP"]
        Origin["Origin Volume\n(FSx for ONTAP)"]
    end
    subgraph GCP["Google Cloud"]
        GCNV["Google Cloud NetApp Volumes FlexCache\n(NFSv3, write-around)"]
        GCE["GCE Instance"]
    end

    Lambda -->|"S3 API"| S3AP --> Origin
    Origin ===|"FlexCache\nHA VPN"| GCNV
    GCNV -->|"NFSv3\n(read/write)"| GCE
```


**主な制約**（Google Cloud、NetApp の公式ドキュメントで確認、2026-11-04）:

| 制約 | 詳細 |
|------|------|
| Origin にできるのは ONTAP モードのボリュームだけ | それ以外の Google Cloud NetApp Volumes ボリュームは Cache にしかなれません。**Flex Unified の ONTAP モードのボリュームは、Origin にもなれます**（[GCP: FlexCache overview](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/overview)） |
| 本デモは NFSv3 でマウントする | Google のドキュメントは、Cache ボリュームが NFSv4.2 に対応しないと書いています（[GCP: Create a FlexCache volume](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/create-flexcache-volume)、2026-12-18 に全文を確認）。NFSv4.0 と 4.1 の可否は、このドキュメントに記述がなく、確認していません |
| read-only ではない（write-around） | **Google Cloud NetApp Volumes FlexCache は書き込み可能。** 既定の write-around では、Cache への書き込みが Origin に転送されて確定する。write-back は別オプション（ONTAP 9.15.1 以降）。書き込みが拒否される典型原因は read-only ではなく、Origin 側の UNIX パーミッション（後述） |
| 管理経路は 2 つ | ONTAP モードは SSH / System Manager 直結不可。`gcloud netapp storage-pools execute`（CLI プロキシ）と Google プロキシ API（ONTAP REST）で操作する |

**検証ポイント:**

| # | 検証項目 | プロトコル |
|:-:|---------|-----------|
| 1 | Lambda → S3 AP で Origin にデータ書き込み | S3 |
| 2 | Google Cloud NetApp Volumes FlexCache で NFSv3 データアクセス | NFSv3 |
| 3 | Origin 更新 → Google Cloud NetApp Volumes Cache 反映の遅延測定 | NFSv3 |

---



## 前提条件

[共通前提条件](./demo-guide-00-prerequisites.md) に加え:

| リソース | クラウド | 説明 |
|----------|---------|------|
| FSx for ONTAP | AWS | Origin Volume |
| Google Cloud NetApp Volumes Storage Pool + Volume | GCP | FlexCache Cache |
| HA VPN | AWS ↔ GCP | 暗号化トンネル |
| GCP VPC (PSA 有効) | GCP | Google Cloud NetApp Volumes 接続用 Private Service Access |

### 追加ツール

| ツール | 用途 |
|--------|------|
| `gcloud` CLI | GCP / Google Cloud NetApp Volumes リソース管理 |

---



## Step 0: 環境変数の設定

```bash
# === AWS 側 ===
export AWS_REGION="ap-northeast-1"
export FS_ID="fs-0EXAMPLE1234abcde"
export SVM_NAME_AWS="svm-origin"
export SECRET_ARN="arn:aws:secretsmanager:ap-northeast-1:123456789012:secret:fsxn-admin-XXXXXX"

# === GCP 側 ===
export GCP_PROJECT="my-project-123456"
export GCP_REGION="us-central1"
export GCP_ZONE="us-central1-a"
export GCP_VPC="gcnv-vpc"
export GCP_CIDR="10.150.0.0/16"

# === 共通 ===
export ORIGIN_VOL="vol_gcnv_origin"
```

---



## Step 1: GCP HA VPN 設定

> VPN の設定手順は [Demo Guide 04 Step 1](./demo-guide-04-flexcache-cvo-gcp.md#step-1-gcp-ha-vpn-の作成) と同一です。AWS ↔ GCP 間の HA VPN を構成してください。

```bash
# VPN 接続確認
gcloud compute vpn-tunnels describe <tunnel-name> \
  --region "$GCP_REGION" --project "$GCP_PROJECT" \
  --format='value(status)'
# 期待値: ESTABLISHED
```

---



## Step 2: Google Cloud NetApp Volumes Storage Pool の作成

```bash
# Private Service Access の設定（Google Cloud NetApp Volumes 接続に必要）
gcloud compute addresses create gcnv-psa-range \
  --global \
  --purpose VPC_PEERING \
  --prefix-length 20 \
  --network "$GCP_VPC" \
  --project "$GCP_PROJECT"

gcloud services vpc-peerings connect \
  --service netapp.servicenetworking.goog \
  --ranges gcnv-psa-range \
  --network "$GCP_VPC" \
  --project "$GCP_PROJECT"

# Storage Pool 作成
gcloud netapp storage-pools create gcnv-demo-pool \
  --location "$GCP_REGION" \
  --capacity 2048 \
  --service-level PREMIUM \
  --network "$GCP_VPC" \
  --project "$GCP_PROJECT"
```

**期待される出力:**
```
Created storage pool [gcnv-demo-pool].
```

---



## Step 3: Google Cloud NetApp Volumes FlexCache Volume の作成

Google Cloud NetApp Volumes の Cache は、`gcloud netapp volumes create` の `--cache-parameters` に、Origin のクラスタ名、SVM 名、ボリューム名、Intercluster LIF の IP アドレスを渡して作ります。作成後に、Origin 側（FSx for ONTAP）でクラスタピアと SVM ピアを作ります（[GCP: Create a FlexCache volume](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/create-flexcache-volume)、2026-12-18 に全文を確認）。

> **この Step のコマンドは、Google のドキュメントに沿って書いたもので、実環境では実行していません。**

```bash
# FSx for ONTAP の Intercluster LIF を取得
MGMT_IP=$(aws fsx describe-file-systems --file-system-ids "$FS_ID" \
  --query 'FileSystems[0].OntapConfiguration.Endpoints.Management.IpAddresses[0]' \
  --output text --region "$AWS_REGION")

CREDS=$(aws secretsmanager get-secret-value --secret-id "$SECRET_ARN" \
  --query SecretString --output text --region "$AWS_REGION")
ONTAP_USER=$(echo "$CREDS" | jq -r '.username')
ONTAP_PASS=$(echo "$CREDS" | jq -r '.password')

AWS_IC_LIFS=$(curl -sk -u "${ONTAP_USER}:${ONTAP_PASS}" \
  "https://${MGMT_IP}/api/network/ip/interfaces?services=intercluster_core&fields=ip.address" \
  | jq -r '.records[].ip.address')
echo "AWS Intercluster LIFs: $AWS_IC_LIFS"

# --cache-parameters に渡す Origin の情報（IP アドレスは # 区切り）
ORIGIN_CLUSTER=$(curl -sk -u "${ONTAP_USER}:${ONTAP_PASS}" \
  "https://${MGMT_IP}/api/cluster?fields=name" | jq -r '.name')
PEER_IPS=$(echo "$AWS_IC_LIFS" | paste -sd '#' -)
```

```bash
# Google Cloud NetApp Volumes の Cache ボリューム作成（--cache-parameters が Cache であることと Origin を指定する）
gcloud netapp volumes create gcnv-cache-vol \
  --location "$GCP_REGION" \
  --capacity 1024 \
  --storage-pool gcnv-demo-pool \
  --protocols NFSv3 \
  --share-name gcnv_cache \
  --snapshot-directory=false \
  --multiple-endpoints=true \
  --cache-parameters="peer-volume-name=${ORIGIN_VOL},peer-svm-name=${SVM_NAME_AWS},peer-cluster-name=${ORIGIN_CLUSTER},peer-ip-addresses=${PEER_IPS}" \
  --project "$GCP_PROJECT"

# ピアリングの状態を読む。cacheState が PENDING_CLUSTER_PEERING / PENDING_SVM_PEERING の間は、
# 出力の command に示された cluster peer create / vserver peer create を Origin 側で実行し、
# 1 分待ってから読み直す。PEERED になれば作成完了
gcloud netapp volumes describe gcnv-cache-vol \
  --location "$GCP_REGION" --project "$GCP_PROJECT"
```

> **注意**: Google Cloud NetApp Volumes FlexCache の作成手順は Google Cloud のリリース状況により異なる場合があります。最新の手順は [Google Cloud NetApp Volumes Documentation](https://cloud.google.com/netapp/volumes/docs) を参照してください。

> **注意（ONTAP モードのストレージ プールでの違い）**: 次の観測は、2026-12-17 に別リポジトリの測定で、ONTAP モードのストレージ プール（Flex サービスレベル、Unified、ゾーナル）を使って 1 回得たものです。Step 2 の `PREMIUM` のストレージ プールとは条件が違います。
> - Origin ボリュームでは、アクセス時刻の更新（`-atime-update`）を無効にします。Google のドキュメントが要求しています。測定の Origin は、元から無効でした
> - Google のドキュメントは、ONTAP モードのボリュームの Cache を、クラスタと SVM のピアリングのあとに、ONTAP の `volume flexcache create` で作ると書いています（2026-12-18 に確認）。上の `gcloud netapp volumes create` とは別の経路です
> - ONTAP モードのストレージ プールに `gcloud netapp storage-pools execute` を実行するときは、`--location` にゾーンを渡します。リージョンを渡すと、結果が 0 件になりました
> - Google Cloud NetApp Volumes 側の Cache（FlexCache）の最小サイズは 100 GB です。20 GB ではジョブが失敗し、エラーに最小値が出ました。失敗したボリューム名は 180 秒間は再利用できませんでした
> - クラスタピアは、CLI プロキシの `cluster peer create` が対話入力を要するため使えず、ONTAP REST（Google のプロキシ API）で作りました。パスフレーズは AWS が発行する値ではありません。AWS には Secrets Manager のシークレットの ARN を渡し、同じ値を Google の Secret Manager にも置きました。Google Cloud NetApp Volumes 側の `-generate-passphrase` は、パスフレーズが 1 時間で失効し、値が画面に出るため、使いませんでした。AWS 側のクラスタピアと SVM ピアは、AWS の API（`create-cluster-peer` と `create-storage-virtual-machine-peer`）で作れました
> - 詳細は [S3-Burst-on-ONTAP-Files の `docs/ja/verification/flexcache-gcnv-data-path.md`](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/blob/fcb52268a8da28bed411bbb90124d6e91455a0b9/docs/ja/verification/flexcache-gcnv-data-path.md) の「設計時の考慮事項」と「つまずきと回避」にあります

---



## Step 4: Origin Volume + S3 AP + Lambda Writer（AWS 側）

> [Demo Guide 01 Step 4-6](./demo-guide-01-flexcache-same-region.md#step-4-origin-volume-作成--s3-ap-アタッチ) を参照。

---



## Step 5: NFSv3 検証（GCE インスタンス）

```bash
# GCE インスタンスに SSH
gcloud compute ssh gcnv-test-vm --zone "$GCP_ZONE" --project "$GCP_PROJECT"

# Google Cloud NetApp Volumes マウントポイント確認
GCNV_MOUNT_IP=$(gcloud netapp volumes describe gcnv-cache-vol \
  --location "$GCP_REGION" --project "$GCP_PROJECT" \
  --format='value(mountOptions.export)')

# NFSv3 マウント
sudo mkdir -p /mnt/gcnv_cache
sudo mount -t nfs -o vers=3,hard,rsize=65536,wsize=65536 \
  ${GCNV_MOUNT_IP}:/gcnv_cache /mnt/gcnv_cache

# マウント確認
df -h /mnt/gcnv_cache
```

```bash
# Lambda が書き込んだデータの読み取り
ls -la /mnt/gcnv_cache/demo-data/
cat /mnt/gcnv_cache/demo-data/sensor-001.json | jq .
```

**期待される出力:**
```json
{
  "sensor_id": "S001",
  "temperature": 23.5,
  "humidity": 65,
  "ts": 1753090800
}
```

> **注意**: Google Cloud NetApp Volumes FlexCache は read-only ではありません。既定の write-around で、Cache への書き込みは Origin に転送されて確定します。書き込みが `Permission denied` になる場合、原因は read-only ではなく **Origin（AWS 側）ボリュームの UNIX パーミッション**です。Origin 直下が `root:root` の `755` で、一般ユーザーから書くと拒否されます。書き込ませたいユーザーの UID/GID に、Origin 側のボリュームの所有者を合わせます（詳細は後述の「クロスクラウドの構築とピアリング」）。

> **注意（ONTAP モードの SVM のエクスポートポリシーと LIF）**: 2026-12-17 の測定（1 回）では、Google Cloud NetApp Volumes の SVM の既定のエクスポートポリシーはルールが 0 件でした。NFS で読むには、クライアントのアドレス範囲を許可するルールを、エクスポートポリシーに足します。NAS 用の LIF は名前が `ilbnas` のもので、名前が `san` の LIF に NFS でマウントすると、応答が返らずに止まりました。

```bash
# Write テスト（Origin 側のパーミッションが適合していれば成功する）
echo "FlexCache write test from GCP" > /mnt/gcnv_cache/demo-data/write-test.txt
cat /mnt/gcnv_cache/demo-data/write-test.txt
# Permission denied の場合は Origin 側の所有者・パーミッションを確認する
```

---



## Step 6: Origin 更新 → Cache 反映テスト

```bash
# AWS 側で Lambda からデータを追加
aws lambda invoke \
  --function-name tc09-s3ap-writer \
  --payload '{"prefix": "demo-data/gcnv-test"}' \
  --cli-binary-format raw-in-base64-out \
  /tmp/gcnv-test.json --region "$AWS_REGION"

# GCE 側で反映確認（待ち時間の 60 秒は、このガイドで置いた値で、測定に基づく値ではありません）
sleep 60
ls /mnt/gcnv_cache/demo-data/gcnv-test/
```

---



## クリーンアップ

```bash
# 1. GCE: NFS アンマウント
sudo umount /mnt/gcnv_cache

# 2. Google Cloud NetApp Volumes のボリューム削除
gcloud netapp volumes delete gcnv-cache-vol \
  --location "$GCP_REGION" --project "$GCP_PROJECT" --quiet

# 3. Google Cloud NetApp Volumes Storage Pool 削除
gcloud netapp storage-pools delete gcnv-demo-pool \
  --location "$GCP_REGION" --project "$GCP_PROJECT" --quiet

# 4. VPN 削除（Demo Guide 04 参照）

# 5. AWS 側: Origin Volume + S3 AP 削除（Demo Guide 01 参照）
```

---



## トラブルシューティング

| 症状 | 原因 | 対処 |
|------|------|------|
| Google Cloud NetApp Volumes のボリューム作成失敗 | PSA 未設定 | `vpc-peerings connect` が完了しているか確認 |
| NFSv4.2 でマウントできない | Google のドキュメントは、Cache ボリュームが NFSv4.2 に対応しないと書いています | `-o vers=3` を指定（本ガイドの手順） |
| "Permission denied"（書き込み時） | Origin（AWS 側）の UNIX パーミッション不適合。read-only ではない | Origin 直下の所有者・モードを書き込みユーザーに合わせる（「クロスクラウドの構築とピアリング」参照） |
| Cache にデータが見えない | VPN 経由の接続問題 | VPN トンネル状態 + Intercluster ポートを確認 |
| 60 秒待ってもデータが見えない | Cache ボリュームの状態が `PEERED` ではない可能性 | `gcloud netapp volumes describe` の `cacheState` と、GCP Console の Volume 状態を確認 |

---



## クロスクラウドの構築とピアリング（補足）

> この節の根拠は、GCP、NetApp、AWS の公開ドキュメントです（2026-11-04 に全文を確認）。実 ID・IP・SVM 名・UID/GID は含めず一般化しています。このリポジトリでは、この Google Cloud NetApp Volumes 構成を実機で再現していません。

AWS ↔ GCP を HA VPN で結んで FlexCache を張るとき、本デモの手順に加えて、次の点を確認します。

### ネットワークと経路伝播

- **Cloud Router は GLOBAL 動的ルーティングにする。** リージョン単位だと、別リージョンのサブネットから対向（AWS）への経路が学習されません。
- **PSA ピアリングのカスタムルート交換を有効化する。** Google Cloud NetApp Volumes の実体は PSA 経由の Google/NetApp 管理基盤にあります。Cloud Router が AWS から受けた経路を Google Cloud NetApp Volumes 基盤へ伝えるため、ピアリングの `--export-custom-routes` / `--import-custom-routes` を有効にします。
- **Google Cloud NetApp Volumes 側の intercluster 範囲を Cloud Router で広報する。** AWS 側の Origin から Google Cloud NetApp Volumes の intercluster IP へ届くようにします。

### MTU とフラグメンテーション

- **HA VPN（IPsec）はジャンボフレームを通せません。** Google のドキュメントは、Cloud VPN（HA VPN を含む）のゲートウェイ MTU を 1460 バイトとしています（[GCP: Cloud VPN MTU considerations](https://docs.cloud.google.com/network-connectivity/docs/vpn/concepts/mtu-considerations)、2026-12-18 に確認）。intercluster ポートが MTU 9000/9001 の既定だと、IPsec のオーバーヘッドで IP フラグメンテーションが起き、スループット低下やセッション切断の原因になります。
- **両拠点のブロードキャストドメイン MTU を VPN に合う値（1350〜1400 程度）に下げる。** 疎通確認は、フラグメント禁止（DF ビット）の ping でパケット分割なしに通る最大サイズを探します。通常の ping は経路側が勝手に分割するため、問題に気づけません。

### ONTAP ピアリング（Google Cloud NetApp Volumes ONTAP モード側の制約）

- **`cluster peer create` は CLI プロキシでは実行できません。** 対話コマンドのため、Google Cloud NetApp Volumes 側は ONTAP REST API で行います（[GCP: Manage ONTAP in ONTAP-mode](https://docs.cloud.google.com/netapp/volumes/docs/ontap/manage-ontap)）。第三者の Qiita の連載は CLI プロキシ経由の例を示しますが、Google のドキュメントは REST API を案内しています。採用前に現行ドキュメントで確認してください。
- **本番では、認証付きのクラスタピアを推奨します。** 無認証のピアが 1 つでも残る間は、ピア認証の設定を認証必須に戻せないためです（次の項目）。パスフレーズの作り方は 2 通りあります。AWS の API を使う場合は、AWS 側でパスフレーズを決めて Secrets Manager のシークレットに入れ、同じ値を Google の Secret Manager にも置き、Google Cloud NetApp Volumes 側を REST API で作ります（別リポジトリの測定で 1 回確認）。Google Cloud NetApp Volumes 側で `-generate-passphrase` を使う方法は、パスフレーズが 1 時間で失効し、値が画面に出るため、この測定では使いませんでした。
- **無認証ピアには解除不能の制約があります。** 無認証ピア（`-no-authentication true`）を使うと、無認証の関係が 1 つでも残る間は、クラスタ全体のポリシーを認証必須（`-is-unauthenticated-access-permitted false`）に戻せません（ONTAP の仕様。[NetApp: cluster peer policy modify](https://docs.netapp.com/us-en/ontap-cli/cluster-peer-policy-modify.html)）。無認証で運用する場合は、HA VPN の暗号化とセキュリティグループでの接続元制限で担保します。撤去するときは、先にピアを削除してからポリシーを戻す順序になると考えています（ONTAP の拒否の条件から導いた順序で、実行して確かめていません）。

### 書き込みと Origin のパーミッション

- **書き込みは Origin（AWS）側の UNIX パーミッションに従います。** Origin ボリューム直下が `root:root` の `755` のままだと、GCP 側の一般ユーザーからの書き込みは `Permission denied` になります。書き込ませたいユーザーの UID/GID に、Origin 側のボリュームの所有者を合わせます。`777` は切り分け用の暫定値です。恒久設定では、所有者を書き込みユーザーに合わせたうえで `755` に戻す方法が考えられますが、その状態での書き込みは確認していません。

出典（第三者の記事）: Google Cloud NetApp Volumes の ONTAP モードでの HA VPN、ピアリング、FlexCache の構築を書いた Qiita の連載（全 3 章）。本節の主張は、上記の公開ドキュメントで確認しています（2026-11-04）。

## 参考リンク

- [GCP Docs: NetApp Volumes](https://cloud.google.com/netapp/volumes/docs)
- [GCP Docs: Manage ONTAP in ONTAP-mode](https://docs.cloud.google.com/netapp/volumes/docs/ontap/manage-ontap)
- [GCP Docs: FlexCache overview (ONTAP-mode)](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/overview)
- [GCP Docs: HA VPN](https://cloud.google.com/network-connectivity/docs/vpn/concepts/overview)
- [NetApp Docs: FlexCache](https://docs.netapp.com/us-en/ontap/flexcache/index.html)
- [NetApp Docs: cluster peer policy modify](https://docs.netapp.com/us-en/ontap-cli/cluster-peer-policy-modify.html)
- [Demo Guide 04: FlexCache CVO on GCP](./demo-guide-04-flexcache-cvo-gcp.md)
- [Demo Guide 01: FlexCache 同一リージョン](./demo-guide-01-flexcache-same-region.md)
