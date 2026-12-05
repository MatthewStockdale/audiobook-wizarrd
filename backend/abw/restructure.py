"""Ordnerstruktur prüfen: Liegen die Bücher aus Audiobookshelf so, wie das eingestellte Schema es verlangt?

Abweichungen erscheinen als Vorschlag alt → neu. Umsetzen verschiebt den Buchordner mit einem einzigen rename im selben
Dateisystem und meldet eine Datei des neuen Ordners dem Ordner-Wächter von Audiobookshelf. Audiobookshelf erkennt das Buch
am Inode wieder und ändert nur den Pfad: Element-ID, Hörfortschritt, Lesezeichen, Sammlungen und Metadaten bleiben.
Hardlinks bleiben Hardlinks (ein Torrent seedet weiter aus seinem eigenen Ordner). Kopiert oder gelöscht wird nichts;
jeder Umzug lässt sich zurücknehmen."""
import os
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import httpx

from . import abs as abs_mod
from . import config, db, folders, importer, libraries

ACTIVE = ("queued", "downloading", "arrived", "verified", "review", "imported")
PER_BATCH = 25
WAIT = 20  # Sekunden, die ABW auf die Meldung von Audiobookshelf wartet
LIST_LIMIT = 300


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(rel: str) -> str:
    return unicodedata.normalize("NFC", rel or "").strip("/")


def _parts(rel: str) -> list[str]:
    """Ordnerteile wie das Schema sie schreibt: «Die drei ???» und «Die drei» gelten als gleich, ebenso «Tot.» und «Tot»."""
    return [folders.clean(x).casefold() for x in _norm(rel).split("/") if x]


def _books(c, book_id: int | None = None) -> list[dict]:
    sql = ("SELECT b.*, e.name series FROM book b LEFT JOIN edition e ON e.id=b.edition_id"
           " WHERE b.owned=1 AND b.rel_path IS NOT NULL AND b.abs_item_id IS NOT NULL")
    return [dict(r) for r in c.execute(sql + (" AND b.id=?" if book_id else ""), (book_id,) if book_id else ())]


def want_rel(book: dict) -> str:
    """Ort des Buchs allein nach dem Schema, relativ zur Bibliothek."""
    series_dir, name = importer.target_rel(book, fit_existing=False)
    return _norm(str(Path(series_dir) / name) if series_dir not in ("", ".") else name)


def _check(c, books: list[dict]) -> list[dict]:
    """Vorschläge mit Hindernissen. Ein Hindernis heisst: nicht mit einem Klick umsetzbar."""
    key = lambda b: (libraries.lib_of(b), b["lang"])
    by_place: dict[tuple, list[int]] = {}
    for b in _books(c):  # alle Bücher im Bestand, auch wenn nur eines geprüft wird
        by_place.setdefault((*key(b), _norm(b["rel_path"])), []).append(b["id"])
    busy = {r[0] for r in c.execute(f"SELECT book_id FROM download WHERE state IN ({','.join('?' * len(ACTIVE))})", ACTIVE)}
    out = []
    wanted: dict[tuple, list[dict]] = {}
    for b in books:
        cur = _norm(b["rel_path"])
        try:
            want = want_rel(b)
        except Exception as exc:  # Schema passt nicht zu den Angaben des Buchs
            want, problems = "", [f"Kein Ziel nach dem Schema: {exc}"]
        else:
            problems = []
        if want == cur or (want and _parts(want) == _parts(cur)):
            continue
        lib, lang = key(b)
        if len(by_place.get((lib, lang, cur), [])) > 1:
            problems.append("Mehrere Bücher teilen sich diesen Ordner")
        if any(p[0] == lib and p[1] == lang and p[2].startswith(cur + "/") for p in by_place):
            problems.append("Im Ordner liegen weitere Bücher")
        if want and (want.startswith(cur + "/") or cur.startswith(want + "/")):
            problems.append("Der neue Ordner läge im bisherigen oder umgekehrt")
        if want and (lib, lang, want) in by_place:
            problems.append("Am Ziel liegt schon ein anderes Buch")
        if b["id"] in busy:
            problems.append("Für dieses Buch läuft gerade ein Download oder eine Ablage")
        p = {"book_id": b["id"], "title": b["title"], "author": abs_mod.primary_author(b.get("author")), "lang": b["lang"],
             "series": b.get("series"), "sequence": b.get("sequence"), "series_id": None, "edition_id": b.get("edition_id"),
             "from": cur, "to": want, "problems": problems, "_lib": lib,
             # «group»: auch der Ordner der Serie oder des Autors ändert sich, nicht nur der Buchordner
             "kind": "group" if want and _parts(want)[:-1] != _parts(cur)[:-1] else "name"}
        out.append(p)
        if want:
            wanted.setdefault((lib, lang, want), []).append(p)
    for group in wanted.values():
        if len(group) > 1:
            for p in group:
                p["problems"].append("Ein anderes Buch bekäme denselben Ordner")
    return out


