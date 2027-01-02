#!/usr/bin/env python3
"""Build the architecture diagrams of this repository from declarative specs.

Compliance (official icons at native size, service-name labels, single-colour Open
Arrow edges, numbered notes) is enforced by scripts/diagram_builder.py; a spec only
describes content and grid placement. The Japanese diagram is the source; the English
variant is generated from the same spec with the EN dictionary below.

Usage (from the repo root; the icon package stays outside the repository):
    python3 scripts/build-diagrams.py --icon-root <dir with the AWS Asset Package>
    bash scripts/export-diagrams.sh
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from diagram_builder import (  # noqa: E402
    BOX,
    RESOURCE,
    Diagram,
    Edge,
    Grid,
    Group,
    IconResolver,
    Node,
    translate_diagram,
    write,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "docs" / "diagrams"

FSXN = "Arch_Amazon-FSx-for-NetApp-ONTAP_64.svg"
ATHENA = "Arch_Amazon-Athena_64.svg"
GLUE = "Arch_AWS-Glue_64.svg"
LAMBDA = "Arch_AWS-Lambda_64.svg"
S3AP = "Res_Amazon-Simple-Storage-Service_General-Access-Points_48.svg"
S3TABLES = "Res_Amazon-Simple-Storage-Service_S3-Tables_48.svg"
CLIENT = "Res_Client_48_Light.svg"
DATASYNC = "Arch_AWS-DataSync_64.svg"
BUCKET = "Res_Amazon-Simple-Storage-Service_Bucket_48.svg"
TEMPCRED = "Res_AWS-Identity-Access-Management_Temporary-Security-Credential_48.svg"

NOTES = [
    ("プレビュー中の機能", "Athena の DuckDB エンジン。GA は 2027 年予定"),
    ("エンジンが読めない形式", "Delta Lake、Hudi、ORC は対象外"),
    ("リネージの取得元", "Athena は Glue の対応一覧にない"),
]


def duckdb_routes() -> Diagram:
    """The routes from DuckDB-based tools to data on FSx for ONTAP, as measured 2026-12-24.

    Every edge runs right or down. The user environment sits on the left, outside the
    cloud frame, and reaches the access point, Athena and S3 Tables from there.
    """
    return Diagram(
        id="duckdb-routes-reinvent-2026",
        name="DuckDB routes",
        title="FSx for ONTAP S3 Access Points と DuckDB の連携経路",
        grid=Grid(col_pitch=345, row_pitch=190, box_w=250),
        nodes=[
            Node("local", "ユーザー環境<br>(DuckDB 2.0.1 / boto3)", 0, 0, RESOURCE, icon=CLIENT),
            Node("fsxn", "Amazon FSx for<br>NetApp ONTAP", 1, 1, icon=FSXN),
            Node("s3ap", "Amazon S3<br>Access Points", 2, 1, RESOURCE, icon=S3AP),
            Node("athena", "Amazon Athena<br>(DuckDB エンジン / プレビュー)", 3, 1, icon=ATHENA),
            Node("glue", "AWS Glue Data Catalog<br>(テーブル / リネージ)", 4, 2, icon=GLUE),
            Node("lambda", "AWS Lambda<br>(DuckDB 2.0.1 / VPC 外)", 3, 3, icon=LAMBDA),
            Node("s3tables", "Amazon S3 Tables<br>(PutRows)", 4, 0, RESOURCE, icon=S3TABLES),
        ],
        edges=[
            Edge("fsxn", "s3ap"),
            Edge("local", "s3ap", "httpfs<br>(S3 API)", exit=(1, 0.5), entry=(0.5, 0), at=0.3),
            Edge("local", "athena", "Athena 拡張<br>ATHENA_QUERY()", exit=(1, 0.5), entry=(0.5, 0), at=0.55),
            Edge("local", "s3tables", "PutRows", exit=(1, 0.5), entry=(0, 0.5), at=0.8),
            Edge("s3ap", "athena", "S3 API"),
            Edge("athena", "glue", "テーブル定義", exit=(1, 0.5), entry=(0.5, 0), at=0.3),
            Edge("s3ap", "lambda", "S3 API", exit=(1, 0.5), entry=(0, 0.5), at=0.5),
        ],
        groups=[Group("aws_cloud", "AWS Cloud", (1, 4), (0, 3))],
        notes=NOTES,
    )


def databricks_overview() -> Diagram:
    """Overview of the Databricks re-measurement of 2027-01-02: the direct path that
    Unity Catalog registers but cannot read, and the copy to a general purpose bucket
    that it reads. Used as the cover of the article."""
    return Diagram(
        id="databricks-revalidation-overview",
        name="Databricks revalidation overview",
        title="Databricks から FSx for ONTAP のデータを使う 2 つの経路（2027-01-02）",
        grid=Grid(col_pitch=330, row_pitch=200, box_w=270),
        nodes=[
            Node("fsxn", "Amazon FSx for<br>NetApp ONTAP", 0, 0, icon=FSXN),
            Node("s3ap", "Amazon S3<br>Access Points", 1, 0, RESOURCE, icon=S3AP),
            Node("datasync", "AWS DataSync", 1, 1, icon=DATASYNC),
            Node("bucket", "Amazon S3<br>(汎用バケット)", 2, 1, RESOURCE, icon=BUCKET),
            Node("dbx", "Databricks<br>(Unity Catalog)", 3, 1, BOX),
        ],
        edges=[
            Edge("fsxn", "s3ap"),
            Edge("s3ap", "dbx", "読み取りは拒否", exit=(1, 0.5), entry=(0.5, 0), at=0.3),
            Edge("fsxn", "datasync", "コピー（未測定）", exit=(0.5, 1), entry=(0, 0.5), at=0.6),
            Edge("datasync", "bucket"),
            Edge("bucket", "dbx", "読み取り成功"),
        ],
        groups=[Group("aws_cloud", "AWS Cloud", (0, 2), (0, 1))],
        notes=[
            ("S3 API による直接の読み取り", "Unity Catalog の外部ロケーションと外部ボリュームは作成できたが、試した 4 つの読み取りは拒否"),
            ("汎用バケットへのコピー", "AWS のドキュメントは DataSync と、同一リージョンのサーバーサイドコピーを記載。この測定では DataSync を測っていない。Access Points から汎用バケットへのコピーは今回は未実施（以前の記録あり）"),
        ],
    )


def databricks_denial() -> Diagram:
    """Where the Unity Catalog read is denied: the temporary credential it issues
    carries a session policy written for a bucket ARN. Three storage targets, one
    credential path."""
    return Diagram(
        id="databricks-uc-session-policy",
        name="Unity Catalog session policy",
        title="Unity Catalog が発行する一時資格情報と読み取りの結果（2027-01-02）",
        grid=Grid(col_pitch=330, row_pitch=190, box_w=270),
        nodes=[
            Node("dbx", "Databricks<br>(Unity Catalog / us-west-2)", 0, 0, BOX),
            Node("cred", "AWS STS の一時資格情報<br>(セッションポリシー付き)", 1, 0, RESOURCE, icon=TEMPCRED),
            Node("fsxap", "Amazon S3 Access Points<br>(FSx for ONTAP のボリューム)", 2, 0, RESOURCE, icon=S3AP),
            Node("fsxn", "Amazon FSx for<br>NetApp ONTAP", 3, 0, icon=FSXN),
            Node("stdap", "Amazon S3 Access Points<br>(汎用バケット)", 2, 1, RESOURCE, icon=S3AP),
            Node("bucket", "Amazon S3<br>(汎用バケット)", 2, 2, RESOURCE, icon=BUCKET),
        ],
        edges=[
            Edge("dbx", "cred", "AssumeRole"),
            Edge("cred", "fsxap", "拒否"),
            Edge("fsxap", "fsxn"),
            Edge("cred", "stdap", "拒否", exit=(0.5, 1), entry=(0, 0.5), at=0.55, dy=-14),
            Edge("cred", "bucket", "成功", exit=(0.5, 1), entry=(0, 0.5), at=0.7, dy=-14),
        ],
        groups=[Group("aws_cloud", "AWS Cloud", (1, 3), (0, 2))],
        notes=[
            ("セッションポリシーの形式", "CloudTrail の AssumeRole の記録で、リソースはバケット形式の ARN（別名をバケット名として書いた形）"),
            ("拒否のエラーが示す ARN", "FSx for ONTAP では Access Point の ARN、汎用バケットの Access Point では元のバケットの ARN"),
            ("同じ権限のロールでの対照", "手で付けたセッションポリシーで、FSx for ONTAP は Access Point の ARN、汎用バケットの Access Point は 2 つの ARN の両方で読めた"),
        ],
    )


def databricks_staging() -> Diagram:
    """The supported route measured on 2027-01-02: copy to a general purpose bucket,
    then read it through an external volume from the AI functions and Genie."""
    return Diagram(
        id="databricks-standard-s3-staging",
        name="Staging to a general purpose bucket",
        title="汎用バケットへコピーして Unity Catalog から使う経路（2027-01-02）",
        grid=Grid(col_pitch=340, row_pitch=200, box_w=290),
        nodes=[
            Node("fsxn", "Amazon FSx for<br>NetApp ONTAP", 0, 0, icon=FSXN),
            Node("datasync", "AWS DataSync", 1, 0, icon=DATASYNC),
            Node("s3ap", "Amazon S3<br>Access Points", 0, 1, RESOURCE, icon=S3AP),
            Node("bucket", "Amazon S3<br>(汎用バケット)", 2, 1, RESOURCE, icon=BUCKET),
            Node("dbx", "Databricks<br>(AI 関数 / Genie)", 3, 1, BOX, w=330, h=72),
        ],
        edges=[
            Edge("fsxn", "datasync"),
            Edge("datasync", "bucket", "コピー（未測定）", exit=(1, 0.5), entry=(0.5, 0), at=0.4),
            Edge("fsxn", "s3ap"),
            Edge("s3ap", "bucket", "CopyObject（今回は未実施）", at=0.5),
            Edge("bucket", "dbx", "読み取り"),
        ],
        groups=[Group("aws_cloud", "AWS Cloud", (0, 2), (0, 1))],
        notes=[
            ("コピーの方法", "DataSync と CopyObject はどちらも AWS のドキュメントに記載。この再測定では CopyObject を実行していない。以前の記録では 2026-12-08 まで成功、2026-12-21 以降は 403"),
            ("データの置き場所", "Databricks が読むのはコピー。元のファイルは FSx for ONTAP に残る"),
        ],
    )


def s3ap_copy_directions() -> Diagram:
    """Server-side copy between a general purpose bucket and an access point, by
    direction. Both rows have the same shape (FSx for ONTAP, access point, bucket) so
    the data source is visible in each direction."""
    return Diagram(
        id="s3ap-copy-directions",
        name="Server-side copy directions",
        title="汎用バケットと Access Points のサーバーサイドコピー（向きごとの扱い）",
        grid=Grid(col_pitch=360, row_pitch=200, box_w=290),
        nodes=[
            Node("fsx_a", "Amazon FSx for<br>NetApp ONTAP", 0, 0, icon=FSXN),
            Node("ap_a", "Amazon S3<br>Access Points", 1, 0, RESOURCE, icon=S3AP),
            Node("bucket_a", "Amazon S3<br>(汎用バケット)", 2, 0, RESOURCE, icon=BUCKET),
            Node("bucket_b", "Amazon S3<br>(汎用バケット)", 0, 1, RESOURCE, icon=BUCKET),
            Node("ap_b", "Amazon S3<br>Access Points", 1, 1, RESOURCE, icon=S3AP),
            Node("fsx_b", "Amazon FSx for<br>NetApp ONTAP", 2, 1, icon=FSXN),
        ],
        edges=[
            Edge("fsx_a", "ap_a"),
            Edge("ap_a", "bucket_a", "CopyObject: 今回は未実施"),
            Edge("bucket_b", "ap_b", "CopyObject: 成功（2027-01-02）"),
            Edge("ap_b", "fsx_b"),
        ],
        groups=[Group("aws_cloud", "AWS Cloud", (0, 2), (0, 1))],
        notes=[
            ("上段: ボリュームから汎用バケット", "今回は実施していない向き。以前の記録では 2026-12-08 まで成功、2026-12-21 以降は 403"),
            ("下段: 汎用バケットからボリューム", "検証した向き。2027-01-02、ap-northeast-1 で CopyObject が成功"),
        ],
    )


def databricks_iceberg() -> Diagram:
    """Reading the Managed Iceberg table that Snowflake wrote to a general purpose
    bucket: the data file is readable, the table is not, through the Glue federation."""
    return Diagram(
        id="databricks-iceberg-glue",
        name="Iceberg through Glue federation",
        title="Snowflake が書いた Iceberg テーブルを Databricks から読む（2027-01-02）",
        grid=Grid(col_pitch=340, row_pitch=200, box_w=280),
        nodes=[
            Node("sf", "Snowflake<br>(Managed Iceberg テーブル)", 0, 0, BOX),
            Node("bucket", "Amazon S3<br>(汎用バケット)", 1, 0, RESOURCE, icon=BUCKET),
            Node("glue", "AWS Glue Data Catalog<br>(テーブルの登録)", 1, 1, icon=GLUE),
            Node("dbx", "Databricks<br>(外部カタログ / SQL Warehouse)", 2, 1, BOX),
        ],
        edges=[
            Edge("sf", "bucket", "データと<br>メタデータ", at=0.3, dy=-6),
            Edge("bucket", "dbx", "Parquet の読み取り: 成功", exit=(1, 0.5), entry=(0.5, 0), at=0.3),
            Edge("glue", "dbx", "失敗", at=0.4),
        ],
        groups=[Group("aws_cloud", "AWS Cloud", (1, 1), (0, 1))],
        notes=[
            ("テーブルとしての読み取り", "外部カタログの SELECT、USING ICEBERG LOCATION、format(\"iceberg\") の 3 経路で失敗。Glue のテーブルは手作業で登録し、4 通りの定義を試した"),
            ("公式の記載", "Databricks は Glue 経由の Iceberg の読み取りを文書化している"),
        ],
    )


EN = {
    "FSx for ONTAP S3 Access Points と DuckDB の連携経路": "Routes from DuckDB to FSx for ONTAP through S3 Access Points",
    "ユーザー環境<br>(DuckDB 2.0.1 / boto3)": "User environment<br>(DuckDB 2.0.1 / boto3)",
    "Amazon FSx for<br>NetApp ONTAP": "Amazon FSx for<br>NetApp ONTAP",
    "Amazon S3<br>Access Points": "Amazon S3<br>Access Points",
    "Amazon Athena<br>(DuckDB エンジン / プレビュー)": "Amazon Athena<br>(DuckDB engine / Preview)",
    "AWS Glue Data Catalog<br>(テーブル / リネージ)": "AWS Glue Data Catalog<br>(tables / lineage)",
    "AWS Lambda<br>(DuckDB 2.0.1 / VPC 外)": "AWS Lambda<br>(DuckDB 2.0.1 / outside VPC)",
    "Amazon S3 Tables<br>(PutRows)": "Amazon S3 Tables<br>(PutRows)",
    "httpfs<br>(S3 API)": "httpfs<br>(S3 API)",
    "Athena 拡張<br>ATHENA_QUERY()": "Athena extension<br>ATHENA_QUERY()",
    "S3 API": "S3 API",
    "テーブル定義": "Table definitions",
    "PutRows": "PutRows",
    "AWS Cloud": "AWS Cloud",
    "プレビュー中の機能": "Feature in Preview",
    "Athena の DuckDB エンジン。GA は 2027 年予定": "The Athena DuckDB engine. GA is planned for 2027",
    "エンジンが読めない形式": "Formats the engine cannot read",
    "Delta Lake、Hudi、ORC は対象外": "Delta Lake, Hudi and ORC are out of scope",
    "リネージの取得元": "Where lineage comes from",
    "Athena は Glue の対応一覧にない": "Athena is not in the Glue support list",
    "Databricks から FSx for ONTAP のデータを使う 2 つの経路（2027-01-02）": "Two routes from Databricks to data on FSx for ONTAP (2027-01-02)",
    "Amazon S3<br>(汎用バケット)": "Amazon S3<br>(general purpose bucket)",
    "Databricks<br>(Unity Catalog)": "Databricks<br>(Unity Catalog)",
    "AWS DataSync": "AWS DataSync",
    "読み取りは拒否": "Reads denied",
    "コピー（未測定）": "Copy (not measured)",
    "読み取り成功": "Reads succeed",
    "S3 API による直接の読み取り": "Direct reads over the S3 API",
    "Unity Catalog の外部ロケーションと外部ボリュームは作成できたが、試した 4 つの読み取りは拒否": "The Unity Catalog external location and external volume were created; the four reads tried were denied",
    "汎用バケットへのコピー": "Copy to a general purpose bucket",
    "AWS のドキュメントは DataSync と、同一リージョンのサーバーサイドコピーを記載。この測定では DataSync を測っていない。Access Points から汎用バケットへのコピーは今回は未実施（以前の記録あり）": "AWS documents DataSync and same-Region server-side copy. DataSync was not measured here. Copy from access points to a bucket was not run this time (an earlier record exists)",
    "Unity Catalog が発行する一時資格情報と読み取りの結果（2027-01-02）": "The temporary credential Unity Catalog issues, and what it can read (2027-01-02)",
    "Databricks<br>(Unity Catalog / us-west-2)": "Databricks<br>(Unity Catalog / us-west-2)",
    "AWS STS の一時資格情報<br>(セッションポリシー付き)": "AWS STS temporary credential<br>(with a session policy)",
    "Amazon S3 Access Points<br>(FSx for ONTAP のボリューム)": "Amazon S3 Access Points<br>(FSx for ONTAP volume)",
    "Amazon S3 Access Points<br>(汎用バケット)": "Amazon S3 Access Points<br>(general purpose bucket)",
    "AssumeRole": "AssumeRole",
    "拒否": "Denied",
    "成功": "Succeeds",
    "セッションポリシーの形式": "Form of the session policy",
    "CloudTrail の AssumeRole の記録で、リソースはバケット形式の ARN（別名をバケット名として書いた形）": "In the CloudTrail AssumeRole record, the resource is a bucket-form ARN (the alias written as a bucket name)",
    "拒否のエラーが示す ARN": "The ARN the denial names",
    "FSx for ONTAP では Access Point の ARN、汎用バケットの Access Point では元のバケットの ARN": "The access point ARN for FSx for ONTAP; the underlying bucket ARN for the general purpose bucket access point",
    "同じ権限のロールでの対照": "Control with a role of the same permissions",
    "手で付けたセッションポリシーで、FSx for ONTAP は Access Point の ARN、汎用バケットの Access Point は 2 つの ARN の両方で読めた": "With hand-applied session policies, FSx for ONTAP was readable with the access point ARN, and the general purpose bucket access point with both ARNs",
    "汎用バケットへコピーして Unity Catalog から使う経路（2027-01-02）": "Copying to a general purpose bucket and reading it through Unity Catalog (2027-01-02)",
    "Databricks<br>(AI 関数 / Genie)": "Databricks<br>(AI functions / Genie)",
    "CopyObject（今回は未実施）": "CopyObject (not run this time)",
    "読み取り": "Read",
    "コピーの方法": "How the copy is made",
    "DataSync と CopyObject はどちらも AWS のドキュメントに記載。この再測定では CopyObject を実行していない。以前の記録では 2026-12-08 まで成功、2026-12-21 以降は 403": "AWS documents both DataSync and CopyObject. CopyObject was not run in this re-measurement. An earlier record shows success up to 2026-12-08 and 403 from 2026-12-21",
    "データの置き場所": "Where the data sits",
    "Databricks が読むのはコピー。元のファイルは FSx for ONTAP に残る": "Databricks reads the copy. The original files stay on FSx for ONTAP",
    "Snowflake が書いた Iceberg テーブルを Databricks から読む（2027-01-02）": "Reading an Iceberg table written by Snowflake from Databricks (2027-01-02)",
    "Snowflake<br>(Managed Iceberg テーブル)": "Snowflake<br>(Managed Iceberg table)",
    "AWS Glue Data Catalog<br>(テーブルの登録)": "AWS Glue Data Catalog<br>(table registration)",
    "Databricks<br>(外部カタログ / SQL Warehouse)": "Databricks<br>(foreign catalog / SQL warehouse)",
    "データと<br>メタデータ": "Data and<br>metadata",
    "Parquet の読み取り: 成功": "Parquet file read: succeeds",
    "失敗": "Fails",
    "テーブルとしての読み取り": "Reading it as a table",
    "外部カタログの SELECT、USING ICEBERG LOCATION、format(\"iceberg\") の 3 経路で失敗。Glue のテーブルは手作業で登録し、4 通りの定義を試した": "Failed on three paths: SELECT through the foreign catalog, USING ICEBERG LOCATION and format(\"iceberg\"). The Glue table was registered by hand; four definitions were tried",
    "公式の記載": "What is documented",
    "Databricks は Glue 経由の Iceberg の読み取りを文書化している": "Databricks documents reading Iceberg through Glue",
    "汎用バケットと Access Points のサーバーサイドコピー（向きごとの扱い）": "Server-side copy between a general purpose bucket and access points, by direction",
    "CopyObject: 成功（2027-01-02）": "CopyObject: succeeded",
    "CopyObject: 今回は未実施": "CopyObject: not run this time",
    "上段: ボリュームから汎用バケット": "Top row: volume to general purpose bucket",
    "今回は実施していない向き。以前の記録では 2026-12-08 まで成功、2026-12-21 以降は 403": "Direction not run this time. An earlier record shows success up to 2026-12-08 and 403 from 2026-12-21",
    "下段: 汎用バケットからボリューム": "Bottom row: general purpose bucket to volume",
    "検証した向き。2027-01-02、ap-northeast-1 で CopyObject が成功": "Direction verified. CopyObject succeeded in ap-northeast-1 on 2027-01-02",
}

DIAGRAMS = [duckdb_routes, databricks_overview, databricks_denial, databricks_staging, databricks_iceberg, s3ap_copy_directions]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--icon-root", required=True)
    args = ap.parse_args()
    root = Path(args.icon_root)
    if not root.is_dir():
        print(f"ERROR: --icon-root not a directory: {root}", file=sys.stderr)
        return 1
    icons = IconResolver(root)
    failed = False
    for factory in DIAGRAMS:
        d = factory()
        try:
            variants = [d, translate_diagram(d, EN)]
        except ValueError as exc:
            print(f"  {d.id}: FAILED -> {exc}", file=sys.stderr)
            failed = True
            continue
        for variant in variants:
            try:
                path = write(variant, icons, OUT_DIR)
                print(f"  {path.name}: {len(variant.nodes)} nodes, {len(variant.edges)} edges, XML OK")
            except Exception as exc:  # noqa: BLE001
                print(f"  {variant.id}: FAILED -> {exc}", file=sys.stderr)
                failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
