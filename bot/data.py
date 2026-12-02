"""Gratis datakällor: Yahoo (kurser), RSS (pressmeddelanden/nyheter), FI (insynshandel)."""
import csv
import io
import re
from datetime import date, datetime, timedelta

import feedparser
import pandas as pd
import requests
import yfinance as yf

from . import config as C


def _download(tickers, period, interval, threads=True) -> dict[str, pd.DataFrame]:
    raw = yf.download(list(tickers), period=period, interval=interval, progress=False,
                      group_by="ticker", auto_adjust=False, threads=threads)
    out = {}
    for t in tickers:
        try:
            df = raw[t].dropna(subset=["Close"])
        except KeyError:
            continue
        if not df.empty:
            df.index = df.index.tz_convert(C.TZ)
            out[t] = df
    return out


def fetch_bars(tickers, period="7d", interval="15m") -> dict[str, pd.DataFrame]:
    """15-minutersstaplar per ticker. Det som faller bort i den parallella hämtningen (på en ny maskin låser
    yfinance ibland sin egen cache: "database is locked") hämtas en gång till, en i taget."""
    tickers = list(tickers)
    out = _download(tickers, period, interval)
    missing = [t for t in tickers if t not in out]
    if missing and len(missing) < len(tickers):
        out.update(_download(missing, period, interval, threads=False))
    return out


def live_tickers(bars: dict[str, pd.DataFrame], now=None) -> set[str]:
    """Aktier och index vars senaste stapel är från idag. Före dagens första stapel ger Yahoo gårdagens stängning."""
    today = (now or datetime.now(C.TZ)).date()
    return {t for t, df in bars.items() if len(df) and df.index[-1].date() == today}


def capped_volume(today: pd.DataFrame, prev: pd.DataFrame, k: float | None = None):
    """Volymen per stapel, kapad vid `k` gånger aktiens normala stapel vid samma klockslag (medianen över tidigare dagar).
    Yahoos servrar är inte överens om enstaka staplar: en del räknar in en blockaffär på en miljon aktier, andra inte
    (uppmätt 2026-12-02 från GitHub). En enda sådan stapel ska inte se ut som tre gånger normal volym hela dagen.
    Öppning och stängning har egna, högre medianer, så de kapas inte i onödan."""
    k = k or C.VOL_BAR_CAP
    cap = prev["Volume"].groupby(prev.index.time).median() * k
    cap = cap[cap > 0]

    def clip(df):
        upper = pd.Series(df.index.time, index=df.index).map(cap)       # klockslag utan historik: ingen kapning
        return df["Volume"].clip(upper=upper)
    return clip(today), clip(prev)


def signals(bars: dict[str, pd.DataFrame], benches: dict[str, pd.DataFrame]) -> list[dict]:
    """Dagens nyckeltal per aktie, beräknat på 15-minutersstaplar. Relativ rörelse mäts mot aktiens eget index."""
    bench_chg = {m: day_change(df) if df is not None and not df.empty else 0.0 for m, df in benches.items()}
    rows = []
    for t, df in bars.items():
        mkt = C.market_of(t)
        today = df[df.index.date == df.index[-1].date()]
        prev = df[df.index.date < df.index[-1].date()]
        if today.empty or prev.empty:
            continue
        last = float(today["Close"].iloc[-1])
        prev_close = float(prev["Close"].iloc[-1])
        chg = last / prev_close - 1
        vwap = float((today["Close"] * today["Volume"]).sum() / max(today["Volume"].sum(), 1))
        if not vwap > 0:  # ingen volym ännu (t.ex. första baren i New York)
            vwap = last
        # normal volym fram till samma klockslag tidigare dagar, med jättestaplar kapade (se capped_volume)
        n = len(today)
        past_days = [g for _, g in prev.groupby(prev.index.date)]
        tv, pv = capped_volume(today, prev)
        past_vol = [pv[g.index].iloc[:n].sum() for g in past_days if len(g) >= n]
        vol_ratio = float(tv.sum() / (sum(past_vol) / len(past_vol))) if past_vol and sum(past_vol) else None
        # 5-dagars trend
        closes = [float(g["Close"].iloc[-1]) for g in past_days]
        trend5 = last / closes[-5] - 1 if len(closes) >= 5 else None
        rows.append({
            "ticker": t, "market": mkt, "currency": C.MARKETS[mkt]["currency"],
            "last": round(last, 2), "chg": round(chg, 4), "rel": round(chg - bench_chg.get(mkt, 0.0), 4),
            "vwap": round(vwap, 2), "vs_vwap": round(last / vwap - 1, 4),
            "vol_ratio": round(vol_ratio, 2) if vol_ratio else None,
            "trend5": round(trend5, 4) if trend5 is not None else None,
            "high": round(float(today["High"].max()), 2), "low": round(float(today["Low"].min()), 2),
            "bar_time": today.index[-1].strftime("%Y-%m-%d %H:%M"),
        })
    return rows


