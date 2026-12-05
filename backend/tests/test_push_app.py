"""Android-App: Meldungen landen im Briefkasten des Geräts, die App holt sie mit ihrem Geräteschlüssel ab."""
import os
from datetime import datetime, timedelta, timezone

os.environ["ABW_NO_TASKS"] = "1"

import pytest
from fastapi.testclient import TestClient

from abw import auth, db, push
from abw.api import app

TOKEN = "a" * 40
OTHER = "b" * 40


@pytest.fixture
def c():
    db.init()
    conn = db.conn()
    for t in ("push_sub", "push_inbox", "user", "session"):
        conn.execute(f"DELETE FROM {t}")
    yield conn
    for t in ("push_sub", "push_inbox", "user", "session"):
        conn.execute(f"DELETE FROM {t}")


def msg(n=1):
    return {"title": "Neu im Bestand", "body": f"Band {n}", "url": "/serie/1", "tag": f"t{n}"}


def test_schluessel_wird_geprueft(c):
    for bad in ("", "kurz", "a" * 31, "ä" * 40):
        with pytest.raises(ValueError):
            push.subscribe_app(1, bad)
    assert push.inbox("kurz") is None and push.inbox(TOKEN) is None


def test_zustellen_und_abholen(c):
    push.subscribe_app(1, TOKEN, "Android")
    assert push.has_devices(1)
    assert push.devices(1)[0]["agent"].startswith("ABW-App")
    assert TOKEN not in push.devices(1)[0]["endpoint"]  # nur der Hash liegt in der DB
    assert push.deliver(1, [msg(1), msg(2)]) == 1
    got = push.inbox(TOKEN)
    assert [m["body"] for m in got] == ["Band 1", "Band 2"] and got[0]["url"] == "/serie/1" and "unread" in got[0]
    assert push.inbox(TOKEN) == []  # einmal abgeholt, dann weg


def test_gesperrte_datenbank_verliert_keine_meldung(c, monkeypatch):
    push.subscribe_app(1, TOKEN, "Android")
    push.deliver(1, [msg(1)])
    real = db.conn()

    class Locked:  # Schreibzugriff auf push_sub scheitert wie bei «database is locked»
        def execute(self, sql, *a):
            if sql.startswith("UPDATE push_sub"):
                raise db.sqlite3.OperationalError("database is locked")
            return real.execute(sql, *a)
    monkeypatch.setattr(db, "conn", lambda: Locked())
    with pytest.raises(db.sqlite3.OperationalError):
        push.inbox(TOKEN)
    monkeypatch.undo()
    assert [m["body"] for m in push.inbox(TOKEN)] == ["Band 1"]  # beim nächsten Abholen noch da


def test_abmelden_leert_briefkasten(c):
    push.subscribe_app(1, TOKEN)
    push.deliver(1, [msg()])
    push.unsubscribe_app(2, TOKEN)  # fremder Benutzer: nichts
    assert push.has_devices(1)
    push.unsubscribe_app(1, TOKEN)
    assert not push.has_devices(1) and push.inbox(TOKEN) is None
    assert c.execute("SELECT COUNT(*) FROM push_inbox").fetchone()[0] == 0


def test_alte_meldungen_und_obergrenze(c):
    push.subscribe_app(1, TOKEN)
    old = (datetime.now(timezone.utc) - timedelta(hours=push.APP_KEEP_HOURS + 1)).isoformat()
    c.execute("INSERT INTO push_inbox(endpoint, payload, created) VALUES(?, '{}', ?)", (push._app_endpoint(TOKEN), old))
    for i in range(push.APP_MAX + 5):
        push.deliver(1, [msg(i)])
    got = push.inbox(TOKEN)
    assert len(got) == push.APP_MAX and got[-1]["body"] == f"Band {push.APP_MAX + 4}"


def test_app_ohne_abholen_faellt_weg(c):
    push.subscribe_app(1, TOKEN)
    long_ago = (datetime.now(timezone.utc) - timedelta(days=push.APP_GONE_DAYS + 1)).isoformat()
    c.execute("UPDATE push_sub SET last_ok=?", (long_ago,))
    assert push.deliver(1, [msg()]) == 0
    assert not push.has_devices(1)


def test_schnittstelle(c):
    with TestClient(app) as client:
        client.post("/api/auth/password", json={"user": "max", "password": "ein langes passwort"})
        assert client.post("/api/push/app", json={"token": "kurz"}).status_code == 400
        assert client.post("/api/push/app", json={"token": TOKEN}).status_code == 200
        uid = c.execute("SELECT id FROM user").fetchone()[0]
        push.deliver(uid, [msg()])
        client.cookies.clear()
        # ohne Sitzung: nur der Briefkasten, und nur mit gültigem Schlüssel
        assert client.post("/api/push/app", json={"token": OTHER}).status_code == 401
        assert client.get("/api/push/app/inbox", headers={"X-ABW-Device": OTHER}).status_code == 404
        r = client.get("/api/push/app/inbox", headers={"X-ABW-Device": TOKEN})
        assert r.status_code == 200 and [m["body"] for m in r.json()["messages"]] == ["Band 1"]
        assert client.get("/api/push").status_code == 401
