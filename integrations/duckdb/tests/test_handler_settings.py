"""Unit tests for the settings that handler.py derives from the function memory and Region.

These tests do not call AWS. They need the duckdb package and are skipped without it.
"""

import os
import sys

import pytest

pytest.importorskip("duckdb")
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

    monkeypatch.setattr(handler, "_secret_created_at", 0.0)
    assert handler._refresh_secret(Recorder(), force=True) is True
    sql = statements[0]
    assert "PROVIDER credential_chain" in sql
    assert "s3.eu-west-1.amazonaws.com" in sql
    assert "test-key-id-not-a-real-key" not in sql
    # A second call inside the refresh window does not create the secret again.
    assert handler._refresh_secret(Recorder()) is False
