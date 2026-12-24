"""
FSx for ONTAP DuckDB Integration — Lambda Handler
Executes DuckDB SQL queries on FSx for ONTAP data via S3 Access Points.
DuckDB runs in-process within Lambda — no external database server required.

Features:
  - httpfs and aws extensions, loaded from the layer. If the layer does not carry them the
    function fails, unless DUCKDB_ALLOW_RUNTIME_INSTALL=true allows INSTALL at run time
  - S3 credentials from the execution role through a credential_chain secret (no keys in SQL),
    created once per execution environment; DuckDB refreshes it when the credentials expire
  - threads and memory_limit derived from the function memory
    (override with DUCKDB_THREADS and DUCKDB_MEMORY_LIMIT)
  - Cold start vs warm invocation tracking
  - Execution metrics (time, rows)
  - Support for Parquet, CSV, and JSON formats

Event payload:
  {
    "query": "SELECT * FROM read_parquet('s3://<ap-alias>/path/*.parquet') LIMIT 10",
    "format": "json" | "csv",       # Output format (default: json)
    "max_rows": 1000                 # Max rows to return (default: 1000)
  }
"""

import json
import logging
import math
import os
import time
import traceback
from typing import Any

import duckdb

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# --- Cold start tracking ---
_is_cold_start = True
_db_connection = None
_extension_source = "not-loaded"
_init_breakdown_ms: dict = {}

# Directory in the layer that build_layer.sh --bundle-extensions fills. DuckDB looks for
# <dir>/v<duckdb version>/<platform>/<name>.duckdb_extension under extension_directory.
BUNDLED_EXTENSION_DIR = os.environ.get("DUCKDB_BUNDLED_EXTENSION_DIR", "/opt/duckdb_extensions")
EXTENSIONS = ("httpfs", "aws")
TEMP_DIRECTORY = os.environ.get("DUCKDB_TEMP_DIRECTORY", "/tmp/duckdb_tmp")
# Lambda allocates about one vCPU per 1,769 MB of memory.
MB_PER_VCPU = 1769
MAX_THREADS = 6
FAILURE_MARKER = "query_failed"


def _function_memory_mb() -> int:
    return int(os.environ.get("AWS_LAMBDA_FUNCTION_MEMORY_SIZE", "1024"))


def _default_threads(memory_mb: int) -> int:
    """One thread per 1,769 MB of function memory, rounded up, between 1 and 6."""
    return max(1, min(MAX_THREADS, math.ceil(memory_mb / MB_PER_VCPU)))


def _default_memory_limit_mb(memory_mb: int) -> int:
    """60% of the function memory; the rest is for the Python runtime and result rows."""
    return max(128, int(memory_mb * 0.6))


def _threads() -> int:
    value = os.environ.get("DUCKDB_THREADS", "").strip()
    return int(value) if value else _default_threads(_function_memory_mb())


def _memory_limit() -> str:
    value = os.environ.get("DUCKDB_MEMORY_LIMIT", "").strip()
    return value if value else f"{_default_memory_limit_mb(_function_memory_mb())}MB"


def _region() -> str:
    region = (
        os.environ.get("AWS_REGION")
        or os.environ.get("AWS_DEFAULT_REGION")
        or os.environ.get("AWS_REGION_NAME")
    )
    if not region:
        raise RuntimeError("AWS_REGION is not set; the S3 region cannot be derived")
    return region


def _allow_runtime_install() -> bool:
    return os.environ.get("DUCKDB_ALLOW_RUNTIME_INSTALL", "false").strip().lower() == "true"


def _bundled_extensions_present(conn: duckdb.DuckDBPyConnection) -> bool:
    version = conn.execute("SELECT version()").fetchone()[0]
    platform = conn.execute("PRAGMA platform").fetchone()[0]
    base = os.path.join(BUNDLED_EXTENSION_DIR, version, platform)
    return all(os.path.isfile(os.path.join(base, f"{name}.duckdb_extension")) for name in EXTENSIONS)


