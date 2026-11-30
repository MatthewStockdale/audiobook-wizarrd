"""«Alles pausieren»: die Schalter bleiben gespeichert, die Aufgaben sehen sie aber als aus."""
import os

os.environ["ABW_NO_TASKS"] = "1"

from fastapi.testclient import TestClient

from abw import db
from abw.api import app


def test_pause_haelt_schalter_an_und_merkt_sie():
    db.init()
    c = db.conn()
    c.execute("DELETE FROM setting WHERE key IN ('auto_search', 'auto_embed', 'notify', 'auto_paused')")
    client = TestClient(app)
    client.post("/api/automation", json={"auto_search": True, "auto_embed": True, "notify": True})
    assert db.setting("auto_search") == "1"
    state = client.post("/api/automation", json={"paused": True}).json()
    assert state["paused"] is True and state["auto_search"] is True and state["auto_embed"] is True  # Anzeige: eigener Stand
    assert db.setting("auto_search") == "0" and db.setting("auto_embed") == "0"  # Aufgaben: aus
    assert db.setting("notify") == "1"  # Meldungen laufen weiter
    assert client.post("/api/automation", json={"paused": False}).json()["paused"] is False
    assert db.setting("auto_search") == "1" and db.setting("auto_embed") == "1"
    c.execute("DELETE FROM setting WHERE key IN ('auto_search', 'auto_embed', 'notify', 'auto_paused')")


def test_uebersicht_der_verwaltung():
    db.init()
    got = TestClient(app).get("/api/admin/overview").json()
    assert {"metrics", "paused", "done_week", "failed_tasks", "recent"} <= set(got)
    assert "downloads_active" in got["metrics"]
