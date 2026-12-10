"""Långtidsminne i SQLite (data/yolobot.db). Allt som växer över tid ligger här, med index för snabba frågor.
I molnläge (bot/cloud.py) ligger samma tabeller i Supabase, och connect() ger en anslutning dit i stället.
Små tillståndsfiler (orders.csv, trades.csv, equity.csv, latest.json) ligger kvar som filer.

Tabeller:
  signals  ts, ticker, market, last, chg, rel, vs_vwap, vol_ratio, trend5      en rad per aktie och tick
  events   id, ts, date, ticker, type, strong, price, why                      en rad per unik trigger
  news     id, ts, source, ticker, title, link, text                           matchade nyheter med brödtext
  insider  key, published, ticker, issuer, person, role, type, volume, price, currency, value
  macro    ts, symbol, last, chg
Läs med q.py, som alltid svarar kort.
"""
import hashlib
import sqlite3

from . import cloud, config as C

DB = C.DATA / "yolobot.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS signals (ts TEXT, ticker TEXT, market TEXT, last REAL, chg REAL, rel REAL,
    vs_vwap REAL, vol_ratio REAL, trend5 REAL, PRIMARY KEY (ticker, ts)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS signals_ts ON signals(ts);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts TEXT, date TEXT, ticker TEXT, type TEXT,
    strong INTEGER, price REAL, why TEXT, key TEXT, UNIQUE (date, ticker, type, key));
CREATE INDEX IF NOT EXISTS events_ticker ON events(ticker, ts);
CREATE INDEX IF NOT EXISTS events_type ON events(type, ts);
CREATE TABLE IF NOT EXISTS news (id TEXT PRIMARY KEY, ts TEXT, source TEXT, ticker TEXT, title TEXT, link TEXT, text TEXT);
CREATE INDEX IF NOT EXISTS news_ticker ON news(ticker, ts);
CREATE TABLE IF NOT EXISTS insider (key TEXT PRIMARY KEY, published TEXT, ticker TEXT, issuer TEXT, person TEXT,
    role TEXT, type TEXT, volume REAL, price REAL, currency TEXT, value REAL);
CREATE INDEX IF NOT EXISTS insider_ticker ON insider(ticker, published);
CREATE TABLE IF NOT EXISTS macro (ts TEXT, symbol TEXT, last REAL, chg REAL, PRIMARY KEY (symbol, ts)) WITHOUT ROWID;
"""


def connect():
    if cloud.enabled():
        return cloud.connect()
    C.DATA.mkdir(exist_ok=True)
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def news_id(link: str) -> str:
    return hashlib.sha1(link.encode()).hexdigest()[:10]


def put_signals(ts, rows):
    with connect() as con:
        con.executemany(
            "INSERT OR REPLACE INTO signals VALUES (?,?,?,?,?,?,?,?,?)",
            [(ts, r["ticker"], r["market"], r["last"], r["chg"], r["rel"], r["vs_vwap"], r["vol_ratio"], r["trend5"]) for r in rows])


# Signaler som ligger kvar över flera tick loggas bara första gången per dag. Diskreta händelser
# (en viss nyhet, ett visst insynsköp, en viss analytiker) loggas var för sig.
CONTINUOUS = {"rörelse", "volym", "rörelse+volym", "uppmärksamhet", "rapport", "blankning", "optioner", "kandidat", "förhandel"}


def put_events(rows):
    """Returnerar antal nya händelser."""
    with connect() as con:
        before = con.total_changes
        con.executemany(
            "INSERT OR IGNORE INTO events (ts, date, ticker, type, strong, price, why, key) VALUES (?,?,?,?,?,?,?,?)",
            [(r["ts"], r["date"], r["ticker"], r["type"], r["strong"], r["price"], r["why"],
              "" if r["type"] in CONTINUOUS else r["why"][:60]) for r in rows])
        return con.total_changes - before


def seen_news(links) -> set:
    ids = {news_id(l): l for l in links if l}
    if not ids:
        return set()
    with connect() as con:
        q = ",".join("?" * len(ids))
        found = {r[0] for r in con.execute(f"SELECT id FROM news WHERE id IN ({q})", list(ids))}
    return {ids[i] for i in found}


def put_news(ts, items):
    with connect() as con:
        con.executemany(
            "INSERT OR IGNORE INTO news VALUES (?,?,?,?,?,?,?)",
            [(news_id(n["link"]), ts, n["source"], n["ticker"], n["title"], n["link"], n.get("full_text") or n.get("text"))
             for n in items if n.get("link")])


def set_news_text(nid, text):
    with connect() as con:
        con.execute("UPDATE news SET text=? WHERE id=?", (text, nid))


def _insider_key(r):
    return f"{r['published']}|{r['person']}|{r['type']}|{r['volume']}|{r['price']}"


def put_insider(rows):
    """Nya poster sparas. En post som FI makulerat tas bort, så att den inte räknas i kluster eller historik."""
    gone = [r for r in rows if "makulerad" in (r.get("status") or "").lower()]
    with connect() as con:
        for r in gone:
            con.execute("DELETE FROM insider WHERE key=?", (_insider_key(r),))
        con.executemany(
            "INSERT OR IGNORE INTO insider VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [(_insider_key(r), r["published"], r["ticker"], r["issuer"], r["person"], r["role"], r["type"], r["volume"],
              r["price"], r["currency"], r["value"]) for r in rows if r not in gone])


def recent_insider(days: int) -> list[dict]:
    from datetime import datetime, timedelta
    since = (datetime.now(C.TZ) - timedelta(days=days)).strftime("%Y-%m-%d")
    with connect() as con:
        return [dict(r) | {"status": ""} for r in con.execute(
            "SELECT published, ticker, issuer, person, role, type, volume, price, currency, value FROM insider "
            "WHERE published >= ? ORDER BY published", (since,))]


def put_macro(ts, macro):
    with connect() as con:
        con.executemany("INSERT OR REPLACE INTO macro VALUES (?,?,?,?)",
                        [(ts, sym, v["last"], v["chg"]) for sym, v in macro.items()])