def _load_extensions(conn: duckdb.DuckDBPyConnection) -> str:
    """LOAD the bundled extensions from the layer.

    Fails closed: when the layer does not carry both files, the connection is not created,
    unless DUCKDB_ALLOW_RUNTIME_INSTALL=true. A bundled file that is damaged is not replaced by
    a download: DuckDB checks the signature of each extension on every LOAD and raises an error,
    and that error is not caught here.
    """
    if _bundled_extensions_present(conn):
        conn.execute(f"SET extension_directory = '{BUNDLED_EXTENSION_DIR}';")
        # Everything needed is already on disk: block downloads of other extensions.
        conn.execute("SET autoinstall_known_extensions = false;")
        conn.execute("SET autoload_known_extensions = false;")
        for name in EXTENSIONS:
            started = time.time()
            conn.execute(f"LOAD {name};")
            _init_breakdown_ms[f"load_{name}_ms"] = round((time.time() - started) * 1000, 1)
        return "bundled"
    if not _allow_runtime_install():
        raise RuntimeError(
            f"Bundled extensions {EXTENSIONS} not found under {BUNDLED_EXTENSION_DIR}; "
            "build the layer with build_layer.sh --bundle-extensions, or set "
            "DUCKDB_ALLOW_RUNTIME_INSTALL=true to INSTALL them at run time (unpinned download)"
        )
    logger.warning("Bundled extensions not found under %s; installing at run time", BUNDLED_EXTENSION_DIR)
    for name in EXTENSIONS:
        started = time.time()
        conn.execute(f"INSTALL {name};")
        conn.execute(f"LOAD {name};")
        _init_breakdown_ms[f"install_load_{name}_ms"] = round((time.time() - started) * 1000, 1)
    return "downloaded"


def _create_secret(conn: duckdb.DuckDBPyConnection) -> None:
    """Create the S3 secret from the AWS credential chain; no key is placed in SQL text.

    Lambda sets AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY and AWS_SESSION_TOKEN from the
    execution role when the execution environment starts, so creating the secret again in the
    same environment would read the same values. DuckDB refreshes a credential_chain secret
    itself when a request fails because the credentials expired (REFRESH 'auto' is the default).
    """
    region = _region()
    # S3 Access Point aliases need path-style requests against the Regional endpoint.
    conn.execute(
        "CREATE OR REPLACE SECRET fsxn_s3 ("
        "TYPE s3, PROVIDER credential_chain, "
        f"REGION '{region}', ENDPOINT 's3.{region}.amazonaws.com', "
        "URL_STYLE 'path', USE_SSL true)"
    )


def _get_connection() -> duckdb.DuckDBPyConnection:
    """Get or create the DuckDB connection (one per execution environment)."""
    global _db_connection, _extension_source
    if _db_connection is not None:
        return _db_connection

    logger.info("Initializing DuckDB connection")
    conn = duckdb.connect(database=":memory:")
    conn.execute("SET home_directory = '/tmp';")
    t0 = time.time()
    _extension_source = _load_extensions(conn)
    t1 = time.time()

    os.makedirs(TEMP_DIRECTORY, exist_ok=True)
    conn.execute(f"SET temp_directory = '{TEMP_DIRECTORY}';")
    conn.execute(f"SET threads TO {_threads()};")
    conn.execute(f"SET memory_limit = '{_memory_limit()}';")

    t2 = time.time()
    _create_secret(conn)
    t3 = time.time()
    _init_breakdown_ms.update(
        {
            "extensions_ms": round((t1 - t0) * 1000, 1),
            "settings_ms": round((t2 - t1) * 1000, 1),
            "secret_ms": round((t3 - t2) * 1000, 1),
        }
    )
    _db_connection = conn
    logger.info(
        "DuckDB connection initialized: extensions=%s threads=%s memory_limit=%s",
        _extension_source,
        _threads(),
        _memory_limit(),
    )
    return conn


def _runtime_settings(conn: duckdb.DuckDBPyConnection) -> dict:
    """Effective settings and extension install paths, for the cold-start metrics."""
    paths = {
        name: path
        for name, path in conn.execute(
            "SELECT extension_name, install_path FROM duckdb_extensions() "
            "WHERE extension_name IN ('httpfs', 'aws') AND loaded"
        ).fetchall()
    }
    return {
        "duckdb_version": conn.execute("SELECT version()").fetchone()[0],
        "extension_source": _extension_source,
        "extension_paths": paths,
        "threads": conn.execute("SELECT current_setting('threads')").fetchone()[0],
        "memory_limit": conn.execute("SELECT current_setting('memory_limit')").fetchone()[0],
        "temp_directory": conn.execute("SELECT current_setting('temp_directory')").fetchone()[0],
        "init_breakdown_ms": dict(_init_breakdown_ms),
    }


