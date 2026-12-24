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
}

DIAGRAMS = [duckdb_routes]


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
