> 🌐 Language: [日本語](../ja/demo-guide-06-flexcache-gcnv.md) | **English**

# Demo Guide 06: FlexCache (FSx for ONTAP → Google Cloud NetApp Volumes)

> **Time required**: about 90 minutes (if the VPN is already set up)
> **Cost**: about $15 to $25 (AWS and Google Cloud combined, if deleted after verification)
> **Audience**: engineers evaluating Google Cloud native storage together with AWS data integration
> **ONTAP version**: FSx for ONTAP 9.17.1 or later / Google Cloud NetApp Volumes (managed by Google, version updated automatically)

---

## Validation Status of This Guide

This is a procedure-level guide. The steps in this guide were not run in a live environment.

- **Measurement in another repository**: On 2026-12-17, a separate repository (S3-Burst-on-ONTAP-Files) measured peering with FSx for ONTAP as the origin and Google Cloud NetApp Volumes (ONTAP mode) as the cache, and NFS / SMB / S3 Access Points through FlexCache, once on real systems. The record is [`docs/en/verification/flexcache-gcnv-data-path.md` in S3-Burst-on-ONTAP-Files](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/blob/fcb52268a8da28bed411bbb90124d6e91455a0b9/docs/en/verification/flexcache-gcnv-data-path.md). That measurement did not run the steps of this guide.
- **Basis of the steps**: The commands and architecture are based on official documentation and on patterns validated in Guide 01/02 (same-region / cross-region FSx for ONTAP).
- **Where the measurement differs from the steps**: The measured environment differs from the steps in this guide, for example in the Step 2 service level and in how the cluster peer is created. The differences are in the notes under Step 3 and Step 5.
- **Validation not yet done**: Full validation needs an external environment. It is tracked as item 9 (Google Cloud NetApp Volumes validation, Guides 06 and 11) in the [BACKLOG](../BACKLOG.md), and that item is still open.


## What This Demo Validates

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


**Key constraints** (confirmed in the official Google Cloud and NetApp documentation, 2026-11-04):

| Constraint | Details |
|------|------|
| Only ONTAP-mode volumes can be an Origin | Other Google Cloud NetApp Volumes volumes can only be a Cache. **Flex Unified ONTAP-mode volumes can be an Origin as well** ([GCP: FlexCache overview](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/overview)) |
| This demo mounts over NFSv3 | The Google documentation says cache volumes do not support NFSv4.2 ([GCP: Create a FlexCache volume](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/create-flexcache-volume), read in full 2026-12-18). That page does not say whether NFSv4.0 or 4.1 works, and this guide has not checked |
| Not read-only (write-around) | **Google Cloud NetApp Volumes FlexCache is writable.** With the default write-around, a write to the cache is forwarded to the origin and committed there. Write-back is a separate option (ONTAP 9.15.1 and later). A rejected write is caused not by read-only but by the origin-side UNIX permissions (see below) |
| Two management paths | ONTAP-mode has no direct SSH / System Manager. Operate it through `gcloud netapp storage-pools execute` (CLI proxy) and the Google proxy API (ONTAP REST) |

**Validation points:**

| # | Validation item | Protocol |
|:-:|---------|-----------|
| 1 | Lambda writes data to the Origin through S3 Access Points | S3 |
| 2 | NFSv3 data access via Google Cloud NetApp Volumes FlexCache | NFSv3 |
| 3 | Delay until an Origin update appears in the Google Cloud NetApp Volumes Cache | NFSv3 |

---



## Prerequisites

[Common prerequisites](../en/demo-guide-00-prerequisites.md), plus the following:

| Resource | Cloud | Description |
|----------|---------|------|
| FSx for ONTAP | AWS | Origin Volume |
| Google Cloud NetApp Volumes Storage Pool + Volume | GCP | FlexCache Cache |
| HA VPN | AWS ↔ GCP | encrypted tunnel |
| GCP VPC (Private Service Access enabled) | GCP | Private Service Access for Google Cloud NetApp Volumes |

### Additional tools

| Tool | Purpose |
|--------|------|
| `gcloud` CLI | Manage Google Cloud and Google Cloud NetApp Volumes resources |

---



## Step 0: Set Environment Variables

```bash
# === AWS Side ===
export AWS_REGION="ap-northeast-1"
export FS_ID="fs-0EXAMPLE1234abcde"
export SVM_NAME_AWS="svm-origin"
export SECRET_ARN="arn:aws:secretsmanager:ap-northeast-1:123456789012:secret:fsxn-admin-XXXXXX"

# === GCP Side ===
export GCP_PROJECT="my-project-123456"
export GCP_REGION="us-central1"
export GCP_ZONE="us-central1-a"
export GCP_VPC="gcnv-vpc"
export GCP_CIDR="10.150.0.0/16"

# === Common ===
export ORIGIN_VOL="vol_gcnv_origin"
```

