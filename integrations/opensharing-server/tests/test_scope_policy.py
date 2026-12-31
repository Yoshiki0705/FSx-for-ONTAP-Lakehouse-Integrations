"""Scope of vended credentials: the prefix must end at a slash (VOLUMES.md).

Pure unit tests. No AWS calls and no config file are needed.
"""
import json
from fnmatch import fnmatchcase

import pytest

from src.credentials import _build_scope_policy, _parse_s3_location

AP_ALIAS = "example-ap-abc123-ext-s3alias"
BUCKET = "example-bucket"


@pytest.mark.parametrize(
    ("location", "expected_prefix"),
    [
        (f"s3://{AP_ALIAS}/vol1", "vol1/"),
        (f"s3://{AP_ALIAS}/vol1/", "vol1/"),
        (f"s3://{AP_ALIAS}/quality/lineA/images", "quality/lineA/images/"),
        (f"s3://{AP_ALIAS}/", ""),
        (f"s3://{AP_ALIAS}", ""),
    ],
)
def test_prefix_ends_at_slash(location, expected_prefix):
    assert _parse_s3_location(location) == (AP_ALIAS, expected_prefix)


def _statements(policy_json: str) -> dict[str, dict]:
    return {s["Sid"]: s for s in json.loads(policy_json)["Statement"]}


def _object_resource_allows(statement: dict, key: str) -> bool:
    """True if the statement's object ARN pattern matches the key (IAM `*` behaves like fnmatch `*`)."""
    resource = statement["Resource"]
    _, _, pattern = resource.partition("/object/") if "/object/" in resource else resource.partition(f"{BUCKET}/")
    return fnmatchcase(key, pattern)


def _list_allows(statement: dict, list_prefix: str) -> bool:
    patterns = statement["Condition"]["StringLike"]["s3:prefix"]
    return any(fnmatchcase(list_prefix, p) for p in patterns)


@pytest.mark.parametrize("bucket", [AP_ALIAS, BUCKET])
def test_vol1_credentials_do_not_reach_vol10(bucket):
    _, prefix = _parse_s3_location(f"s3://{bucket}/vol1")  # registry entry without a trailing slash
    statements = _statements(_build_scope_policy(bucket, prefix, "ap-northeast-1", "111122223333"))
    get_object, list_bucket = statements["AllowGetObjectPrefix"], statements["AllowListPrefix"]

    assert _object_resource_allows(get_object, "vol1/a.parquet")
    assert not _object_resource_allows(get_object, "vol10/a.parquet")
    assert _list_allows(list_bucket, "vol1/")
    assert not _list_allows(list_bucket, "vol10/")


@pytest.mark.parametrize("bucket", [AP_ALIAS, BUCKET])
def test_scope_is_read_and_list_only(bucket):
    _, prefix = _parse_s3_location(f"s3://{bucket}/vol1/")
    policy = json.loads(_build_scope_policy(bucket, prefix, "ap-northeast-1", "111122223333"))
    actions = {a for s in policy["Statement"] for a in (s["Action"] if isinstance(s["Action"], list) else [s["Action"]])}
    assert actions <= {"s3:GetObject", "s3:GetObjectVersion", "s3:ListBucket"}
