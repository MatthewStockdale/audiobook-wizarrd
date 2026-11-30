"""Seeden und Hardlinks: die Ablage lässt die Torrent-Dateien unverändert, ABW stoppt und räumt dann nichts weg."""
import os

from abw import cleanup, config, db, importer, torrent


def test_hardlink_mit_rueckfall_auf_kopie(tmp_path, monkeypatch):
    src = tmp_path / "a.m4b"
    src.write_bytes(b"x" * 10)
    monkeypatch.setattr(config, "IMPORT_HARDLINK", False)
    importer.place(src, tmp_path / "kopie.m4b")
    assert (tmp_path / "kopie.m4b").stat().st_ino != src.stat().st_ino
    monkeypatch.setattr(config, "IMPORT_HARDLINK", True)
    importer.place(src, tmp_path / "link.m4b")
    assert (tmp_path / "link.m4b").stat().st_ino == src.stat().st_ino

    def kein_link(a, b):
        raise OSError(18, "Invalid cross-device link")
    monkeypatch.setattr(os, "link", kein_link)
    importer.place(src, tmp_path / "rueckfall.m4b")
    assert (tmp_path / "rueckfall.m4b").read_bytes() == b"x" * 10 and (tmp_path / "rueckfall.m4b").stat().st_ino != src.stat().st_ino


def test_vor_dem_einbetten_werden_hardlinks_geloest(tmp_path):
    torrent_file = tmp_path / "t.m4b"
    torrent_file.write_bytes(b"original")
    book = tmp_path / "buch"
    book.mkdir()
    os.link(torrent_file, book / "t.m4b")
    assert importer.separate(book) == 1
    (book / "t.m4b").write_bytes(b"mit tags")  # Audiobookshelf schreibt in dieselbe Datei
    assert torrent_file.read_bytes() == b"original" and (book / "t.m4b").stat().st_nlink == 1
    assert importer.separate(book) == 0


class FakeQbit:
    def __init__(self, t):
        self.t, self.stopped = t, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def by_tag(self, marker):
        return self.t if self.t and self.t["tags"] == marker else None

    def stop(self, h):
        self.stopped.append(h)


def test_fertiger_torrent_seedet_weiter_nur_wenn_eingeschaltet(monkeypatch):
    from abw import dlclients
    monkeypatch.setattr(dlclients, "torrent_client", lambda: "qbittorrent")
    q = FakeQbit({"hash": "h1", "tags": "abw-1-x", "progress": 1, "state": "uploading", "added_on": 0})
    monkeypatch.setattr(torrent, "Qbit", lambda: q)
    rows = [{"id": 1, "marker": "abw-1-x"}]
    monkeypatch.setattr(config, "TORRENT_SEED", False)
    assert torrent.status(rows)[1]["state"] == "arrived" and q.stopped == ["h1"]
    monkeypatch.setattr(config, "TORRENT_SEED", True)
    assert torrent.status(rows)[1]["state"] == "arrived" and q.stopped == ["h1"]  # kein zweiter Stopp


def test_aufraeumen_laesst_seedende_torrents_dem_client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "USENET_COMPLETE_ROOT", tmp_path / "usenet")
    monkeypatch.setattr(config, "TORRENT_COMPLETE_ROOT", tmp_path)
    db.init()
    c = db.conn()
    c.execute("DELETE FROM download")
    for marker in ("abw-1-seedet", "abw-2-entfernt"):
        (tmp_path / marker).mkdir()
        c.execute("INSERT INTO download(book_id, source, release_title, marker, state, created, updated) VALUES(1,'audiobookbay','R',?,'done','2026','2026')", (marker,))
    q = FakeQbit({"hash": "h1", "tags": "abw-1-seedet"})
    monkeypatch.setattr(torrent, "Qbit", lambda: q)
    from abw import dlclients
    monkeypatch.setattr(dlclients, "torrent_client", lambda: "qbittorrent")
    monkeypatch.setattr(config, "TORRENT_SEED", True)
    assert {x["marker"] for x in cleanup.candidates()} == {"abw-2-entfernt"}
    monkeypatch.setattr(config, "TORRENT_SEED", False)
    assert {x["marker"] for x in cleanup.candidates()} == {"abw-1-seedet", "abw-2-entfernt"}
    c.execute("DELETE FROM download")