def overview(limit: int = LIST_LIMIT) -> dict:
    c = db.conn()
    books = _books(c)
    props = _check(c, books)
    eds = {r["id"]: r["series_id"] for r in c.execute("SELECT id, series_id FROM edition")}
    for p in props:
        p["series_id"] = eds.get(p["edition_id"])
        p.pop("_lib", None)
    props.sort(key=lambda p: (bool(p["problems"]), (p["series"] or p["author"] or "").lower(), p["from"].lower()))
    ready = [p for p in props if not p["problems"]]
    kinds = {k: sum(1 for p in ready if p["kind"] == k) for k in ("name", "group")}
    blocked = [p for p in props if p["problems"]]
    moved = [dict(r) for r in c.execute(
        "SELECT m.id, m.book_id, m.old_rel, m.new_rel, m.moved_at, m.abs_ok, b.title, b.lang FROM folder_move m"
        " LEFT JOIN book b ON b.id=m.book_id WHERE m.undone_at IS NULL ORDER BY m.id DESC LIMIT ?", (limit,))]
    return {"scheme_series": config.FOLDER_SERIES, "scheme_single": config.FOLDER_SINGLE, "total": len(books),
            "fits": len(books) - len(props), "ready_count": len(ready), "kinds": kinds, "blocked_count": len(blocked),
            "ready": ready[:limit], "blocked": blocked[:limit], "moved": moved}


def _abs_item(http: httpx.Client, item_id: str) -> dict:
    return http.get(f"/api/items/{item_id}").raise_for_status().json()


def _same_fs(src: Path, dst: Path) -> bool:
    probe = dst
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return os.stat(src).st_dev == os.stat(probe).st_dev


def _prune(folder: Path, root: Path) -> None:
    """Leer gewordene Ordner über dem alten Ort entfernen, bis zur Bibliothek (nur ganz leere)."""
    for p in [folder, *folder.parents]:
        if p == root or not p.is_relative_to(root):
            break
        try:
            p.rmdir()
        except OSError:
            break


def _essentials(meta: dict) -> dict:
    """Titel, Untertitel, Autoren und Serien eines Audiobookshelf-Elements in der Form, die PATCH …/media annimmt."""
    return {"title": meta.get("title"), "subtitle": meta.get("subtitle"),
            "authors": [{"name": a.get("name")} for a in meta.get("authors") or []],
            "series": [{"name": x.get("name"), "sequence": x.get("sequence")} for x in meta.get("series") or []]}


