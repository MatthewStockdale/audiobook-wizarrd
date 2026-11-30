"""«In der App anmelden»: Einmal-Code aus der angemeldeten Weboberfläche, gilt kurz und nur einmal."""
import os

os.environ["ABW_NO_TASKS"] = "1"

import pytest
from fastapi.testclient import TestClient

from abw import auth, db
from abw.api import app


@pytest.fixture
def c():
    db.init()
    conn = db.conn()
    for t in ("user", "session", "user_token"):
        conn.execute(f"DELETE FROM {t}")
    auth._fails.clear()
    yield conn
    for t in ("user", "session", "user_token"):
        conn.execute(f"DELETE FROM {t}")
    auth._fails.clear()


def test_code_meldet_die_app_einmal_an(c):
    with TestClient(app) as web, TestClient(app) as phone, TestClient(app) as other:
        assert web.post("/api/auth/app-code").status_code == 409  # ohne Benutzerkonten gibt es nichts anzumelden
        assert web.post("/api/auth/password", json={"user": "max", "password": "ein langes passwort"}).status_code == 200
        assert other.post("/api/auth/app-code").status_code == 401
        got = web.post("/api/auth/app-code").json()
        assert got["user"] == "max" and got["seconds"] == 600 and len(got["code"]) >= 32
        assert c.execute("SELECT token FROM user_token WHERE kind='applogin'").fetchone()["token"] is None  # nur der Hash
        r = phone.get(f"/api/auth/app-login?code={got['code']}", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/"
        assert phone.get("/api/auth/state").json()["user"] == "max"
        # Zweites Mal: abgelaufen, die App landet auf der Anmeldung
        r = other.get(f"/api/auth/app-login?code={got['code']}", follow_redirects=False)
        assert r.headers["location"] == "/?app-login=failed"
        assert other.get("/api/auth/state").json()["authenticated"] is False


def test_alter_code_gilt_nicht(c):
    with TestClient(app) as web, TestClient(app) as phone:
        web.post("/api/auth/password", json={"user": "max", "password": "ein langes passwort"})
        code = web.post("/api/auth/app-code").json()["code"]
        c.execute("UPDATE user_token SET created=? WHERE kind='applogin'", (auth._stamp(-601),))
        assert phone.get(f"/api/auth/app-login?code={code}", follow_redirects=False).headers["location"] == "/?app-login=failed"
        # Raten wird wie falsche Passwörter gesperrt
        for _ in range(6):
            phone.get("/api/auth/app-login?code=falsch", follow_redirects=False)
        assert auth.blocked("testclient")
