"""Get Share and List Schemas in a Share (SHARES.md, SCHEMAS.md).

Uses its own in-memory config, so it does not depend on config/volumes.yaml.
"""
import os

import pytest
import yaml
from httpx import ASGITransport, AsyncClient

os.environ.setdefault("OPENSHARING_CONFIG", os.path.join(os.path.dirname(__file__), "..", "config", "volumes.example.yaml"))
os.environ["TESTING"] = "1"

from src import server
from src.config import load_config

CONFIG = {
    "auth": {
        "tokens": [
            {"token": "token-factory", "recipient": "team-a", "shares": ["factory"]},
            {"token": "token-none", "recipient": "team-b", "shares": ["other"]},
        ]
    },
    "shares": [
        {
            "name": "factory",
            "comment": "Plant data",
            "schemas": [
                {"name": "quality", "volumes": [{"name": "images", "storage_location": "s3://example-ext-s3alias/q/"}]},
                {"name": "engineering", "volumes": []},
            ],
        },
        {"name": "other", "schemas": []},
    ],
}


@pytest.fixture
async def client(tmp_path, monkeypatch):
    path = tmp_path / "volumes.yaml"
    path.write_text(yaml.safe_dump(CONFIG))
    monkeypatch.setattr(server, "_config", load_config(path))
    async with AsyncClient(transport=ASGITransport(app=server.app), base_url="http://test") as c:
        yield c


def _auth(token="token-factory"):
    return {"Authorization": f"Bearer {token}"}


async def test_get_share(client):
    r = await client.get("/api/v1/shares/factory", headers=_auth())
    assert r.status_code == 200
    assert r.json() == {"share": {"name": "factory", "comment": "Plant data"}}


async def test_get_share_is_case_insensitive(client):
    r = await client.get("/api/v1/shares/FACTORY", headers=_auth())
    assert r.status_code == 200
    assert r.json()["share"]["name"] == "factory"


async def test_list_schemas(client):
    r = await client.get("/api/v1/shares/factory/schemas", headers=_auth())
    assert r.status_code == 200
    assert r.json() == {
        "items": [
            {"name": "quality", "share": "factory"},
            {"name": "engineering", "share": "factory"},
        ]
    }


@pytest.mark.parametrize("path", ["/api/v1/shares/factory", "/api/v1/shares/factory/schemas"])
async def test_requires_a_valid_token(client, path):
    assert (await client.get(path)).status_code == 401
    assert (await client.get(path, headers=_auth("wrong"))).status_code == 401


@pytest.mark.parametrize("path", ["/api/v1/shares/factory", "/api/v1/shares/factory/schemas"])
async def test_forbidden_for_a_share_the_token_does_not_grant(client, path):
    assert (await client.get(path, headers=_auth("token-none"))).status_code == 403


@pytest.mark.parametrize("path", ["/api/v1/shares/ghost", "/api/v1/shares/ghost/schemas"])
async def test_unknown_share_is_404_when_granted(client, path, monkeypatch):
    # A token that grants "ghost" but the share is not configured: 404, as for volumes.
    server.get_config().auth.tokens[0].shares.append("ghost")
    r = await client.get(path, headers=_auth())
    assert r.status_code == 404
