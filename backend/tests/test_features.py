"""Zuschaltbare Funktionen («Essential»-Installation) und die Liste fehlender Bände."""
import os

os.environ["ABW_NO_TASKS"] = "1"

from fastapi.testclient import TestClient

from abw import api, db, tasks


def _reset():
    db.init()
    db.conn().execute("DELETE FROM setting WHERE key LIKE 'feature%'")


def test_standard_alles_an_und_umschalten():
    _reset()
    client = TestClient(api.app)
    got = client.get("/api/features").json()
    assert all(got["features"].values()) and set(got["features"]) == set(db.FEATURES) and got["hint"] is True
    got = client.post("/api/features", json={"features": {"discover": False, "users": False}, "hint": False}).json()
    assert got["features"]["discover"] is False and got["features"]["authors"] is True and got["hint"] is False
    assert client.get("/api/auth/state").json()["features"]["users"] is False
    assert client.post("/api/features", json={"features": {"library": False}}).status_code == 400
    _reset()


def test_abgeschaltete_funktion_haelt_ihre_aufgaben_an():
    _reset()
    db.set_setting("feature_discover", "0")
    assert not tasks.active("goodreads") and tasks.active("narrators")
    assert tasks.active("abs") and tasks.active("sessions")
    tasks.request("goodreads")
    assert not tasks._due("goodreads")  # auch von Hand angestossen nicht
    tasks._state["goodreads"]["queued"] = False
    keys = {t["key"] for t in tasks.overview()["tasks"]}
    assert "goodreads" not in keys and "abs" in keys
    _reset()


def test_fehlend_nur_erschienene_neueste_zuerst():
    db.init()
    c = db.conn()
    for t in ("download", "book", "edition", "series"):
        c.execute(f"DELETE FROM {t}")
    sid = c.execute("INSERT INTO series(name, norm) VALUES('Zyklus F','zyklusf')").lastrowid
    eid = c.execute("INSERT INTO edition(series_id, lang, name, norm, monitored) VALUES(?,?,?,?,1)", (sid, "en", "Zyklus F", "zyklusf")).lastrowid
    rows = [("A1", "1", 1, "2020-01-01"), ("A2", "2", 0, "2021-05-01"), ("A3", "3", 0, "2023-02-01"), ("A4", "4", 0, "2999-01-01")]
    for asin, seq, owned, date in rows:
        c.execute("INSERT INTO book(edition_id, lang, asin, title, sequence, seq, owned, release_date, author) VALUES(?,?,?,?,?,?,?,?,'Autorin A')",
                  (eid, "en", asin, f"Band {seq}", seq, float(seq), owned, date))
    got = TestClient(api.app).get("/api/missing").json()
    assert [g["asin"] for g in got] == ["A3", "A2"]  # Besitz und angekündigter Band fehlen
    assert got[0]["series_id"] == sid and got[0]["monitored"] is True and got[0]["author"] == "Autorin A"
    # Mit eingeschalteter Automatik gelten die Bände als «sucht aktiv» und bleiben in der Liste
    db.set_setting("auto_search", "1")
    try:
        got = TestClient(api.app).get("/api/missing").json()
    finally:
        db.set_setting("auto_search", "0")
    assert [(g["asin"], g["state"]) for g in got] == [("A3", "searching"), ("A2", "searching")]
    assert {g["group"] for g in got} == {"monitored"}
    # Deutsche Fassung derselben Serie ohne Bestand: «andere Sprache»; von Hand abgeschaltet: «abgeschaltet»
    de = c.execute("INSERT INTO edition(series_id, lang, name, norm) VALUES(?,?,?,?)", (sid, "de", "Zyklus F (German Edition)", "zyklusfde")).lastrowid
    c.execute("INSERT INTO book(edition_id, lang, asin, title, sequence, seq, owned, release_date) VALUES(?,?,?,?,?,?,0,?)", (de, "de", "D1", "Band 1", "1", 1.0, "2022-01-01"))
    sid2 = c.execute("INSERT INTO series(name, norm) VALUES('Zyklus G','zyklusg')").lastrowid
    aus = c.execute("INSERT INTO edition(series_id, lang, name, norm, monitored) VALUES(?,?,?,?,0)", (sid2, "en", "Zyklus G", "zyklusg")).lastrowid
    c.execute("INSERT INTO book(edition_id, lang, asin, title, sequence, seq, owned, release_date) VALUES(?,?,?,?,?,?,0,?)", (aus, "en", "G1", "Band 1", "1", 1.0, "2022-01-01"))
    got = {g["asin"]: (g["group"], g["owned_langs"]) for g in TestClient(api.app).get("/api/missing").json()}
    assert got["D1"] == ("other_lang", ["en"]) and got["G1"] == ("off", []) and got["A3"] == ("monitored", [])
