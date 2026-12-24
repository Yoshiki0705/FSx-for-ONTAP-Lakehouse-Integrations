# AWS primary sources to read first

> Read this before writing a specification, limit or performance figure for Amazon FSx for NetApp ONTAP, or before reporting a condition as "unconfirmed" or "not documented". `AGENTS.md` remains authoritative on any disagreement.

Read the two pages below in full. Do not rely on Hub notes or past records and then report a condition as unconfirmed without opening the primary source.

| Page | Why read it |
|---|---|
| [Quotas](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/limits.html) | Upper limits on the number of file systems, volumes, snapshots, SVMs and S3 Access Points. The limits that change only when S3 Access Points are used sit in sub-items under the "Maximum number of volumes" row of the table. |
| [Performance](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/performance.html) | Baseline and burst network and disk figures for each throughput capacity, and the differences by generation and Region. A reference ceiling to compare measured results against. |

## Steps

1. Read both pages in full. Do not use a search excerpt as the basis.
2. If the `.html` fetch returns an almost empty body, fetch the same URL with `.md` at the end. On 2026-12-25, `performance.html` returned 108 bytes and the `.md` returned about 28 KB.
3. Record the date you read the pages in the environment section or body of the document you are writing.
4. When asked about a condition, check the wording of the matching row on the page before answering. Table rows contain sub-items of the form "When using ...", so do not stop reading partway through a row.
5. If a condition is not written on the page, write "not stated on the page" with the date you read it.
6. Check specification claims and measured results against the AWS User Guide, API Reference, AWS Blog and What's New.

## What was missed

On 2026-12-25, the condition under which using S3 Access Points lowers the volume-count limit was reported as "unconfirmed", based only on a Hub constraint note. The "Maximum number of volumes" row of the [Quotas](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/limits.html) page states the values for when S3 Access Points are used: 491 for 1 HA pair, 975 for 2 HA pairs, and 903 for 12 HA pairs. The cause was that the Quotas page had not been opened.
