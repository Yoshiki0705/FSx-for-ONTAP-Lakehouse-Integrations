🌐 **English** | [日本語](../ja/governance-and-readiness-notes.md)

# Databricks Governance and AI Readiness Notes for FSx for ONTAP S3 Access Points

This page keeps the governance, ML-boundary and readiness material that was moved out of the article [Databricks and FSx for ONTAP S3 Access Points](https://dev.to/aws-builders/databricks-and-fsx-for-ontap-s3-access-points-a-layer-by-layer-validation-of-observed-boundaries-p4d) when it was shortened. It is design guidance for a Databricks proof of concept (PoC) that reads Amazon FSx for NetApp ONTAP data through S3 Access Points. It is not a legal, compliance or regulatory judgment, and the checklists are prompts for your own review, not a certification.

Where a statement rests on a measurement, the row names the source. The measurements were taken in the environment described in [`verification-pack/databricks/`](../../../../verification-pack/databricks/) (Databricks on AWS, DBR 17.3 LTS, Tokyo region, 2026-05 to 2026-08). Nothing here was re-measured when the page was written (2026-12-23).

## Governance by Access Path

| Access path | What Unity Catalog governs | State in the validation | Source |
|---|---|---|---|
| External Location on an access point alias | Privileges, lineage, tags, masks (if reads worked) | Registration succeeds, reads are denied by the down-scoped session policy | [BLK-001](../../../../docs/en/blocker-tracker.md), [`access-point-field-test-result.json`](../../../../verification-pack/databricks/uc-external-location/access-point-field-test-result.json) |
| Instance Profile + boto3 on the driver | Not governed by Unity Catalog; access is limited by the IAM role and the access point | File read works on the driver node | [Analytics & AI Demo Guide](ai-demo-guide.md) (Current Status Summary) |
| Instance Profile + boto3 at executor scale | Same as above | Not verified. The managed-VPC attempt timed out, and a customer-managed-VPC run was not performed | [`executor-scale-managed-vpc-result.json`](../../../../verification-pack/databricks/instance-profile-boto3/executor-scale-managed-vpc-result.json) |
| Kernel NFS mount from a notebook `%sh` cell | Filesystem level, outside Unity Catalog | `mount` returned `access denied by server` although `tmpfs` mounted. Init-script and user-space-client mounts were not tried | The article above (Approaches 2 and 3) |

AWS-side audit events, such as CloudTrail data events where enabled, can show S3 API calls made with the instance profile. They do not replace Unity Catalog lineage, table-level privileges or the other Databricks governance controls.

Other read paths (Athena, Glue, EMR Serverless, Amazon Bedrock Knowledge Bases) are governed by AWS IAM, the access point and each service's own roles. See [Engine Selection Guide](../../../../docs/en/engine-selection-guide.md) for how they compare.

## ML Boundary When Unity Catalog Is Bypassed

Reading objects with boto3 does not by itself put the downstream ML workflow under governance. If data read through the Instance Profile path feeds ML or GenAI work:

- Register derived datasets in governed storage, for example a Unity Catalog managed location.
- Track experiments with [MLflow](https://docs.databricks.com/en/mlflow/index.html).
- Register models in [Unity Catalog](https://docs.databricks.com/aws/en/catalog-explorer/explore-models) where applicable. Unity Catalog documents model access control, auditing and lineage there, so the model lifecycle can be governed even when the raw read path is not.
- Record the source access path (access point alias, prefix, timestamp).
- Record whether training-data lineage is captured in Databricks or kept outside it.
- Use compute whose access mode is compatible with Unity Catalog governance.

## AI and RAG Data Readiness Checklist

Questions to answer before pointing an AI, RAG or GenAI pipeline at data on FSx for ONTAP:

- [ ] Are documents classified by sensitivity?
- [ ] Are file-level permissions kept, or re-modeled for the pipeline?
- [ ] Is metadata available for filtering and retrieval (file type, date, owner)?
- [ ] Is the freshness requirement defined (real time, daily, weekly)?
- [ ] Is read-only access enough, or does the pipeline write back?
- [ ] Does generated output need human review before downstream use?
- [ ] Must retrieval be permission-aware (each user sees only the documents they may read)?

If retrieval must be permission-aware, choose one of these before building:

- Enforce at the source: one access point per user or group, each with a scoped file system user.
- Re-model permissions: extract file-level ACLs into a searchable metadata store and filter at query time.
- Filter after retrieval by the authenticated user's group claims.
- Stop until the authorization model is approved by its owner.

Approval items worth writing down for a PoC that uses a non-Unity-Catalog path: the allowed prefix, the allowed operations, the logging requirement, the expiry date, where the approval record is kept, who is the incident contact, and the date the approval is reviewed again.

## ONTAP Hardening Checklist for Production

The verification was a test setup, not a hardened one: the access point's file system user was `root` in the recorded executor-scale run. Before a production use, review:

- [ ] Restrict the export policy client range to the analytics subnets.
- [ ] Avoid `rw=any` and `superuser=any`; set explicit security flavors.
- [ ] Map the access point's file system user to a least-privilege NAS user, not root (UID 0).
- [ ] Check NFS and SMB ACL behavior while the access point is active.
- [ ] Check S3 API access against file-level permissions.
- [ ] Capture ONTAP audit evidence where required ([ONTAP FPolicy](https://docs.netapp.com/us-en/ontap/nas-audit/index.html)).
- [ ] Document the junction path and volume scope.
- [ ] Separate analytics volumes from production NFS and SMB volumes if throughput contention is a concern.

## Discovery Questions for a Databricks PoC

1. Are the target files on NFS, SMB, or both?
2. Is the workload read-only analytics, unstructured object processing, or Delta writes?
3. Is Unity Catalog lineage mandatory?
4. Is the dataset regulated (for example PHI, PII, financial)?
5. Can the PoC run with a dedicated instance profile and a limited prefix?
6. What concurrency and data size are required?
7. Is executor-scale Spark processing required, or is driver-only enough?
8. What rollback is acceptable if an impact on FSx for ONTAP throughput is observed?
9. Who approves access paths that bypass Unity Catalog?
10. What evidence does the security review require?

For a vendor-neutral first-meeting list, see [Discovery Questions](../../../../poc-templates/templates/discovery-questions.md).
