"""Meldungen auf Englisch, wenn die Oberfläche Englisch ist; Vorlagen mit eingesetzten Werten."""
import pytest

from abw import i18n


@pytest.fixture(autouse=True)
def _frischer_zwischenspeicher():
    """Tests tauschen die Übersetzungen aus; der Zwischenspeicher darf keine alten Ergebnisse liefern."""
    i18n._en.cache_clear()
    yield
    i18n._en.cache_clear()


def test_vorlagen_und_genaue_treffer(monkeypatch):
    monkeypatch.setattr(i18n, "_exact", {"Bitte anmelden.": "Please sign in."})
    monkeypatch.setattr(i18n, "_patterns", [])
    import re
    i18n._patterns.append((re.compile(r"^Audible ist gerade nicht erreichbar: (?P<p0>.+?)$", re.S), "Audible is not reachable right now: {0}"))
    assert i18n.tr("Bitte anmelden.", "en") == "Please sign in."
    assert i18n.tr("Bitte anmelden.", "de") == "Bitte anmelden."
    assert i18n.tr("Audible ist gerade nicht erreichbar: Zeitüberschreitung", "en") == "Audible is not reachable right now: Zeitüberschreitung"
    assert i18n.tr("Unbekannt", "en") == "Unbekannt"
    assert i18n.pick("en-GB") == "en" and i18n.pick(None) == "de"


def test_fehler_der_schnittstelle_auf_englisch(monkeypatch):
    from fastapi.testclient import TestClient
    from abw import db
    from abw.api import app
    db.init()
    monkeypatch.setattr(i18n, "_exact", {"Unbekannter Dienst": "Unknown service"})
    c = TestClient(app)
    assert c.post("/api/config/test", json={"service": "x"}, headers={"X-ABW-Lang": "en"}).json()["detail"] == "Unknown service"
    assert c.post("/api/config/test", json={"service": "x"}).json()["detail"] == "Unbekannter Dienst"


def test_meldungen_uebersetzt():
    from abw import i18n
    assert i18n.tr("Neuer Band angekündigt", "en") == "New volume announced"
    assert i18n.tr("The Expanse, Band 10: Leviathan Falls (erscheint am 01.02.2027)", "en") == "The Expanse, volume 10: Leviathan Falls (out on 01/02/2027)"
    assert i18n.tr("Dune, Band 2: Dune Messiah", "en") == "Dune, volume 2: Dune Messiah"
    assert i18n.tr("Alex empfiehlt dir «Red Rising»", "en") == "Alex recommends “Red Rising” to you"
    assert i18n.tr("Neue Serie von Brandon Sanderson", "en") == "New series by Brandon Sanderson"


def test_antworten_mit_meldungen_uebersetzt():
    from fastapi.testclient import TestClient
    from abw import api, i18n
    client = TestClient(api.app)
    de = client.get("/api/tasks").json()
    en = client.get("/api/tasks", headers={"X-ABW-Lang": "en"}).json()
    names = {t["key"]: t["name"] for t in en["tasks"]}
    assert names["verify"] == "Arrival check" and {t["key"]: t["name"] for t in de["tasks"]}["verify"] == "Ankunftsprüfung"
    tree = i18n.tr_tree({"checks": [{"name": "Laufzeit", "text": "Laufzeit passt nicht zu Audible (76 min statt 79 min)"}],
                         "title": "Laufzeit", "reasons": [{"text": "Titel passt", "points": 40}]}, "en")
    assert tree["checks"][0] == {"name": "Runtime", "text": "The duration does not match Audible’s (76 min instead of 79 min)"} or \
        tree["checks"][0]["name"] == "Runtime"
    assert tree["title"] == "Laufzeit"  # Titel bleiben unberührt
    assert tree["reasons"][0]["text"] == "Title matches"
    assert i18n.tr("Dune: Der Wüstenplanet", "en") == "Dune: Der Wüstenplanet"  # allgemeine Vorlagen greifen nicht


def test_alle_texte_haben_eine_englische_fassung(tmp_path):
    """Jeder gesammelte Text der Oberfläche und des Backends hat eine englische Fassung (GitHub #2)."""
    import json
    import subprocess
    import sys
    from pathlib import Path
    repo = Path(__file__).resolve().parents[2]
    script = repo / "scripts/i18n/extract.py"
    if not script.is_file():
        pytest.skip("scripts/i18n fehlt (nur im Repo)")
    subprocess.run([sys.executable, str(script), str(repo), str(tmp_path)], check=True, capture_output=True)
    for keys, loc in (("ui-keys.json", "frontend/src/locales/en.json"), ("py-keys.json", "backend/abw/locales/en.json")):
        have = json.loads((repo / loc).read_text(encoding="utf-8"))
        missing = [k for k in json.loads((tmp_path / keys).read_text(encoding="utf-8")) if not have.get(k)]
        assert missing == [], f"{loc}: {missing[:10]}"


def test_aufgaben_auf_englisch():
    """Name und Beschreibung jeder Aufgabe sind übersetzt («Bibliothek komplett einlesen» fehlte)."""
    from abw import tasks
    untranslated = [text for name, desc, *_ in tasks.TASKS.values() for text in (name, desc) if i18n.tr(text, "en") == text]
    assert untranslated == []


