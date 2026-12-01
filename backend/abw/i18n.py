"""Sprache der Meldungen an die Oberfläche. Der Code schreibt Deutsch; locales/en.json enthält die englischen Fassungen.
Meldungen mit eingesetzten Werten stehen dort als Vorlage mit {0}, {1} …, z. B. "Band {0} fehlt" -> "Volume {0} is missing".
Die Oberfläche schickt ihre Sprache im Header X-ABW-Lang; ohne Header bleibt es Deutsch."""
import json
import re
from contextvars import ContextVar
from datetime import date
from functools import lru_cache
from pathlib import Path

lang: ContextVar[str] = ContextVar("abw_lang", default="de")
# Reihenfolge im Datum, wie die Oberfläche sie aufgelöst hat (Header X-ABW-Date): Tag-Monat-Jahr, Monat-Tag-Jahr oder ISO
order: ContextVar[str] = ContextVar("abw_date_order", default="dmy")
DATE_FORMATS = ("auto", "dmy", "mdy", "ymd")
TIME_FORMATS = ("auto", "24", "12")
ORDERS = ("dmy", "mdy", "ymd")
_FILE = Path(__file__).with_name("locales") / "en.json"
_exact: dict[str, str] = {}
_patterns: list[tuple[re.Pattern, str]] = []


def _load() -> None:
    if _exact or not _FILE.is_file():
        return
    data = json.loads(_FILE.read_text(encoding="utf-8"))
    for de, en in data.items():
        if not en:
            continue
        if re.search(r"\{\d+\}", de):
            if len(re.findall(r"[A-Za-zÄÖÜäöüß]", re.sub(r"\{\d+\}", "", de))) < 2:
                continue  # zu allgemein («{0}: {1}»), würde auch Buchtitel treffen
            parts = re.split(r"(\{\d+\})", de)
            rx = "".join(f"(?P<p{p[1:-1]}>.*?)" if re.fullmatch(r"\{\d+\}", p) else re.escape(p) for p in parts)
            _patterns.append((re.compile("^" + rx + "$", re.S), en))
        else:
            _exact[de] = en
    _patterns.sort(key=lambda x: -len(x[0].pattern))  # genauere Vorlagen zuerst


def tr(text: str, to: str | None = None, date_order: str | None = None) -> str:
    """Deutsche Meldung in die gewünschte Sprache und mit Daten im gewünschten Format (Standard: wie die laufende Anfrage)."""
    if not isinstance(text, str):
        return text
    to = to or lang.get()
    return redate(_en(text) if to == "en" else text, to, date_order or order.get())


_DATE = re.compile(r"\b(\d{2})\.(\d{2})\.(\d{4})\b")


def fmt_date(d, to: str | None = None, date_order: str | None = None, year: bool = True) -> str:
    """Datum (date oder «JJJJ-MM-TT») im gewünschten Format: 01.02.2027, 01/02/2027, 02/01/2027 oder 2027-02-01.
    Ohne Jahr: 1.2., 1/2, 2/1 oder 02-01."""
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    to, o = to or lang.get(), date_order or order.get()
    if o == "ymd":
        return f"{d:%Y-%m-%d}" if year else f"{d:%m-%d}"
    first, second = (d.month, d.day) if o == "mdy" else (d.day, d.month)
    if not year:
        return f"{first}.{second}." if to == "de" and o == "dmy" else f"{first}/{second}"
    sep = "." if to == "de" and o == "dmy" else "/"
    return f"{first:02d}{sep}{second:02d}{sep}{d.year}"


def redate(text: str, to: str = "de", date_order: str = "dmy") -> str:
    """Daten im deutschen Format (TT.MM.JJJJ) in gespeicherten Meldungen umstellen."""
    if date_order == "dmy" and to == "de" or "." not in text:
        return text

    def one(m):
        try:
            return fmt_date(date(int(m.group(3)), int(m.group(2)), int(m.group(1))), to, date_order)
        except ValueError:
            return m.group(0)  # keine gültige Angabe, z. B. eine Versionsnummer
    return _DATE.sub(one, text)


def _value(v: str) -> str:
    """Eingesetzter Wert einer Vorlage: Dezimalkomma wird zum Punkt («5,0 Sterne» -> «5.0 stars»), sonst übersetzen."""
    return v.replace(",", ".") if re.fullmatch(r"-?\d+,\d+", v) else _en(v)


@lru_cache(maxsize=20000)
def _en(text: str) -> str:
    _load()
    if text in _exact:
        return _exact[text]
    for rx, en in _patterns:
        m = rx.match(text)
        if m:
            # eingesetzte Teile können selbst Meldungen sein («{0}. Abweichung …» mit «9 h, Audible nennt …»)
            return re.sub(r"\{(\d+)\}", lambda g: _value(m.group("p" + g.group(1))), en)
    # Aus Sätzen zusammengesetzte Meldung («Bestand: … Neu: … Audible nennt …»): Satz für Satz
    parts = re.split(r"(\.\s+|;\s+)", text)
    if len(parts) > 1:
        out = []
        for i, part in enumerate(parts):
            if i % 2 or not part.strip():
                out.append(part)  # Trennzeichen
                continue
            core = part[:-1] if part.endswith(".") and len(part) > 1 else part
            done = _en(core)
            out.append(done + part[len(core):] if done != core else part)
        return "".join(out)
    return text


def pick(header: str | None) -> str:
    return "en" if (header or "").lower().startswith("en") else "de"


def pick_order(header: str | None) -> str:
    return header if header in ORDERS else "dmy"


def needed(to: str | None = None, date_order: str | None = None) -> bool:
    """Muss eine Antwort umgeschrieben werden (Englisch oder anderes Datumsformat)?"""
    return (to or lang.get()) == "en" or (date_order or order.get()) != "dmy"


# Felder in API-Antworten, die Meldungen enthalten (Aufgaben, Prüfgründe, Trefferbewertung, Quellen, Hörverlauf).
# Titel, Autoren und Serien stehen in anderen Feldern und bleiben unberührt.
FIELDS = {"name", "description", "message", "text", "error", "why", "hint", "progress", "reason", "detail", "note",
          "weekday", "labels", "label", "plan_text", "status_text", "sync_error",
          "genres", "tags", "tag"}


def tr_tree(obj, to: str | None = None, date_order: str | None = None):
    """Übersetzt in verschachtelten Antworten die Werte der Felder aus FIELDS und stellt deren Daten um."""
    to, o = to or lang.get(), date_order or order.get()
    if not needed(to, o):
        return obj
    if isinstance(obj, list):
        return [tr_tree(x, to, o) for x in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in FIELDS and isinstance(v, str):
                out[k] = tr(v, to, o)
            elif k in FIELDS and isinstance(v, list) and all(isinstance(x, str) for x in v):
                out[k] = [tr(x, to, o) for x in v]
            else:
                out[k] = tr_tree(v, to, o)
        return out
    return obj