def _move(book: dict, old_rel: str, new_rel: str) -> dict:
    """Ordner verschieben und Audiobookshelf den neuen Ort melden. Liefert {abs_ok, text}."""
    root = libraries.root(book)
    src, dst = root / old_rel, root / new_rel
    if not root.is_dir():
        raise ValueError("Die Bibliothek ist nicht eingebunden")
    if not src.is_dir():
        raise ValueError("Der bisherige Ordner fehlt (oder ist eine einzelne Datei)")
    if dst.exists():
        raise ValueError("Am Ziel liegt schon ein Ordner; ABW überschreibt nichts")
    if importer.busy(src) or importer.busy(dst):
        raise ValueError("Für dieses Buch läuft gerade eine Ablage")
    if not _same_fs(src, dst):
        raise ValueError("Ziel liegt auf einem anderen Laufwerk; ABW verschiebt nur ohne Kopieren")
    with abs_mod._client() as http:
        before = _abs_item(http, book["abs_item_id"])
        meta = before.get("media", {}).get("metadata", {})
        keep = _essentials(meta)
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.rename(src, dst)
        except OSError as exc:
            _prune(dst.parent, root)
            raise ValueError(f"Verschieben nicht möglich: {exc.strerror or exc}")
        _prune(src.parent, root)
        abs_mod.scan(book["lang"], dst)
        ok = False
        deadline = time.monotonic() + WAIT
        while True:
            try:
                now = _abs_item(http, book["abs_item_id"])
                ok = _norm(now.get("relPath")) == _norm(new_rel)
            except httpx.HTTPError:
                now = None
            if ok or time.monotonic() > deadline:
                break
            time.sleep(2)
        if ok and now is not None:
            # Ohne eigene Metadaten-Datei könnte Audiobookshelf Serie oder Titel aus den neuen Ordnernamen lesen
            if _essentials(now.get("media", {}).get("metadata", {})) != keep:
                http.patch(f"/api/items/{book['abs_item_id']}/media", json={"metadata": keep}).raise_for_status()
    c = db.conn()
    c.execute("UPDATE book SET rel_path=? WHERE id=?", (new_rel, book["id"]))
    c.execute("UPDATE book SET pre_path=? WHERE id=? AND pre_path=?", (new_rel, book["id"], old_rel))
    c.execute("UPDATE download SET imported_to=? WHERE book_id=? AND imported_to=?", (str(dst), book["id"], str(src)))
    text = ("Verschoben; Audiobookshelf führt das Buch unter dem neuen Ordner weiter" if ok else
            "Verschoben; Audiobookshelf meldet den neuen Ort noch nicht, der nächste Bestandsabgleich prüft es")
    return {"abs_ok": ok, "text": text, "src": str(src), "dst": str(dst)}


def _plan_all(c) -> dict[int, dict]:
    """Vorschläge für den ganzen Bestand: ob zwei Bücher denselben Ordner bekämen, zeigt erst der Blick auf alle."""
    return {p["book_id"]: p for p in _check(c, _books(c))}


def move(book_id: int, plan: dict[int, dict] | None = None) -> dict:
    c = db.conn()
    books = _books(c, book_id)
    if not books:
        raise LookupError("Buch nicht im Bestand")
    p = (plan if plan is not None else _plan_all(c)).get(book_id)
    if not p:
        return {"text": "Das Buch liegt schon nach dem Schema"}
    if p["problems"]:
        raise ValueError(p["problems"][0])
    r = _move(books[0], p["from"], p["to"])
    c.execute("INSERT INTO folder_move(book_id, old_rel, new_rel, moved_at, abs_ok) VALUES(?,?,?,?,?)",
              (book_id, p["from"], p["to"], _now(), int(r["abs_ok"])))
    return {"text": r["text"], "abs_ok": r["abs_ok"]}


def move_many(book_ids: list[int]) -> dict:
    done, failed = 0, []
    plan = _plan_all(db.conn())
    for bid in book_ids[:PER_BATCH]:
        try:
            move(bid, plan)
            done += 1
        except (ValueError, LookupError, OSError, httpx.HTTPError) as exc:
            failed.append({"book_id": bid, "error": str(exc)})
    text = f"{done} verschoben, {len(failed)} nicht: {failed[0]['error']}" if failed else f"{done} verschoben"
    return {"text": text, "done": done, "failed": failed}


def undo(move_id: int) -> dict:
    c = db.conn()
    m = c.execute("SELECT * FROM folder_move WHERE id=? AND undone_at IS NULL", (move_id,)).fetchone()
    if not m:
        raise LookupError("Umzug nicht gefunden oder schon zurückgenommen")
    books = _books(c, m["book_id"])
    if not books:
        raise LookupError("Buch nicht mehr im Bestand")
    if _norm(books[0]["rel_path"]) != _norm(m["new_rel"]):
        raise ValueError("Das Buch liegt inzwischen anderswo")
    r = _move(books[0], m["new_rel"], m["old_rel"])
    c.execute("UPDATE folder_move SET undone_at=? WHERE id=?", (_now(), move_id))
    return {"text": "Zurück am alten Ort" if r["abs_ok"] else "Zurück am alten Ort; Audiobookshelf meldet ihn noch nicht"}
