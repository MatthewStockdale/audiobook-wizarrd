"""Mitlesen: Text des EPUB in Lesereihenfolge, ohne Titelei und Skripte."""
import gzip
import json
import zipfile

from fastapi.testclient import TestClient

from abw import api, config, db, readalong

CONTAINER = """<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>"""
OPF = """<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"><metadata/><manifest>
<item id="t" href="title.xhtml"/><item id="c1" href="Text/ch%201.xhtml"/><item id="c2" href="Text/ch2.xhtml"/><item id="n" href="notes.xhtml"/>
</manifest><spine><itemref idref="t"/><itemref idref="c2"/><itemref idref="c1"/><itemref idref="n" linear="no"/></spine></package>"""
CH1 = """<html xmlns="http://www.w3.org/1999/xhtml"><head><title>x</title><style>p {}</style></head><body>
<h1>Chapter One</h1><p>The   sky was<br/>grey&#160;and the wind
 was cold over the hills.</p><script>alert(1)</script><p>Logen ran, and ran, and kept on running.</p></body></html>"""
CH2 = """<html><body><h2>Prologue</h2><div><p>Before it all began there was a long silence in the north.</p></div></body></html>"""


def _epub(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr("OEBPS/content.opf", OPF)
        z.writestr("OEBPS/title.xhtml", "<html><body><p>Titel</p></body></html>")
        z.writestr("OEBPS/Text/ch 1.xhtml", CH1)
        z.writestr("OEBPS/Text/ch2.xhtml", CH2)
        z.writestr("OEBPS/notes.xhtml", "<html><body><p>" + "Anmerkung " * 20 + "</p></body></html>")


def test_abschnitte_in_lesereihenfolge(tmp_path):
    _epub(tmp_path / "b.epub")
    parts = readalong.sections(tmp_path / "b.epub")
    assert [p["title"] for p in parts] == ["Prologue", "Chapter One"]
    assert parts[1]["text"] == ("Chapter One\nThe sky was grey and the wind was cold over the hills.\n"
                                "Logen ran, and ran, and kept on running.")


def test_kopiergeschuetzt(tmp_path):
    _epub(tmp_path / "b.epub")
    with zipfile.ZipFile(tmp_path / "b.epub", "a") as z:
        z.writestr("META-INF/rights.xml", "<rights/>")
    try:
        readalong.sections(tmp_path / "b.epub")
        assert False
    except ValueError as exc:
        assert "kopiergeschützt" in str(exc)


def test_endpunkt(tmp_path, monkeypatch):
    db.init()
    c = db.conn()
    c.execute("DELETE FROM book")
    (tmp_path / "en" / "Serie" / "Band 1").mkdir(parents=True)
    (tmp_path / "en" / "Serie" / "Band 2").mkdir(parents=True)
    _epub(tmp_path / "en" / "Serie" / "Band 1" / "Band 1.epub")
    monkeypatch.setitem(config.LIBRARY_ROOT, "en", tmp_path / "en")
    with_epub = c.execute("INSERT INTO book(lang, title, owned, abs_item_id, rel_path, epub) VALUES('en','Band 1',1,'i1','Serie/Band 1',1)").lastrowid
    without = c.execute("INSERT INTO book(lang, title, owned, abs_item_id, rel_path, epub) VALUES('en','Band 2',1,'i2','Serie/Band 2',0)").lastrowid
    client = TestClient(api.app)
    r = client.get(f"/api/player/book/{with_epub}/ebook-text", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    data = r.json()
    assert data["lang"] == "en" and [s["title"] for s in data["sections"]] == ["Prologue", "Chapter One"]
    raw = client.get(f"/api/player/book/{with_epub}/ebook-text", headers={"Accept-Encoding": "identity"})
    assert json.loads(raw.content) == data and len(gzip.compress(raw.content)) < len(raw.content)
    assert client.get(f"/api/player/book/{without}/ebook-text").status_code == 404
    assert client.get("/api/player/book/999999/ebook-text").status_code == 404


def test_mitlesen_auch_fuer_benutzer():
    from abw import api
    assert api.USER_READ.match("/api/player/book/5/ebook-text")
