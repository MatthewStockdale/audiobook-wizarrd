"""Weitere Kataloge: Bände, die Audible nicht führt, kommen als fehlend dazu; der Audible-Abgleich löscht sie nicht und
übernimmt sie, sobald Audible den Band führt."""
from abw import audible, config, db, fallback


def child(asin, seq, date="2024-01-01"):
    return {"asin": asin, "sequence": seq, "title": f"Drachen {seq}", "subtitle": None, "author": "Autor A", "narrator": "N",
            "release_date": date, "runtime_min": 500, "cover_url": None, "language": "english", "content_type": "Product", "format_type": "unabridged"}


def setup(audible_asin="SER"):
    db.init()
    c = db.conn()
    for t in ("book", "edition", "series", "notification", "cache"):
        c.execute(f"DELETE FROM {t}")
    sid = c.execute("INSERT INTO series(name, norm) VALUES('Drachen','drachen')").lastrowid
    eid = c.execute("INSERT INTO edition(series_id, lang, name, norm, audible_asin, monitored) VALUES(?,?,?,?,?,1)",
                    (sid, "en", "Drachen", "drachen", audible_asin)).lastrowid
    for n in (1, 2):
        c.execute("INSERT INTO book(edition_id, lang, asin, title, sequence, seq, owned, abs_item_id, author) VALUES(?,?,?,?,?,?,1,?,?)",
                  (eid, "en", f"A{n}", f"Drachen {n}", str(n), float(n), f"x{n}", "Autor A"))
    return c, eid


def guild_vols(*seqs, author="Autor A"):
    return [{"series": "Drachen", "author": author, "seq": float(s), "title": f"Drachen {s}", "release_date": "2026-11-26",
             "cover_url": None, "narrator": "N", "url": f"https://audiobookguild.com/products/drachen-{s}"} for s in seqs]


def test_neue_baende_nach_dem_letzten_audible_band(monkeypatch):
    c, eid = setup()
    c.execute("INSERT INTO book(edition_id, lang, asin, title, sequence, seq, owned) VALUES(?,?,?,?,?,?,0)", (eid, "en", "A3", "Drachen 3", "3", 3.0))
    monkeypatch.setattr(audible, "_cached", lambda key, h, fetch: guild_vols(1, 2, 3, 4, 5))
    assert fallback.fill_edition(eid, ["guild"]) == 2
    rows = c.execute("SELECT seq, src, src_url, owned FROM book WHERE edition_id=? AND src IS NOT NULL ORDER BY seq", (eid,)).fetchall()
    assert [(r["seq"], r["src"], r["owned"]) for r in rows] == [(4.0, "guild", 0), (5.0, "guild", 0)]
    assert rows[0]["src_url"].endswith("drachen-4")
    # zweiter Lauf: nichts doppelt
    assert fallback.fill_edition(eid, ["guild"]) == 0


def test_fremder_autor_zaehlt_nicht(monkeypatch):
    c, eid = setup()
    monkeypatch.setattr(audible, "_cached", lambda key, h, fetch: guild_vols(3, author="Jemand Anders"))
    assert fallback.fill_edition(eid, ["guild"]) == 0


def test_ohne_audible_serie_auch_luecken(monkeypatch):
    c, eid = setup(audible_asin=None)
    c.execute("DELETE FROM book WHERE seq=1")
    monkeypatch.setattr(audible, "_cached", lambda key, h, fetch: guild_vols(1, 2, 3))
    assert fallback.fill_edition(eid, ["guild"]) == 2
    assert {r["seq"] for r in c.execute("SELECT seq FROM book WHERE src='guild'")} == {1.0, 3.0}


def test_vordere_quelle_gewinnt_und_hardcover_ohne_hoerbuch_ist_angekuendigt(monkeypatch):
    c, eid = setup()
    monkeypatch.setattr(audible, "_cached", lambda key, h, fetch: guild_vols(1, 2, 3))
    monkeypatch.setattr(fallback, "hardcover", lambda ed, authors: [
        {"seq": 2.0, "title": "Drachen 2", "release_date": "2025-01-01", "src_date": "2024-12-01", "cover_url": None, "author": "Autor A", "url": None},
        {"seq": 3.0, "title": "Drachen 3", "release_date": fallback.OPEN_DATE, "src_date": "2026-09-25", "cover_url": None, "author": "Autor A", "url": None},
        {"seq": 4.0, "title": "Drachen 4", "release_date": fallback.OPEN_DATE, "src_date": "2026-12-20", "cover_url": None, "author": "Autor A", "url": None}])
    monkeypatch.setitem(fallback.SOURCES, "hardcover", fallback.hardcover)
    assert fallback.fill_edition(eid, ["hardcover", "guild"]) == 2
    rows = {r["seq"]: r for r in c.execute("SELECT seq, src, release_date, src_date FROM book WHERE src IS NOT NULL")}
    assert rows[3.0]["src"] == "guild" and rows[3.0]["release_date"] == "2026-11-26"
    assert rows[4.0]["src"] == "hardcover" and rows[4.0]["release_date"] == fallback.OPEN_DATE and rows[4.0]["src_date"] == "2026-12-20"


def test_quelle_nicht_erreichbar_die_anderen_zaehlen(monkeypatch):
    c, eid = setup()
    def boom(ed, authors):
        raise RuntimeError("weg")
    monkeypatch.setitem(fallback.SOURCES, "audiosilo", boom)
    monkeypatch.setattr(audible, "_cached", lambda key, h, fetch: guild_vols(2, 3))
    assert fallback.fill_edition(eid, ["audiosilo", "guild"]) == 1