def day_change(df: pd.DataFrame) -> float:
    today = df[df.index.date == df.index[-1].date()]
    prev = df[df.index.date < df.index[-1].date()]
    if today.empty or prev.empty:
        return 0.0
    return float(today["Close"].iloc[-1] / prev["Close"].iloc[-1] - 1)


def fetch_news() -> list[dict]:
    items = []
    for src, url in C.NEWS_FEEDS.items():
        try:
            r = requests.get(url, timeout=15, headers={"User-Agent": C.USER_AGENT})
            for e in feedparser.parse(r.content).entries:
                items.append({"source": src, "title": e.get("title", "").strip(),
                              "link": e.get("link", ""), "published": e.get("published", "")})
        except Exception as ex:  # en trasig källa ska inte stoppa resten
            items.append({"source": src, "title": f"FEL: {ex}", "link": "", "published": ""})
    return items


def match_news(news: list[dict]) -> list[dict]:
    out = []
    for n in news:
        title = n["title"].lower()
        # amerikanska bolag matchas bara mot Yahoo, svenska bara mot de nordiska flödena
        wl = C.WATCHLIST_US if n["source"] == "Yahoo" else C.WATCHLIST_SE
        for t, words in wl.items():
            if any(re.search(r"(?<!\w)" + re.escape(w.strip()) + r"(?!\w)", title) for w in words):
                out.append({**n, "ticker": t})
    return out


def fetch_insider(days_back: int = 2) -> list[dict]:
    d = (date.today() - timedelta(days=days_back)).isoformat()
    r = requests.get(C.FI_INSIDER_URL.format(date=d), timeout=60, headers={"User-Agent": C.USER_AGENT})
    r.raise_for_status()
    text = r.content.decode("utf-16")
    rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
    out = []
    for row in rows:
        try:
            vol = float((row.get("Volym") or "0").replace(",", ".").replace("\xa0", "").replace(" ", ""))
            price = float((row.get("Pris") or "0").replace(",", ".").replace("\xa0", "").replace(" ", ""))
        except ValueError:
            continue
        out.append({
            "published": row.get("Publiceringsdatum", ""), "issuer": row.get("Emittent", ""),
            "person": row.get("Person i ledande ställning", ""), "role": row.get("Befattning", ""),
            "type": row.get("Karaktär", ""), "volume": vol, "price": price, "currency": row.get("Valuta", ""),
            "value": round(vol * price), "status": row.get("Status", ""),
        })
    return out


def match_insider(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        name = r["issuer"].lower()
        for t, words in C.WATCHLIST.items():
            if any(re.search(r"(?<!\w)" + re.escape(w.strip()) + r"(?!\w)", name) for w in words):
                out.append({**r, "ticker": t})
    return out


def insider_net_buys(rows: list[dict]) -> list[dict]:
    """Nettoköp per aktie och person: förvärv minus avyttringar i samma valuta. Någon som köper och säljer lika
    mycket samma dag (växling mellan egna depåer, lösen av derivat) har inte ökat sitt innehav."""
    net: dict[tuple, dict] = {}
    for r in rows:
        typ = r["type"].lower()
        sign = 1 if "förvärv" in typ else -1 if "avyttring" in typ else 0
        if not sign or "makulerad" in (r.get("status") or "").lower():
            continue
        e = net.setdefault((r["ticker"], r["person"], r["currency"]),
                           {"ticker": r["ticker"], "person": r["person"], "role": r["role"], "currency": r["currency"], "value": 0})
        e["value"] += sign * r["value"]
    return [e for e in net.values() if e["value"] > 0]
