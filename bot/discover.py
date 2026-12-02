"""Hittar kandidater utanför bevakningslistan: Yahoos screener för Stockholm och USA, plus insynsköp i
obevakade svenska bolag (FI). Skriver data/candidates.json. Boten avgör själv om något ska in i listan."""
import json
from datetime import datetime, timedelta

import yfinance as yf
from yfinance import EquityQuery as Q

from . import config as C, store, watchlist as W

OUT = C.DATA / "candidates.json"
FRESH_H = 3
MIN_CAP = {"SE": 5e9, "US": 10e9}       # börsvärde i lokal valuta


def _rows(quotes, mkt, why):
    out = []
    for q in quotes:
        px, avgv = q.get("regularMarketPrice") or 0, q.get("averageDailyVolume3Month") or 0
        turnover = px * avgv
        if turnover < C.WATCH_MIN_TURNOVER[mkt]:
            continue
        vol = (q.get("regularMarketVolume") or 0) / avgv if avgv else 0
        out.append({"ticker": q["symbol"], "name": q.get("shortName") or q.get("longName") or "", "market": mkt,
                    "chg": round((q.get("regularMarketChangePercent") or 0) / 100, 4), "vol_ratio": round(vol, 2),
                    "turnover_m": round(turnover / 1e6), "cap_b": round((q.get("marketCap") or 0) / 1e9, 1), "why": why})
    return out


def screen():
    rows = []
    se = Q("and", [Q("eq", ["exchange", "STO"]), Q("gt", ["intradaymarketcap", MIN_CAP["SE"]])])
    for field, why in (("percentchange", "stark dag Stockholm"), ("dayvolume", "hög volym Stockholm")):
        try:
            r = yf.screen(se, sortField=field, sortAsc=False, size=25)
            rows += _rows(r.get("quotes", []), "SE", why)
        except Exception:
            pass
    try:
        r = yf.screen(se, sortField="percentchange", sortAsc=True, size=15)
        rows += _rows(r.get("quotes", []), "SE", "svag dag Stockholm")
    except Exception:
        pass
    for name, why in (("day_gainers", "stark dag USA"), ("most_actives", "mest handlad USA"), ("day_losers", "svag dag USA")):
        try:
            r = yf.screen(name, count=25)
            rows += _rows([q for q in r.get("quotes", []) if (q.get("marketCap") or 0) >= MIN_CAP["US"]
                           and q.get("exchange") in ("NMS", "NYQ", "NGM", "NCM")], "US", why)
        except Exception:
            pass
    return rows


def insider_unwatched():
    """Stora insynsköp hos emittenter som inte matchar listan, kopplade till en Stockholmsticker via Yahoos sökning."""
    cache = C.DATA / "insider_all.json"
    try:
        from . import data as D
        rows = D.fetch_insider(days_back=3)
        cache.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    except Exception:
        rows = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else []
    matched = {r["issuer"] for r in D.match_insider(rows)} if rows else set()
    big = {}
    for r in rows:
        if r["issuer"] in matched or "förvärv" not in r["type"].lower() or r.get("currency") != "SEK":
            continue
        big.setdefault(r["issuer"], 0)
        big[r["issuer"]] += r["value"]
    out = []
    for issuer, val in sorted(big.items(), key=lambda kv: -kv[1])[:6]:
        if val < C.TRIG_INSIDER_KR:
            continue
        try:
            hit = next((q for q in yf.Search(issuer, max_results=5).quotes if q.get("exchange") == "STO"), None)
        except Exception:
            hit = None
        if not hit:
            continue        # ingen Stockholmsticker hittad, kan inte bevakas
        if hit:
            try:
                W.check(hit["symbol"])
            except Exception:
                continue    # för illikvid eller okänd, kan ändå inte bevakas
        out.append({"ticker": hit["symbol"] if hit else None, "name": issuer, "market": "SE",
                    "why": f"insynsköp {val / 1e6:.1f} MSEK senaste 3 dagarna", "insider_kr": round(val)})
    return out


def stale_added():
    """Tillagda aktier utan loggade händelser på WATCH_STALE_DAYS dagar: förslag på borttag."""
    d = W.load()
    out = []
    with store.connect() as db:
        for t, v in d["added"].items():
            if (datetime.now(C.TZ) - datetime.fromisoformat(v["added"])).days < C.WATCH_STALE_DAYS:
                continue
            since = (datetime.now(C.TZ) - timedelta(days=C.WATCH_STALE_DAYS)).date().isoformat()
            n = db.execute("SELECT COUNT(*) FROM events WHERE ticker=? AND date >= ?", (t, since)).fetchone()[0]
            if n == 0:
                out.append({"ticker": t, "why": f"inga händelser på {C.WATCH_STALE_DAYS} dagar"})
    return out


def run(force=False) -> dict:
    if not force and OUT.exists() and datetime.now().timestamp() - OUT.stat().st_mtime < FRESH_H * 3600:
        return json.loads(OUT.read_text(encoding="utf-8"))
    watched = W.current()
    seen, cands = set(), []
    for r in screen() + insider_unwatched():
        t = r.get("ticker")
        if t in watched or (t and t in seen):
            continue
        seen.add(t)
        cands.append(r)
    # flera skäl för samma aktie väger tyngst, sedan störst rörelse
    cands.sort(key=lambda r: (-bool(r.get("insider_kr")), -abs(r.get("chg", 0)) * (1 + min(r.get("vol_ratio", 0), 3))))
    out = {"ts": datetime.now(C.TZ).strftime("%Y-%m-%d %H:%M"), "candidates": cands[:20], "stale": stale_added()}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    import sys
    r = run(force="--force" in sys.argv)
    print(r["ts"], len(r["candidates"]), "kandidater")
    for c in r["candidates"]:
        print(" ", c)
