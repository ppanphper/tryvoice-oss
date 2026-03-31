"""Tests for /api/spaces REST endpoints."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.routes.spaces import router


@pytest.fixture()
def client(tmp_spaces_path, mock_slot_registry):
    """Create a FastAPI test client with the spaces router."""
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


class TestListSpaces:
    def test_empty_list(self, client):
        resp = client.get("/api/spaces")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_returns_spaces(self, client, tmp_spaces_path):
        from backend.space.model import SpaceParticipant, VoiceSpace
        from backend.space.registry import upsert_space

        upsert_space(VoiceSpace(
            id="s1", display_name="S1", wake_word="s1",
            participants=[SpaceParticipant(bot_id="b1", session_key="sk1")],
        ))
        resp = client.get("/api/spaces")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["id"] == "s1"


class TestUpsertSpace:
    def test_create_space(self, client):
        body = {
            "id": "new1", "display_name": "New", "wake_word": "new",
            "participants": [{"bot_id": "b", "session_key": "sk"}],
        }
        resp = client.post("/api/spaces", json=body)
        assert resp.status_code == 200
        assert resp.json()["id"] == "new1"

        # Verify persisted
        resp2 = client.get("/api/spaces")
        assert len(resp2.json()) == 1

    def test_missing_id(self, client):
        body = {"display_name": "No ID", "wake_word": "x"}
        resp = client.post("/api/spaces", json=body)
        assert resp.status_code == 400
        assert "id" in resp.json()["error"]

    def test_update_existing(self, client):
        body1 = {
            "id": "upd", "display_name": "V1", "wake_word": "v1",
            "participants": [{"bot_id": "b", "session_key": "sk1"}],
        }
        client.post("/api/spaces", json=body1)

        body2 = {
            "id": "upd", "display_name": "V2", "wake_word": "v2",
            "participants": [{"bot_id": "b", "session_key": "sk2"}],
        }
        resp = client.post("/api/spaces", json=body2)
        assert resp.status_code == 200
        assert resp.json()["display_name"] == "V2"


class TestDeleteSpace:
    def test_delete_existing(self, client):
        body = {
            "id": "del1", "display_name": "Del", "wake_word": "del",
            "participants": [{"bot_id": "b", "session_key": "sk"}],
        }
        client.post("/api/spaces", json=body)
        resp = client.delete("/api/spaces/del1")
        assert resp.status_code == 200
        assert resp.json()["ok"] is True

        resp2 = client.get("/api/spaces")
        assert len(resp2.json()) == 0

    def test_delete_nonexistent(self, client):
        resp = client.delete("/api/spaces/nope")
        assert resp.status_code == 404


class TestAdoptSpace:
    def test_adopt_strips_is_new(self, client):
        body = {
            "id": "adopt1", "display_name": "Adopted", "wake_word": "adopted",
            "is_new": True,
            "participants": [{"bot_id": "b", "session_key": "sk"}],
            "mirror_telegram": {"chat_id": "-100", "thread_id": "42"},
        }
        resp = client.post("/api/spaces/adopt", json=body)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == "adopt1"
        assert "is_new" not in data

        # Verify persisted
        resp2 = client.get("/api/spaces")
        assert len(resp2.json()) == 1
        assert resp2.json()[0]["mirror_telegram"]["thread_id"] == "42"

    def test_adopt_missing_id(self, client):
        resp = client.post("/api/spaces/adopt", json={"display_name": "No ID"})
        assert resp.status_code == 400
