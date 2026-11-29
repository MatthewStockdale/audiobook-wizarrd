"""Mitlesen: der Text des EPUB im Buchordner, als Abschnitte in Lesereihenfolge. Die App erkennt das Gesprochene
selbst (Spracherkennung im Gerät) und sucht es in diesem Text; der Server liefert nur den Text."""
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

from fastapi import HTTPException

from . import config, db

MAX_ENTRY = 10_000_000  # eine Datei im EPUB, entpackt
MAX_TOTAL = 80_000_000  # alle gelesenen Dateien zusammen
MAX_TEXT = 12_000_000  # Zeichen Buchtext
MIN_SECTION = 40  # kürzere Abschnitte (Titelei, leere Seiten) fallen weg
BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "section", "article", "tr", "dd", "dt",
         "pre", "figcaption", "header", "footer", "aside", "table", "ul", "ol", "hr", "body"}
HEADING = {"h1", "h2", "h3"}
SKIP = {"script", "style", "head", "title", "svg", "math", "noscript", "rt", "rp"}
SPACE = re.compile(r"[ \t\r\f\v  -​  　]+")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


class _Text(HTMLParser):
    """Fliesstext einer XHTML-Datei: ein Absatz pro Blockelement, Überschrift getrennt gemerkt."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self.heading = ""
        self.cur: list[str] = []
        self.skip = 0
        self.in_heading = 0
        self.head_buf: list[str] = []

    def _flush(self):
        text = SPACE.sub(" ", "".join(self.cur)).strip()
        if text:
            self.blocks.append(text)
        self.cur = []

    def handle_starttag(self, tag, attrs):
        tag = _local(tag)
        if tag in SKIP:
            self.skip += 1
        elif tag == "br":
            self.cur.append(" ")
        elif tag in BLOCK:
            self._flush()
        if tag in HEADING:
            self.in_heading += 1

    def handle_startendtag(self, tag, attrs):
        tag = _local(tag)
        if tag == "br":
            self.cur.append(" ")
        elif tag in BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        tag = _local(tag)
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK:
            self._flush()
        if tag in HEADING and self.in_heading:
            self.in_heading -= 1
            if not self.heading:
                self.heading = SPACE.sub(" ", "".join(self.head_buf)).strip()[:200]

    def handle_data(self, data):
        if self.skip:
            return
        self.cur.append(data.replace("\n", " "))
        if self.in_heading and not self.heading:
            self.head_buf.append(data)


def _xml(z: zipfile.ZipFile, name: str) -> ET.Element:
    if z.getinfo(name).file_size > 5_000_000:
        raise ValueError("Das EPUB ist beschädigt")
    raw = z.read(name)
    if b"<!ENTITY" in raw.upper():
        raise ValueError("Das EPUB ist beschädigt")
    return ET.fromstring(raw)


def sections(path: Path) -> list[dict]:
    """Abschnitte [{title, text}] in der Reihenfolge des Spine. Absätze im Text sind durch \\n getrennt."""
    if not zipfile.is_zipfile(path):
        raise ValueError("Die Datei ist kein EPUB")
    out, total, chars = [], 0, 0
    with zipfile.ZipFile(path) as z:
        if "META-INF/rights.xml" in z.namelist() or "META-INF/license.lcpl" in z.namelist():
            raise ValueError("Das EPUB ist kopiergeschützt")
        try:
            root = next(e.get("full-path") for e in _xml(z, "META-INF/container.xml").iter() if _local(e.tag) == "rootfile")
            opf = _xml(z, root)
        except (KeyError, StopIteration, ET.ParseError):
            raise ValueError("Das EPUB ist beschädigt (Inhaltsangabe fehlt)")
        base = posixpath.dirname(root)
        manifest = {e.get("id"): e.get("href") for e in opf.iter() if _local(e.tag) == "item" and e.get("href")}
        names = set(z.namelist())
        for ref in (e for e in opf.iter() if _local(e.tag) == "itemref"):
            if ref.get("linear") == "no" or ref.get("idref") not in manifest:
                continue
            name = posixpath.normpath(posixpath.join(base, unquote(manifest[ref.get("idref")].split("#")[0])))
            if name.startswith("../") or name not in names:
                continue
            size = z.getinfo(name).file_size
            total += size
            if size > MAX_ENTRY or total > MAX_TOTAL:
                raise ValueError("Das EPUB ist zu gross")
            parser = _Text()
            parser.feed(z.read(name).decode("utf-8", "replace"))
            parser.close()
            parser._flush()
            text = "\n".join(parser.blocks)
            if len(text) < MIN_SECTION:
                continue
            chars += len(text)
            if chars > MAX_TEXT:
                raise ValueError("Das EPUB ist zu gross")
            out.append({"title": parser.heading or parser.blocks[0][:80], "text": text})
    return out


def epub_path(book) -> Path | None:
    """Das EPUB im Ordner des Hörbuchs (bei mehreren das grösste), oder None."""
    folder = (config.LIBRARY_ROOT[book["lang"]] / book["rel_path"]).resolve()
    if folder.is_file():
        return folder if folder.suffix.lower() == ".epub" else None
    try:
        found = [p for p in folder.iterdir() if p.suffix.lower() == ".epub" and p.is_file()]
    except OSError:
        return None
    return max(found, key=lambda p: p.stat().st_size) if found else None


def book_text(book_id: int) -> dict:
    row = db.conn().execute("SELECT id, lang, rel_path, epub FROM book WHERE id=? AND owned=1", (book_id,)).fetchone()
    if not row or not row["rel_path"]:
        raise HTTPException(404, "Hörbuch nicht im Bestand")
    path = epub_path(row)
    if path is None:
        raise HTTPException(404, "Zu diesem Hörbuch liegt kein E-Book im Ordner")
    try:
        parts = sections(path)
    except (ValueError, OSError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise HTTPException(422, str(exc) if isinstance(exc, ValueError) else "Das EPUB lässt sich nicht lesen")
    if not parts:
        raise HTTPException(422, "Das EPUB enthält keinen lesbaren Text")
    return {"book_id": row["id"], "lang": row["lang"], "version": int(path.stat().st_mtime), "sections": parts}
