from abw import asinmatch


def _cand(**kw):
    p = {"asin": "B000000001", "title": "The Way of Kings", "language": "english", "authors": [{"name": "Brandon Sanderson"}],
         "narrators": [{"name": "Michael Kramer"}, {"name": "Kate Reading"}], "series": [{"title": "The Stormlight Archive", "sequence": "1"}],
         "runtime_length_min": 2735}
    p.update(kw)
    return p


BOOK = {"lang": "en", "title": "The Way of Kings", "author": "Brandon Sanderson", "narrator": "Michael Kramer, Kate Reading",
        "seq": 1.0, "runtime_min": 2736}


def test_passende_ausgabe_ist_sicher():
    best = asinmatch.score(BOOK, _cand())
    assert best[0] >= asinmatch.SURE
    assert asinmatch.sure(best, None)


def test_gekuerzte_ausgabe_faellt_an_der_laufzeit_durch():
    full, short = asinmatch.score(BOOK, _cand()), asinmatch.score(BOOK, _cand(runtime_length_min=900))
    assert full[0] - short[0] >= asinmatch.MARGIN
    assert not asinmatch.sure(short, full)


def test_andere_sprache_oder_autor_scheidet_aus():
    assert asinmatch.score(BOOK, _cand(language="german"))[0] == -99
    assert asinmatch.score(BOOK, _cand(authors=[{"name": "Someone Else"}]))[0] == -99


def test_knapper_abstand_ist_nur_vorschlag():
    a = asinmatch.score(BOOK, _cand())
    b = asinmatch.score(BOOK, _cand(asin="B000000002", runtime_length_min=2740))
    assert not asinmatch.sure(a, b)


def test_kapitel_mit_intro_verschoben():
    theirs = [0, 600, 1500, 2400, 3300]
    own = [0, 32, 632, 1532, 2432, 3332]  # Datei mit 32 s Intro vorne
    assert asinmatch.chapter_match(own, theirs) == 1.0
    assert asinmatch.chapter_match([0, 400, 900, 2000], theirs) < 0.5
    assert asinmatch.chapter_match([0], theirs) is None


def test_kapitel_entscheiden_bei_gleicher_laufzeit():
    a = asinmatch.score(BOOK, _cand(), chap=1.0)
    b = asinmatch.score(BOOK, _cand(asin="B000000002"), chap=0.1)
    assert asinmatch.sure(a, b)


# ---------- Aufgabe, Übernehmen, Zurücknehmen ----------

import pytest  # noqa: E402

from abw import abs as abs_mod  # noqa: E402
from abw import db  # noqa: E402


class FakeHttp:
    calls: list = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def _r(self, data):
        return type("R", (), {"status_code": 200, "raise_for_status": lambda s: s, "json": lambda s: data})()

    def get(self, path, **kw):
        return self._r({"media": {"chapters": [], "metadata": {"series": [{"name": "Stormlight", "sequence": "1"}]}}})

    def post(self, path, json=None):
        self.calls.append(("post", path, json))
        return self._r({"updated": True})

    def patch(self, path, json=None):
        self.calls.append(("patch", path, json))
        return self._r({"updated": True})


@pytest.fixture
def lib(monkeypatch):
    db.init()
    c = db.conn()
    for t in ("asin_check", "book"):
        c.execute(f"DELETE FROM {t}")
    FakeHttp.calls = []
    monkeypatch.setattr(abs_mod, "_client", lambda: FakeHttp())
    db.set_setting("auto_asin", "1")

    def add(asin, title="The Way of Kings", runtime=2736, item="li1"):
        return c.execute("INSERT INTO book(lang, asin, title, author, narrator, seq, runtime_min, abs_item_id, owned)"
                         " VALUES('en',?,?,'Brandon Sanderson','Michael Kramer, Kate Reading',1,?,?,1)", (asin, title, runtime, item)).lastrowid
    return c, add


def _catalog(monkeypatch, products):
    from abw import audible
    monkeypatch.setattr(asinmatch, "_search", lambda lang, book, wide=False: [] if wide else products)
    monkeypatch.setattr(audible, "products", lambda lang, asins: [p for p in products if p["asin"] in asins])


def test_fehlende_asin_wird_bei_sicherem_treffer_gesetzt_und_laesst_sich_zuruecknehmen(lib, monkeypatch):
    c, add = lib
    bid = add("0")
    _catalog(monkeypatch, [_cand()])
    assert "1 ASIN gesetzt" in asinmatch.auto()
    assert ("patch", "/api/items/li1/media", {"metadata": {"asin": "B000000001"}}) in FakeHttp.calls
    assert c.execute("SELECT asin FROM book WHERE id=?", (bid,)).fetchone()[0] == "B000000001"
    assert asinmatch.overview()["set"][0]["book_id"] == bid
    asinmatch.auto()  # schon geprüft: nichts mehr zu tun
    assert len([x for x in FakeHttp.calls if x[0] == "patch"]) == 1
    asinmatch.undo(bid)
    assert FakeHttp.calls[-1] == ("patch", "/api/items/li1/media", {"metadata": {"asin": "0"}})
    assert c.execute("SELECT state FROM asin_check WHERE book_id=?", (bid,)).fetchone()[0] == "undone"
    asinmatch.auto()  # zurückgenommen: wird nicht wieder gesetzt
    assert len([x for x in FakeHttp.calls if x[0] == "patch"]) == 2


def test_vorhandene_asin_wird_nur_gemeldet(lib, monkeypatch):
    c, add = lib
    bid = add("B0ABRIDGED")
    _catalog(monkeypatch, [_cand(), _cand(asin="B0ABRIDGED", runtime_length_min=900, narrators=[{"name": "Other"}])])
    asinmatch.auto()
    assert not FakeHttp.calls  # nichts geschrieben
    rep = asinmatch.overview()["report"]
    assert rep[0]["book_id"] == bid and rep[0]["best"] == "B000000001" and rep[0]["asin_min"] == 900
    assert asinmatch.apply(bid) == "ASIN B000000001 übernommen"
    assert FakeHttp.calls[0][0] == "post" and FakeHttp.calls[0][2]["asin"] == "B000000001"
    assert FakeHttp.calls[1] == ("patch", "/api/items/li1/media", {"metadata": {"series": [{"name": "Stormlight", "sequence": "1"}], "asin": "B000000001"}})
    assert c.execute("SELECT state FROM asin_check WHERE book_id=?", (bid,)).fetchone()[0] == "applied"


def test_behalten_meldet_erst_nach_aenderung_wieder(lib, monkeypatch):
    c, add = lib
    bid = add("B0ABRIDGED")
    _catalog(monkeypatch, [_cand(), _cand(asin="B0ABRIDGED", runtime_length_min=900)])
    asinmatch.auto()
    asinmatch.dismiss(bid)
    assert asinmatch.overview()["report"] == []
    assert asinmatch.overview()["due"] == 0
    c.execute("UPDATE book SET asin='B0OTHER123' WHERE id=?", (bid,))  # in Audiobookshelf geändert
    assert asinmatch.overview()["due"] == 1


def test_ausgeschaltet_prueft_nichts(lib, monkeypatch):
    c, add = lib
    add("0")
    db.set_setting("auto_asin", "0")
    assert "ausgeschaltet, 1 Bücher" in asinmatch.auto()