def _format_results(result, columns: list[str], output_format: str, max_rows: int) -> dict:
    """Format DuckDB query results."""
    rows = result.fetchmany(max_rows)
    row_count = len(rows)

    if output_format == "csv":
        import csv
        import io

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(columns)
        writer.writerows(rows)
        return {
            "format": "csv",
            "data": output.getvalue(),
            "row_count": row_count,
            "columns": columns,
        }
    else:
        # JSON format (default)
        data = [dict(zip(columns, [_serialize_value(v) for v in row])) for row in rows]
        return {
            "format": "json",
            "data": data,
            "row_count": row_count,
            "columns": columns,
        }


def _serialize_value(value: Any) -> Any:
    """Serialize DuckDB values to JSON-compatible types."""
    if value is None:
        return None
    if isinstance(value, (int, float, str, bool)):
        return value
    if isinstance(value, bytes):
        return value.hex()
    # datetime, date, etc.
    return str(value)


def lambda_handler(event: dict, context: Any) -> dict:
    """
    Lambda entry point for DuckDB query execution.

    Args:
        event: {"query": str, "format": str, "max_rows": int}
        context: Lambda context object

    Returns:
        Query results with execution metrics
    """
    global _is_cold_start
    start_time = time.time()
    cold_start = _is_cold_start
    _is_cold_start = False

    logger.info(f"Invocation start — cold_start={cold_start}, memory_limit={context.memory_limit_in_mb}MB")

    # Parse input
    query = event.get("query")
    if not query:
        return {
            "statusCode": 400,
            "error": "Missing required field: 'query'",
        }

    output_format = event.get("format", "json").lower()
    max_rows = min(event.get("max_rows", 1000), 10000)  # Cap at 10k rows

    # Substitute S3 AP alias placeholder if present
    s3_ap_alias = os.environ.get("S3_ACCESS_POINT_ALIAS", "")
    if "{S3_AP}" in query and s3_ap_alias:
        query = query.replace("{S3_AP}", s3_ap_alias)

    logger.info(f"Executing query (format={output_format}, max_rows={max_rows}): {query[:200]}...")

    try:
        conn = _get_connection()
        init_time = time.time()

        # Execute query
        result = conn.execute(query)
        columns = [desc[0] for desc in result.description] if result.description else []
        exec_time = time.time()

        # Format results
        formatted = _format_results(result, columns, output_format, max_rows)
        end_time = time.time()

        # Build response with metrics
        response = {
            "statusCode": 200,
            "results": formatted,
            "metrics": {
                "total_time_ms": round((end_time - start_time) * 1000, 2),
                "init_time_ms": round((init_time - start_time) * 1000, 2),
                "query_time_ms": round((exec_time - init_time) * 1000, 2),
                "format_time_ms": round((end_time - exec_time) * 1000, 2),
                "cold_start": cold_start,
                "memory_limit_mb": context.memory_limit_in_mb,
                "rows_returned": formatted["row_count"],
            },
        }
        if cold_start:
            response["metrics"]["runtime"] = _runtime_settings(conn)

        logger.info(f"Query completed — rows={formatted['row_count']}, total_time={response['metrics']['total_time_ms']}ms")
        return response

    except duckdb.Error as e:
        error_time = time.time()
        logger.error(f"{FAILURE_MARKER} error_type=DuckDBError message={e}")
        return {
            "statusCode": 500,
            "error": f"DuckDB error: {str(e)}",
            "metrics": {
                "total_time_ms": round((error_time - start_time) * 1000, 2),
                "cold_start": cold_start,
            },
        }
    except Exception as e:
        error_time = time.time()
        logger.error(f"{FAILURE_MARKER} error_type={type(e).__name__} message={e}\n{traceback.format_exc()}")
        return {
            "statusCode": 500,
            "error": f"Unexpected error: {str(e)}",
            "metrics": {
                "total_time_ms": round((error_time - start_time) * 1000, 2),
                "cold_start": cold_start,
            },
        }
