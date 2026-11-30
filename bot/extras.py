"""Gratis tilläggsdata: artikeltext, rapportdatum (Yahoo) och blankning (FI). Allt cachas i data/."""
import io
import json
import re
from datetime import date, datetime, timedelta

import pandas as pd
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

def shorts(force=False) -> dict[str, dict]:
    """Aggregerad blankning (% av aktierna) per bevakad svensk aktie, från FI. Hämtas högst var sjätte timme.
    Sparar föregående värde så att förändringar syns."""
    old = json.loads(SHORTS.read_text(encoding="utf-8")) if SHORTS.exists() else {}
    if not force and _fresh(SHORTS, 6):
        return old
    r = requests.get(FI_SHORT_URL, timeout=60, headers={"User-Agent": C.USER_AGENT})
    r.raise_for_status()
    df = pd.read_excel(io.BytesIO(r.content), engine="odf", header=None, skiprows=6)
    df = df.iloc[:, :4]
    df.columns = ["issuer", "lei", "pct", "date"]
    out = {}
    for _, row in df.dropna(subset=["issuer"]).iterrows():
        name = str(row["issuer"]).lower()
        for t, words in C.WATCHLIST_SE.items():
            if any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", name) for w in words):
                prev = old.get(t, {})
                pct = float(row["pct"])
                out[t] = {"pct": pct, "date": str(row["date"])[:10], "issuer": row["issuer"],
                          "prev_pct": prev.get("pct") if prev.get("pct") != pct else prev.get("prev_pct")}
    SHORTS.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out
