"""Erster Administrator ohne Browser: aus ABW_ADMIN_USER beim Start und mit dem Befehl abw-admin."""
import io
import os

os.environ["ABW_NO_TASKS"] = "1"

import pytest

from abw import admin, auth, db


@pytest.fixture(autouse=True)
def leer(monkeypatch):
    db.init()
    c = db.conn()
    c.execute("DELETE FROM user")
    c.execute("DELETE FROM session")
    for k in ("ABW_ADMIN_USER", "ABW_ADMIN_PASSWORD", "ABW_ADMIN_PASSWORD_FILE"):
        monkeypatch.delenv(k, raising=False)
    yield
    c.execute("DELETE FROM user")
    c.execute("DELETE FROM session")


def test_admin_aus_env_nur_ohne_benutzer(monkeypatch, tmp_path):
    assert auth.admin_from_env() is None
    monkeypatch.setenv("ABW_ADMIN_USER", "root")
    with pytest.raises(ValueError):
        auth.admin_from_env()
    secret = tmp_path / "pw"
    secret.write_text("ein langes passwort\n")
    monkeypatch.setenv("ABW_ADMIN_PASSWORD_FILE", str(secret))
    assert auth.admin_from_env() == "root"
    assert auth.password_ok("root", "ein langes passwort")
    assert auth.find("root")["role"] == "admin"
    monkeypatch.setenv("ABW_ADMIN_PASSWORD", "ganz anderes passwort")
    monkeypatch.delenv("ABW_ADMIN_PASSWORD_FILE")
    assert auth.admin_from_env() is None  # ein Neustart überschreibt nichts
    assert auth.password_ok("root", "ein langes passwort")


def test_befehl_legt_admin_an_und_setzt_passwort(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("ein langes passwort\n"))
    assert admin.main(["create", "root"]) == 0
    assert auth.password_ok("root", "ein langes passwort")
    monkeypatch.setattr("sys.stdin", io.StringIO("kurz\n"))
    assert admin.main(["password", "root"]) == 1
    monkeypatch.setattr("sys.stdin", io.StringIO("noch ein passwort\n"))
    assert admin.main(["password", "root"]) == 0
    assert auth.password_ok("root", "noch ein passwort")
    assert admin.main(["password", "niemand"]) == 1
    assert admin.main(["list"]) == 0
    assert "root\tadmin" in capsys.readouterr().out
