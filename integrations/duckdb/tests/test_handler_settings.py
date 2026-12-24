"""Unit tests for the settings that handler.py derives from the function memory and Region.

These tests do not call AWS. They need the duckdb package and are skipped without it.
"""

import os
import sys

import pytest

duckdb = pytest.importorskip("duckdb")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lambda"))

import handler  # noqa: E402


@pytest.mark.parametrize(
    "memory_mb, threads",
    [(128, 1), (512, 1), (1024, 1), (1769, 1), (1770, 2), (3008, 2), (4096, 3), (10240, 6)],
)
def test_default_threads_follow_memory(memory_mb, threads):
    assert handler._default_threads(memory_mb) == threads


def test_threads_never_exceed_six():
    assert handler._default_threads(10240) <= 6


@pytest.mark.parametrize("memory_mb, limit_mb", [(1024, 614), (3008, 1804), (10240, 6144)])
def test_default_memory_limit_is_sixty_percent(memory_mb, limit_mb):
    assert handler._default_memory_limit_mb(memory_mb) == limit_mb


def test_env_overrides_win(monkeypatch):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_MEMORY_SIZE", "1024")
    monkeypatch.setenv("DUCKDB_THREADS", "3")
    monkeypatch.setenv("DUCKDB_MEMORY_LIMIT", "2GB")
    assert handler._threads() == 3
    assert handler._memory_limit() == "2GB"


def test_empty_env_override_means_derived(monkeypatch):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_MEMORY_SIZE", "3008")
    monkeypatch.setenv("DUCKDB_THREADS", "")
    monkeypatch.setenv("DUCKDB_MEMORY_LIMIT", "")
    assert handler._threads() == 2
    assert handler._memory_limit() == "1804MB"


def test_region_comes_from_environment(monkeypatch):
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    assert handler._region() == "eu-west-1"


def test_region_missing_is_an_error(monkeypatch):
    for name in ("AWS_REGION", "AWS_DEFAULT_REGION", "AWS_REGION_NAME"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError):
        handler._region()


def test_secret_uses_credential_chain_without_keys(monkeypatch):
    """The CREATE SECRET text must name the Region endpoint and must not carry any key."""
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test-key-id-not-a-real-key")
    statements = []

    class Recorder:
        def execute(self, sql):
            statements.append(sql)

    handler._create_secret(Recorder())
    sql = statements[0]
    assert "PROVIDER credential_chain" in sql
    assert "s3.eu-west-1.amazonaws.com" in sql
    assert "test-key-id-not-a-real-key" not in sql


def _fake_extension_dir(tmp_path, conn, names):
    version = conn.execute("SELECT version()").fetchone()[0]
    platform = conn.execute("PRAGMA platform").fetchone()[0]
    base = tmp_path / version / platform
    base.mkdir(parents=True)
    for name in names:
        (base / f"{name}.duckdb_extension").write_bytes(b"x")


def test_bundled_extensions_present_needs_both_files(tmp_path, monkeypatch):
    conn = duckdb.connect()
    monkeypatch.setattr(handler, "BUNDLED_EXTENSION_DIR", str(tmp_path))
    _fake_extension_dir(tmp_path, conn, ["httpfs"])
    assert handler._bundled_extensions_present(conn) is False
    (next(tmp_path.glob("*/*")) / "aws.duckdb_extension").write_bytes(b"x")
    assert handler._bundled_extensions_present(conn) is True


def test_missing_bundle_fails_closed_by_default(tmp_path, monkeypatch):
    conn = duckdb.connect()
    monkeypatch.setattr(handler, "BUNDLED_EXTENSION_DIR", str(tmp_path))
    monkeypatch.delenv("DUCKDB_ALLOW_RUNTIME_INSTALL", raising=False)
    with pytest.raises(RuntimeError, match="not found"):
        handler._load_extensions(conn)


def test_runtime_install_runs_only_when_allowed(tmp_path, monkeypatch):
    monkeypatch.setattr(handler, "BUNDLED_EXTENSION_DIR", str(tmp_path))
    monkeypatch.setenv("DUCKDB_ALLOW_RUNTIME_INSTALL", "true")
    statements = []

    class Recorder:
        def execute(self, sql):
            statements.append(sql)

            class Result:
                def fetchone(self_inner):
                    return ["v-test"]

            return Result()

    assert handler._load_extensions(Recorder()) == "downloaded"
    assert "INSTALL httpfs;" in statements and "INSTALL aws;" in statements


def test_damaged_bundled_file_is_not_replaced_by_a_download(tmp_path, monkeypatch):
    """Both files present but not valid extensions: LOAD raises, and nothing is installed."""
    conn = duckdb.connect()
    monkeypatch.setattr(handler, "BUNDLED_EXTENSION_DIR", str(tmp_path))
    monkeypatch.setenv("DUCKDB_ALLOW_RUNTIME_INSTALL", "true")
    _fake_extension_dir(tmp_path, conn, ["httpfs", "aws"])
    with pytest.raises(duckdb.Error):
        handler._load_extensions(conn)


class _Context:
    memory_limit_in_mb = 1024


def test_failed_query_is_logged_with_the_marker_and_returns_500(monkeypatch, caplog):
    """The CloudWatch Logs metric filter in template.yaml matches this marker."""
    conn = duckdb.connect()
    monkeypatch.setattr(handler, "_get_connection", lambda: conn)
    with caplog.at_level("ERROR"):
        response = handler.lambda_handler({"query": "SELECT * FROM no_such_table"}, _Context())
    assert response["statusCode"] == 500
    assert any(handler.FAILURE_MARKER in record.getMessage() for record in caplog.records)
