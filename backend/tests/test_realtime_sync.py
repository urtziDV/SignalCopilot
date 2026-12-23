import json
import os
import tempfile

import pytest
from httpx import ASGITransport, AsyncClient


class _FakeWebSocket:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send_text(self, text: str) -> None:
        self.messages.append(json.loads(text))


@pytest.mark.asyncio
async def test_signal_check_and_linearity_broadcast_over_websocket():
    with tempfile.TemporaryDirectory() as tmpdir:
        os.environ["SIGNALCOPILOT_DATA_DIR"] = tmpdir
        from app.config import Settings
        from app.db.database import create_engine_and_session, get_db, init_db
        from app.drivers.registry import registry
        from app.main import app

        s = Settings()
        eng, session_factory = create_engine_and_session(s.DATABASE_URL)
        await init_db(eng)

        async def override_get_db():
            async with session_factory() as session:
                yield session

        app.dependency_overrides[get_db] = override_get_db
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                demo_res = await client.post("/api/projects/demo?force_new=false")
                assert demo_res.status_code == 200
                pid = demo_res.json()["id"]

                sigs = (await client.get(f"/api/projects/{pid}/signals")).json()
                di = next(x for x in sigs if x["io_type"] == "DI")
                ai = next(x for x in sigs if x["io_type"] == "AI")

                async with session_factory() as session:
                    rt = await registry.ensure_runtime(pid, session)

                ws = _FakeWebSocket()
                rt.polling.add_subscriber("test-pc-client", ws)  # type: ignore[arg-type]
                try:
                    # Mark DI as OK -> should broadcast signal_updated
                    chk_res = await client.patch(
                        f"/api/signals/{di['id']}/check",
                        json={"check_status": "OK", "notes": "Probado desde móvil"},
                    )
                    assert chk_res.status_code == 200
                    sig_events = [m for m in ws.messages if m.get("type") == "signal_updated"]
                    assert len(sig_events) >= 1
                    ev = sig_events[-1]
                    assert ev["project_id"] == pid
                    assert ev["signal"]["id"] == di["id"]
                    assert ev["signal"]["check_status"] == "OK"
                    assert ev["signal"]["notes"] == "Probado desde móvil"

                    # Capture linearity on AI -> should broadcast signal_updated
                    ws.messages.clear()
                    lin_res = await client.post(
                        f"/api/signals/{ai['id']}/linearity",
                        json={"point": 50, "measured_eng": 50.1},
                    )
                    assert lin_res.status_code == 200
                    lin_events = [m for m in ws.messages if m.get("type") == "signal_updated"]
                    assert len(lin_events) >= 1
                    assert lin_events[-1]["signal"]["id"] == ai["id"]
                    assert lin_events[-1]["signal"]["measured_50"] == 50.1

                    # Create signal -> should broadcast signals_changed
                    ws.messages.clear()
                    cr_res = await client.post(
                        f"/api/projects/{pid}/signals",
                        json={"tag": "DI_WS_SYNC_TEST", "address": "%I99.0", "io_type": "DI"},
                    )
                    assert cr_res.status_code == 201
                    new_id = cr_res.json()["id"]
                    assert any(m.get("type") == "signals_changed" and m.get("project_id") == pid for m in ws.messages)

                    # Delete signal -> should broadcast signals_changed with deleted_signal_id
                    ws.messages.clear()
                    del_res = await client.delete(f"/api/signals/{new_id}")
                    assert del_res.status_code == 204
                    assert any(
                        m.get("type") == "signals_changed" and m.get("deleted_signal_id") == new_id
                        for m in ws.messages
                    )
                finally:
                    rt.polling.remove_subscriber("test-pc-client")
        finally:
            app.dependency_overrides.clear()
            await eng.dispose()
