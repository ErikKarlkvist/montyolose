"""Gratis tilläggsdata: artikeltext, rapportdatum (Yahoo) och blankning (FI). Allt cachas i data/."""
import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import requests
import yfinance as yf
from bs4 import BeautifulSoup

from . import config as C

EARNINGS = C.DATA / "earnings.json"
SHORTS = C.DATA / "shorts.json"
FI_SHORT_URL = "https://www.fi.se/sv/vara-register/blankningsregistret/GetBlankningsregisterAggregat/"


def _fresh(path, hours):
    """Cachen gäller i `hours` timmar, men inte om bevakningslistan ändrats sedan den skrevs."""
    if not path.exists():
        return False
    mt = path.stat().st_mtime
    if C.WATCH_FILE.exists() and C.WATCH_FILE.stat().st_mtime > mt:
        return False
    return datetime.now().timestamp() - mt < hours * 3600


# --- artikeltext -----------------------------------------------------------------------------------

def article_text(url: str, max_chars: int = 6000) -> str:
    """Hämtar och rensar brödtexten från ett pressmeddelande eller en artikel. Sparas i databasen av tick."""
    r = requests.get(url, timeout=20, headers={"User-Agent": C.USER_AGENT})
    r.raise_for_status()
    soup = BeautifulSoup(r.content, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]):
        tag.decompose()
    root = (soup.select_one(".mfn-content, .release-body, article, main, [itemprop=articleBody]") or soup.body or soup)
    text = re.sub(r"\n\s*\n+", "\n\n", root.get_text("\n", strip=True))
    return text[:max_chars]


# --- rapportdatum ----------------------------------------------------------------------------------

def earnings(force=False) -> dict[str, str]:
    """Nästa (eller senaste) rapportdatum per ticker. Hämtas från Yahoo högst två gånger per dag."""
    if not force and _fresh(EARNINGS, 12):
        return json.loads(EARNINGS.read_text(encoding="utf-8"))
    out = {}
    for t in C.WATCHLIST:
        try:
            cal = yf.Ticker(t).calendar
            dates = cal.get("Earnings Date") if isinstance(cal, dict) else None
            if dates:
                out[t] = min(dates).isoformat()
        except Exception:
            continue
    EARNINGS.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def upcoming_earnings(days: int = 4) -> list[dict]:
    today = date.today()
    rows = []
    for t, d in earnings().items():
        dd = date.fromisoformat(d)
        if today <= dd <= today + timedelta(days=days):
            rows.append({"ticker": t, "date": d, "days": (dd - today).days})
    return sorted(rows, key=lambda r: r["date"])


# --- blankning ---------------------------------------------------------------------------------------

_T, _O, _TX = ("{urn:oasis:names:tc:opendocument:xmlns:%s:1.0}" % n for n in ("table", "office", "text"))


def ods_rows(content: bytes) -> list[list]:
    """Raderna i första bladet i en ODS-fil: tal som float, datum som text (ÅÅÅÅ-MM-DD...), tomma celler som None.
    Läses med standardbiblioteket, eftersom odfpy inte går att bygga i Claudes molnmiljö."""
    root = ET.fromstring(zipfile.ZipFile(io.BytesIO(content)).read("content.xml"))
    out = []
    for row in root.find(f".//{_T}table").iter(f"{_T}table-row"):
        cells = []
        for c in row:
            if c.tag not in (f"{_T}table-cell", f"{_T}covered-table-cell"):
                continue
            kind = c.get(f"{_O}value-type")
            if kind in ("float", "percentage", "currency"):
                v = float(c.get(f"{_O}value"))
            elif kind == "date":
                v = c.get(f"{_O}date-value")
            else:
                v = "\n".join("".join(par.itertext()) for par in c.iter(f"{_TX}p")) or None
            cells.extend([v] * min(int(c.get(f"{_T}number-columns-repeated", 1)), 50))   # tomma svansar upprepas i tusental
        out.append(cells)
    return out


def shorts(force=False) -> dict[str, dict]:
    """Aggregerad blankning (% av aktierna) per bevakad svensk aktie, från FI. Hämtas högst var sjätte timme.
    Sparar föregående värde så att förändringar syns."""
    old = json.loads(SHORTS.read_text(encoding="utf-8")) if SHORTS.exists() else {}
    if not force and _fresh(SHORTS, 6):
        return old
    r = requests.get(FI_SHORT_URL, timeout=60, headers={"User-Agent": C.USER_AGENT})
    r.raise_for_status()
    out = {}
    for row in ods_rows(r.content):
        issuer, _lei, pct, day = (row + [None] * 4)[:4]
        if not isinstance(issuer, str) or not isinstance(pct, float):
            continue                                        # rubrikrader och tomma rader
        name = issuer.lower()
        for t, words in C.WATCHLIST_SE.items():
            if any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", name) for w in words):
                prev, today = old.get(t, {}), date.today().isoformat()
                if prev and prev.get("pct") != pct:                 # ändrad nu: syns som trigger resten av dagen
                    out[t] = {"pct": pct, "date": str(day)[:10], "issuer": issuer, "prev_pct": prev.get("pct"), "changed": today}
                else:                                               # oförändrad: förra ändringen gäller bara samma dag
                    keep = prev.get("changed") == today
                    out[t] = {"pct": pct, "date": str(day)[:10], "issuer": issuer,
                              "prev_pct": prev.get("prev_pct") if keep else None, "changed": prev.get("changed")}
    SHORTS.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out
