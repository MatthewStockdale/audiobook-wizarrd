"""Seriennamen, die sich nur in «?» und «!» unterscheiden, bleiben getrennte Serien (GitHub #9)."""
from abw import abs as abs_mod
from abw import db


def item(i, series, seq):
    return {"id": f"abs-{i}", "relPath": f"{series}/{seq}", "addedAt": 1,
            "media": {"metadata": {"title": f"Folge {seq}", "seriesName": f"{series} #{seq}", "authorName": "Autor"},
                      "duration": 3600, "numAudioFiles": 1, "size": 5}}


def fresh():
    db.init()
    c = db.conn()
    for t in ("book", "edition", "edition_alias", "series"):
        c.execute(f"DELETE FROM {t}")
    return c


def test_schluessel():
    assert db.series_key("Die drei ???") == "drei???"
    assert db.series_key("Die drei !!!") == "drei!!!"
    assert db.series_key("Die Drei") == "drei" == db.norm("Die drei ???")
    assert db.series_key("Wer ist Kim?") == "weristkim"  # ein einzelnes Satzzeichen zählt nicht


def test_zwei_serien_zwei_fassungen():
    c = fresh()
    for i, (s, q) in enumerate([("Die drei ???", "1"), ("Die drei !!!", "1"), ("Die drei ???", "2")]):
        abs_mod._upsert_item(c, "de", item(i, s, q), None)
    eds = {r["name"]: r["n"] for r in c.execute(
        "SELECT e.name, COUNT(*) n FROM book b JOIN edition e ON e.id=b.edition_id GROUP BY e.id")}
    assert eds == {"Die drei ???": 2, "Die drei !!!": 1}
    assert c.execute("SELECT COUNT(*) FROM series").fetchone()[0] == 2


def test_alte_zusammengelegte_serie_wird_getrennt():
    c = fresh()
    sid = c.execute("INSERT INTO series(name, norm) VALUES('Die drei ???', 'drei')").lastrowid
    eid = c.execute("INSERT INTO edition(series_id, lang, name, norm) VALUES(?, 'de', 'Die drei ???', 'drei')", (sid,)).lastrowid
    c.execute("INSERT INTO edition(series_id, lang, name, norm, link_source, variant) VALUES(?, 'de', 'Die drei ???', 'drei~x', 'variant', 'X')", (sid,))
    for i, (s, q) in enumerate([("Die drei ???", "1"), ("Die drei !!!", "1")]):
        c.execute("INSERT INTO book(edition_id, lang, title, abs_item_id, owned) VALUES(?, 'de', ?, ?, 1)", (eid, f"{s} {q}", f"abs-{i}"))
    db.init()
    assert {r["norm"] for r in c.execute("SELECT norm FROM edition")} == {"drei???", "drei???~x"}
    assert c.execute("SELECT norm FROM series").fetchone()[0] == "drei???"
    db.init()  # zweimal ausgeführt ändert nichts
    assert c.execute("SELECT norm FROM edition WHERE id=?", (eid,)).fetchone()[0] == "drei???"
    for i, (s, q) in enumerate([("Die drei ???", "1"), ("Die drei !!!", "1")]):
        abs_mod._upsert_item(c, "de", item(i, s, q), None)
    assert [r["name"] for r in c.execute("SELECT e.name FROM book b JOIN edition e ON e.id=b.edition_id ORDER BY b.abs_item_id")] \
        == ["Die drei ???", "Die drei !!!"]