---



## Step 1: Set up Google Cloud HA VPN

> The VPN setup procedure follows [Demo Guide 04 Step 1](../en/demo-guide-04-flexcache-cvo-gcp.md#step-1-create-gcp-ha-vpn). Set up HA VPN between AWS and Google Cloud.

```bash
# Verify the VPN tunnel
gcloud compute vpn-tunnels describe <tunnel-name> \
  --region "$GCP_REGION" --project "$GCP_PROJECT" \
  --format='value(status)'
# Expected value: ESTABLISHED
```

---



## Step 2: Create the Google Cloud NetApp Volumes storage pool

```bash
# Configure Private Service Access (required for Google Cloud NetApp Volumes)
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

# Create the storage pool
gcloud netapp storage-pools create gcnv-demo-pool \
  --location "$GCP_REGION" \
  --capacity 2048 \
  --service-level PREMIUM \
  --network "$GCP_VPC" \
  --project "$GCP_PROJECT"
```

**Expected output:**
```
Created storage pool [gcnv-demo-pool].
```

---



## Step 3: Create the Google Cloud NetApp Volumes FlexCache volume

You create the Google Cloud NetApp Volumes Cache with `gcloud netapp volumes create`, passing the Origin's cluster name, SVM name, volume name, and intercluster LIF IP addresses in `--cache-parameters`. After the Cache volume exists, you create the cluster peer and the SVM peer on the Origin side (FSx for ONTAP). See [GCP: Create a FlexCache volume](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/create-flexcache-volume), read in full on 2026-12-18.

> **The commands in this step follow the Google documentation and have not been run in a live environment.**

```bash
# Get the intercluster LIFs of FSx for ONTAP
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

# Origin values to pass in --cache-parameters (IP addresses are separated by #)
ORIGIN_CLUSTER=$(curl -sk -u "${ONTAP_USER}:${ONTAP_PASS}" \
  "https://${MGMT_IP}/api/cluster?fields=name" | jq -r '.name')
PEER_IPS=$(echo "$AWS_IC_LIFS" | paste -sd '#' -)
```

```bash
# Create the Google Cloud NetApp Volumes Cache volume (--cache-parameters marks it as a Cache and names the Origin)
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

# Read the peering state. While cacheState is PENDING_CLUSTER_PEERING or PENDING_SVM_PEERING,
# run the cluster peer create / vserver peer create command shown in the output's command field
# on the Origin side, wait one minute, and read the state again. PEERED means the Cache is created
gcloud netapp volumes describe gcnv-cache-vol \
  --location "$GCP_REGION" --project "$GCP_PROJECT"
```

> **Note**: The way to create a Google Cloud NetApp Volumes FlexCache can change with Google Cloud releases. See the [Google Cloud NetApp Volumes documentation](https://cloud.google.com/netapp/volumes/docs) for the current procedure.

> **Note (differences with an ONTAP-mode storage pool)**: The observations below come from one measurement on 2026-12-17 in a separate repository, which used an ONTAP-mode storage pool (Flex service level, Unified, zonal). The Step 2 storage pool uses `PREMIUM`, so the conditions differ.
> - On the Origin volume, turn off access-time updates (`-atime-update`). The Google documentation requires this. The Origin in the measurement already had it off
> - For an ONTAP-mode volume, the Google documentation says to peer the clusters and SVMs first and then create the Cache with ONTAP `volume flexcache create` (read 2026-12-18). That is a different path from the `gcloud netapp volumes create` command above
> - `gcloud netapp storage-pools execute` against an ONTAP-mode pool takes a zone in `--location`. Passing a Region returned 0 items
> - The minimum size of the cache (FlexCache) on the Google Cloud NetApp Volumes side is 100 GB. 20 GB made the job fail, and the error states the minimum. A failed volume name could not be reused for 180 seconds
> - The cluster peer could not be made with the CLI proxy, because `cluster peer create` needs interactive input. It was made with ONTAP REST through Google's proxy API. The passphrase is not a value AWS issues. AWS was given the ARN of a Secrets Manager secret, and the same value was placed in Google Secret Manager. The `-generate-passphrase` option on the Google Cloud NetApp Volumes side was not used, because its passphrase expires after 1 hour and the value is shown on screen. The cluster peer and the SVM peer on the AWS side could be created with AWS APIs (`create-cluster-peer` and `create-storage-virtual-machine-peer`)
> - Details are in the sections "Design considerations" and "Pitfalls and workarounds" of [`docs/en/verification/flexcache-gcnv-data-path.md` in S3-Burst-on-ONTAP-Files](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/blob/fcb52268a8da28bed411bbb90124d6e91455a0b9/docs/en/verification/flexcache-gcnv-data-path.md)

---



## Step 4: Origin volume, S3 Access Points, and Lambda writer (AWS side)

> Follow [Demo Guide 01, Steps 4 to 6](../en/demo-guide-01-flexcache-same-region.md#step-4-create-origin-volume--attach-s3-ap).

---



## Step 5: Verify NFSv3 from a GCE instance

```bash
# SSH into GCE instance
gcloud compute ssh gcnv-test-vm --zone "$GCP_ZONE" --project "$GCP_PROJECT"

# Get the Google Cloud NetApp Volumes mount address
GCNV_MOUNT_IP=$(gcloud netapp volumes describe gcnv-cache-vol \
  --location "$GCP_REGION" --project "$GCP_PROJECT" \
  --format='value(mountOptions.export)')

# NFSv3 mount
sudo mkdir -p /mnt/gcnv_cache
sudo mount -t nfs -o vers=3,hard,rsize=65536,wsize=65536 \
  ${GCNV_MOUNT_IP}:/gcnv_cache /mnt/gcnv_cache

# Verify the mount
df -h /mnt/gcnv_cache
```

```bash
# Read the data that Lambda wrote
ls -la /mnt/gcnv_cache/demo-data/
cat /mnt/gcnv_cache/demo-data/sensor-001.json | jq .
```

**Expected output:**
```json
{
  "sensor_id": "S001",
  "temperature": 23.5,
  "humidity": 65,
  "ts": 1753090800
}
```

> **Note**: Google Cloud NetApp Volumes FlexCache is not read-only. With the default write-around, a write to the cache is forwarded to the origin and committed there. If a write returns `Permission denied`, the cause is not read-only but the **origin (AWS) volume's UNIX permissions**: when the origin root is `root:root` `755`, a write from an ordinary user is refused. Set the owner of the origin volume to the UID/GID of the user who needs to write (see "Cross-cloud build and peering" below).

> **Note (export policy and LIFs of an ONTAP-mode SVM)**: In the 2026-12-17 measurement (one run), the default export policy of a Google Cloud NetApp Volumes SVM had 0 rules. To read over NFS, add a rule that allows the client address range to the export policy. The LIF for NAS is the one named `ilbnas`; mounting over NFS against the LIF named `san` stopped without a response.

```bash
# Write test (succeeds when the origin-side permissions allow it)
echo "FlexCache write test from GCP" > /mnt/gcnv_cache/demo-data/write-test.txt
cat /mnt/gcnv_cache/demo-data/write-test.txt
# On Permission denied, check the origin-side owner and permissions
```

---



## Step 6: Check that an Origin update reaches the Cache

```bash
# AWS side: add data from Lambda
aws lambda invoke \
  --function-name tc09-s3ap-writer \
  --payload '{"prefix": "demo-data/gcnv-test"}' \
  --cli-binary-format raw-in-base64-out \
  /tmp/gcnv-test.json --region "$AWS_REGION"

# GCE side: check that the data appears (the 60-second wait is a value chosen for this guide, not a measured one)
sleep 60
ls /mnt/gcnv_cache/demo-data/gcnv-test/
```

---



## Cleanup

```bash
# 1. GCE: NFS unmount
sudo umount /mnt/gcnv_cache

# 2. Delete Google Cloud NetApp Volumes volume
gcloud netapp volumes delete gcnv-cache-vol \
  --location "$GCP_REGION" --project "$GCP_PROJECT" --quiet

# 3. Delete Google Cloud NetApp Volumes Storage Pool
gcloud netapp storage-pools delete gcnv-demo-pool \
  --location "$GCP_REGION" --project "$GCP_PROJECT" --quiet

# 4. Delete the VPN (see Demo Guide 04)

# 5. AWS side: delete the Origin volume and S3 Access Points (see Demo Guide 01)
```

---



## Troubleshooting

| Symptom | Cause | Resolution |
|------|------|------|
| Google Cloud NetApp Volumes volume creation fails | Private Service Access is not set up | Check that `vpc-peerings connect` completed |
| The NFSv4.2 mount fails | The Google documentation says cache volumes do not support NFSv4.2 | Specify `-o vers=3` (the version used in this guide) |
| "Permission denied" (on write) | Origin (AWS) UNIX permissions do not match; not read-only | Align the origin root owner/mode with the writing user (see "Cross-cloud build and peering") |
| The Cache shows no data | A connection problem over the VPN | Check the VPN tunnel status and the intercluster ports |
| The data is still missing after waiting 60 seconds | The Cache volume may not be in the `PEERED` state | Check `cacheState` with `gcloud netapp volumes describe` and the volume status in the Google Cloud console |

---



## Cross-cloud build and peering (supplement)

> The basis of this section is the public Google Cloud, NetApp, and AWS documentation (read in full on 2026-11-04). It contains no real IDs, IPs, SVM names, or UIDs and GIDs. This repository has not reproduced this Google Cloud NetApp Volumes configuration on real systems.

When you connect AWS and Google Cloud over HA VPN to build FlexCache, check the following points in addition to the demo steps.

### Network and route propagation

- **Use GLOBAL dynamic routing on the Cloud Router.** Region-scoped routing does not learn routes from other regions' subnets toward the peer (AWS).
- **Enable custom-route exchange on the PSA peering.** Google Cloud NetApp Volumes lives on a Google/NetApp-managed backend reached through PSA. Enable the peering's `--export-custom-routes` / `--import-custom-routes` so the Cloud Router carries AWS-learned routes to the Google Cloud NetApp Volumes backend.
- **Advertise the Google Cloud NetApp Volumes intercluster range on the Cloud Router** so the AWS-side Origin can reach the Google Cloud NetApp Volumes intercluster IPs.

### MTU and fragmentation

- **HA VPN (IPsec) cannot carry jumbo frames.** The Google documentation gives the gateway MTU of Cloud VPN, including HA VPN, as 1460 bytes ([GCP: Cloud VPN MTU considerations](https://docs.cloud.google.com/network-connectivity/docs/vpn/concepts/mtu-considerations), read 2026-12-18). If the intercluster ports default to MTU 9000/9001, the IPsec overhead triggers IP fragmentation, which cuts throughput and can drop sessions.
- **Lower both sides' broadcast-domain MTU to a VPN-fitting value (around 1350–1400).** Probe with a fragmentation-forbidden (DF-bit) ping to find the largest size that passes without splitting; a plain ping lets the path fragment silently, so the problem goes unnoticed.

### ONTAP peering (Google Cloud NetApp Volumes ONTAP-mode constraints)

- **`cluster peer create` cannot run through the CLI proxy.** It is interactive, so the Google Cloud NetApp Volumes side uses the ONTAP REST API ([GCP: Manage ONTAP in ONTAP-mode](https://docs.cloud.google.com/netapp/volumes/docs/ontap/manage-ontap)). A third-party Qiita series shows a CLI-proxy example, while the Google documentation directs you to the REST API. Check the current documentation before relying on either.
- **For production, prefer an authenticated cluster peer.** While even one unauthenticated peer remains, you cannot set the peer-authentication policy back to required (next item). There are two ways to make the passphrase. With the AWS API, you decide the passphrase on the AWS side, store it in a Secrets Manager secret, store the same value in Google Secret Manager, and create the Google Cloud NetApp Volumes side with the REST API (confirmed once in a measurement in a separate repository). The `-generate-passphrase` option on the Google Cloud NetApp Volumes side was not used in that measurement, because its passphrase expires after 1 hour and the value is shown on screen.
- **Unauthenticated peering has a revert constraint.** With `-no-authentication true`, while any unauthenticated relationship remains you cannot return the cluster-wide policy to authenticated-required (`-is-unauthenticated-access-permitted false`) — an ONTAP property ([NetApp: cluster peer policy modify](https://docs.netapp.com/us-en/ontap-cli/cluster-peer-policy-modify.html)). If you run unauthenticated, bound it with HA VPN encryption and a security-group source restriction. For teardown, I expect the order to be deleting the peer first and then reverting the policy; that order is derived from the conditions under which ONTAP refuses the change, and it has not been run.

### Writes and origin permissions

- **A write follows the origin (AWS) UNIX permissions.** If the origin volume root stays `root:root` `755`, a write from an ordinary user on the GCP side returns `Permission denied`. Set the owner of the origin volume to the UID/GID of the user who needs to write. `777` is a temporary value for narrowing down the cause. For a durable setting, one option is to set the owner to the writing user and return to `755`, but a write in that state has not been checked.

Source (third-party article): a three-part Qiita series, in Japanese, on building HA VPN, peering, and FlexCache for Google Cloud NetApp Volumes ONTAP mode. The claims in this section are confirmed against the public documentation above (2026-11-04).

## References

- [GCP Docs: NetApp Volumes](https://cloud.google.com/netapp/volumes/docs)
- [GCP Docs: Manage ONTAP in ONTAP-mode](https://docs.cloud.google.com/netapp/volumes/docs/ontap/manage-ontap)
- [GCP Docs: FlexCache overview (ONTAP-mode)](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/overview)
- [GCP Docs: HA VPN](https://cloud.google.com/network-connectivity/docs/vpn/concepts/overview)
- [NetApp Docs: FlexCache](https://docs.netapp.com/us-en/ontap/flexcache/index.html)
- [NetApp Docs: cluster peer policy modify](https://docs.netapp.com/us-en/ontap-cli/cluster-peer-policy-modify.html)
- [Demo Guide 04: FlexCache CVO on GCP](../en/demo-guide-04-flexcache-cvo-gcp.md)
- [Demo Guide 01: FlexCache in the same Region](../en/demo-guide-01-flexcache-same-region.md)
