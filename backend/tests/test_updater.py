import io
import zipfile
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.updater import UpdateManager, _parse_semver, is_newer_version


def test_semver_helpers():
    assert _parse_semver("0.1.0") == (0, 1, 0)
    assert _parse_semver("v1.2.3") == (1, 2, 3)
    assert _parse_semver("v2.0") == (2, 0, 0)
    assert is_newer_version("v0.2.0", "0.1.0") is True
    assert is_newer_version("v1.0.0", "0.9.9") is True
    assert is_newer_version("0.1.0", "0.1.0") is False
    assert is_newer_version("0.0.9", "0.1.0") is False


async def test_check_for_updates_available_and_offline():
    mgr = UpdateManager()

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.raise_for_status = MagicMock()
    fake_resp.json.return_value = {
        "tag_name": "v9.9.9",
        "name": "SignalCopilot v9.9.9",
        "body": "Mejoras de prueba",
        "html_url": "https://github.com/urtziDV/SignalCopilot/releases/tag/v9.9.9",
        "assets": [
            {
                "name": "SignalCopilot-win64.zip",
                "browser_download_url": "https://example.com/SignalCopilot-win64.zip",
            }
        ],
    }

    fake_client = AsyncMock()
    fake_client.__aenter__.return_value = fake_client
    fake_client.get.return_value = fake_resp

    with patch("app.services.updater.httpx.AsyncClient", return_value=fake_client):
        st = await mgr.check_for_updates(force=True)
    assert st["update_available"] is True
    assert st["latest_version"] == "9.9.9"
    assert st["asset_name"] == "SignalCopilot-win64.zip"
    assert st["state"] == "idle"

    # Offline graceful handling
    offline_client = AsyncMock()
    offline_client.__aenter__.return_value = offline_client
    offline_client.get.side_effect = RuntimeError("No network")
    with patch("app.services.updater.httpx.AsyncClient", return_value=offline_client):
        st_off = await mgr.check_for_updates(force=True)
    assert "Sin conexión" in st_off["message"]


async def test_background_download_worker(tmp_path):
    mgr = UpdateManager()
    mgr._update_dir = tmp_path
    mgr._status["latest_version"] = "9.9.9"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("backend/app/dummy.txt", "hello")
    zip_bytes = buf.getvalue()

    class _FakeStreamResp:
        headers = {"content-length": str(len(zip_bytes))}

        def raise_for_status(self):
            pass

        async def aiter_bytes(self, chunk_size=65536):
            yield zip_bytes

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, *args, **kwargs):
            return _FakeStreamResp()

    with patch("app.services.updater.httpx.AsyncClient", _FakeAsyncClient):
        await mgr._download_worker("https://example.com/SignalCopilot-win64.zip")

    assert mgr._status["state"] == "ready"
    assert mgr._status["progress_pct"] == 100
    assert (tmp_path / "SignalCopilot-update.zip").exists()


def test_updates_api_status():
    with TestClient(app) as client:
        r = client.get("/api/updates/status")
        assert r.status_code == 200
        body = r.json()
        assert "current_version" in body
        assert "update_available" in body
        assert "state" in body