def test_audible_abgleich_behaelt_und_uebernimmt_katalogband(monkeypatch):
    c, eid = setup()
    monkeypatch.setattr(audible, "_cached", lambda key, h, fetch: guild_vols(1, 2, 3, 4))
    fallback.fill_edition(eid, ["guild"])
    ed = c.execute("SELECT * FROM edition WHERE id=?", (eid,)).fetchone()
    # Audible führt nur die Bände 1 und 2: die Katalogbände bleiben
    audible._merge(c, ed, "SER", [child("A1", "1"), child("A2", "2")])
    assert {r["seq"] for r in c.execute("SELECT seq FROM book WHERE src='guild'")} == {3.0, 4.0}
    # Audible führt jetzt Band 3: derselbe Eintrag wird zum Audible-Band
    gid = c.execute("SELECT id FROM book WHERE seq=3").fetchone()["id"]
    audible._merge(c, ed, "SER", [child("A1", "1"), child("A2", "2"), child("A3", "3")])
    r = c.execute("SELECT id, asin, src, src_url FROM book WHERE seq=3").fetchall()
    assert len(r) == 1 and r[0]["id"] == gid and r[0]["asin"] == "A3" and r[0]["src"] is None and r[0]["src_url"] is None


def test_guild_bandnummer_aus_artikelnummer():
    assert fallback._guild_seq({"variants": [{"sku": "VikingRuneSmith-b06-Audio"}]}) == 6.0
    assert fallback._guild_seq({"variants": [{"sku": "Soulstone-B03-audiobook"}]}) == 3.0
    assert fallback._guild_seq({"variants": [{"sku": "FateofWizardoms-BOX02-audiobook"}]}) is None


def test_ohne_eingeschaltete_kataloge(monkeypatch):
    db.init()
    monkeypatch.setattr(config, "FALLBACK_GUILD", False)
    monkeypatch.setattr(config, "FALLBACK_AUDIOSILO", False)
    monkeypatch.setattr(fallback, "hardcover_token", lambda: "")
    assert fallback.sync() == "Keine weiteren Kataloge eingeschaltet"


def test_gedrosselter_shop_wird_eine_stunde_ausgelassen(monkeypatch):
    c, eid = setup()
    calls = []
    def throttled(key, h, fetch):
        calls.append(key)
        raise RuntimeError("429")
    monkeypatch.setattr(audible, "_cached", throttled)
    monkeypatch.setitem(fallback._GUILD_DOWN, "until", 0.0)
    assert fallback.fill_edition(eid, ["guild"]) == 0
    assert fallback.fill_edition(eid, ["guild"]) == 0
    assert calls == ["guild:catalog"]  # zweite Serie fragt nicht erneut


def test_andere_zaehlung_novellen_und_hoerspiele_fallen_weg(monkeypatch):
    c, eid = setup()
    other = [{"series": "Drachen", "author": "Autor A", "seq": float(n), "title": t, "release_date": "2020-01-01", "cover_url": None,
              "narrator": None, "url": None} for n, t in ((1, "Vorgeschichte"), (2, "Die Jugend"), (3, "Drachen 1"))]
    monkeypatch.setattr(audible, "_cached", lambda key, h, fetch: other)
    assert fallback.fill_edition(eid, ["guild"]) == 0  # Band 1 und 2 heissen dort anders: andere Zählung
    extra = guild_vols(1, 2) + [{**guild_vols(3)[0], "seq": 2.5}, {**guild_vols(4)[0], "title": "Drachen 4 [Dramatized Adaptation]"}]
    monkeypatch.setattr(audible, "_cached", lambda key, h, fetch: extra)
    assert fallback.fill_edition(eid, ["guild"]) == 0


def test_audiosilo_nur_ohne_audible_serie():
    c, eid = setup()
    ed = dict(c.execute("SELECT * FROM edition WHERE id=?", (eid,)).fetchone())
    assert fallback.audiosilo(ed, {db.norm("Autor A")}) == []


def test_hardcover_alte_buecher_und_fremde_schrift(monkeypatch):
    from datetime import date, timedelta
    c, eid = setup()
    old = (date.today() - timedelta(days=1000)).isoformat()
    soon = (date.today() + timedelta(days=30)).isoformat()
    def book(pos, title, rel, audio=None):
        return {"position": pos, "book": {"title": title, "slug": f"b{pos}", "release_date": rel, "compilation": False, "image": None,
                                          "contributions": [{"author": {"name": "Autor A"}}], "default_audio_edition": {"release_date": audio} if audio else None}}
    data = {"series": [{"name": "Drachen", "author": {"name": "Autor A"}, "book_series": [
        book(1, "Drachen 1", "2020-01-01", "2020-02-01"), book(2, "Drachen 2", "2021-01-01", "2021-02-01"),
        book(3, "Drachen 3", old), book(4, "ドラゴン 4", soon), book(5, "Drachen 5", soon)]}]}
    monkeypatch.setattr(fallback, "_hc", lambda q, v, token=None: data)
    ed = dict(c.execute("SELECT * FROM edition WHERE id=?", (eid,)).fetchone())
    vols, ok = fallback.volumes(ed, {db.norm("Autor A")}, ["hardcover"], {1.0: "Drachen 1", 2.0: "Drachen 2"})
    assert ok and sorted(vols) == [1.0, 2.0, 5.0]
    assert vols[5.0]["release_date"] == fallback.OPEN_DATE and vols[5.0]["src_date"] == soon