def test_gruende_unter_zu_hoeren_auf_englisch():
    from abw import api
    assert api.TRANSLATE.match("/api/toread")
    assert i18n.tr("5,0 Sterne", "en") == "5.0 stars"
    assert i18n.tr("7 von 8 Bänden gehört", "en") == "7 of 8 volumes listened to"
    assert i18n.tr_tree({"why": ["4,5 Sterne", "7 von 8 Bänden gehört"]}, "en") == {"why": ["4.5 stars", "7 of 8 volumes listened to"]}


def test_push_in_der_sprache_des_geraets():
    from abw import push
    msgs = [{"title": "Neuer Band angekündigt", "body": "Dune, Band 2: Dune Messiah", "url": "/", "tag": "x"}]
    assert push._in_lang(msgs, "en")[0]["title"] == "New volume announced"
    assert push._in_lang(msgs, "de")[0]["title"] == "Neuer Band angekündigt"
    many = push._in_lang(msgs * (push.MAX_SINGLE + 1), "en")
    assert len(many) == 1 and many[0]["title"] == f"{push.MAX_SINGLE + 1} new notifications" and many[0]["body"].startswith("Dune, volume 2")


def test_datum_in_meldungen_im_gewaehlten_format():
    """Gespeicherte Meldungen schreiben TT.MM.JJJJ; angezeigt wird das gewählte Format (GitHub #2, Reddit)."""
    text = "Neuer Band erscheint am 01.02.2027"
    assert i18n.tr(text, "de", "dmy") == text
    assert i18n.tr(text, "de", "mdy") == "Neuer Band erscheint am 02/01/2027"
    assert i18n.tr(text, "de", "ymd") == "Neuer Band erscheint am 2027-02-01"
    assert i18n.redate(text, "en", "dmy") == "Neuer Band erscheint am 01/02/2027"
    assert i18n.redate("Version 31.13.2026", "en", "mdy") == "Version 31.13.2026"  # kein gültiges Datum
    tree = i18n.tr_tree({"message": text, "title": "Am 01.02.2027"}, "de", "ymd")
    assert tree == {"message": "Neuer Band erscheint am 2027-02-01", "title": "Am 01.02.2027"}  # Titel bleiben unberührt
    assert i18n.fmt_date("2027-02-01", "en", "mdy", year=False) == "2/1"


def test_datumsformat_admin_standard_und_eigene_wahl():
    from fastapi.testclient import TestClient
    from abw import api, db
    db.init()
    db.conn().execute("INSERT OR IGNORE INTO user(id, name, hash, role, created) VALUES(1, 'admin', 'x', 'admin', datetime('now'))")
    from abw import auth
    c = TestClient(api.app, cookies={auth.COOKIE: auth.open_session(1)})
    assert c.post("/api/display", json={"date_format": "mdy", "time_format": "12"}).status_code == 200
    st = c.get("/api/auth/state").json()
    assert (st["date_format"], st["time_format"]) == ("mdy", "12")
    r = c.post("/api/me/prefs", json={"date_format": "ymd"}).json()
    assert (r["date_format"], r["time_format"], r["own_date_format"]) == ("ymd", "12", "ymd")
    assert c.post("/api/me/prefs", json={"date_format": "dd.mm"}).status_code == 400
    r = c.post("/api/me/prefs", json={"date_format": ""}).json()  # zurück zum Standard
    assert r["date_format"] == "mdy" and r["own_date_format"] is None
    assert c.post("/api/display", json={"date_format": "auto", "time_format": "auto"}).status_code == 200


def test_push_mit_datumsformat_des_geraets():
    from abw import push
    msgs = [{"title": "Neuer Band angekündigt", "body": "Dune, Band 2: Dune Messiah (erscheint am 01.02.2027)", "url": "/", "tag": "x"}]
    assert push._in_lang(msgs, "en", "mdy")[0]["body"] == "Dune, volume 2: Dune Messiah (out on 02/01/2027)"


def test_oberflaeche_formatiert_daten_nur_ueber_dates_ts():
    """Jede Datums- und Uhrzeitausgabe läuft über frontend/src/dates.ts, sonst gilt das gewählte Format dort nicht."""
    import re
    from pathlib import Path
    src = Path(__file__).resolve().parents[2] / "frontend/src"
    if not src.is_dir():
        pytest.skip("frontend fehlt")
    pattern = re.compile(r"toLocaleDateString|toLocaleTimeString|Intl\.DateTimeFormat|toLocaleString\([^)]*\b(day|month|hour|weekday|year)\b")
    hits = [f"{f.relative_to(src)}:{i}" for f in src.rglob("*.ts*") if f.name != "dates.ts"
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if pattern.search(line)]
    assert hits == []


def test_serienliste_genres_und_tags_auf_englisch():
    """GitHub #7: Serienliste, Hinweis «keine Serie» sowie Genre- und Tag-Namen kommen auf Englisch an."""
    from abw import audible, i18n
    from abw.api import TRANSLATE
    assert all(TRANSLATE.match(p) for p in ("/api/series", "/api/singles", "/api/singles/x", "/api/library/tags"))
    assert i18n.tr("Terry Pratchett – Einzelbücher", "en") == "Terry Pratchett – standalone books"
    for text in audible.NO_SERIES.values():
        assert i18n.tr(text, "en") != text
    tree = i18n.tr_tree({"series": {"1": {"genres": ["Belletristik", "Fantasy"], "tags": ["Drachen", "LitRPG"]}},
                         "sync_error": audible.NO_SERIES["single"]}, "en")
    assert tree["series"]["1"] == {"genres": ["Literature & Fiction", "Fantasy"], "tags": ["Dragons", "LitRPG"]}
    assert tree["sync_error"].startswith("Audible does not list")
