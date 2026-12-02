"""Utvärderar mina egna affärer: varje position mot vad index gjorde under samma tid, per verktyg och per skäl.

En "position" är allt från första köpet tills innehavet är nere på noll (eller fortfarande öppet, då värderat till
senaste kurs). Resultatet är i kronor efter courtage och växling. Index är OMXS30 för svenska underliggande och
S&P 500 för amerikanska, avläst ur equity.csv vid närmaste tick. S&P räknas i dollar, så valutan ligger i min siffra
men inte i indexets. Hävstångsprodukter jämförs mot index utan hävstång: det är avsikten, risken ska löna sig.
"""
from . import config as C, instruments as I, ledger as L

KINDS = {"stock": "aktie", "cert": "certifikat", "mini": "mini future", "option": "option"}

# Grov sortering av motiveringen jag själv skrev vid köpet. Första träffen gäller.
REASONS = [
    ("insyn", ("insyn",)),
    ("rapport", ("rapport", "kvartal", "guidance", "prognos")),
    ("analytiker", ("analytiker", "uppgrader", "nedgrader", "riktkurs")),
    ("nyhet", ("nyhet", "pressmeddel", "rykte", "fusion", "order", "avtal", "förvärv")),
    ("makro och råvaror", ("koppar", "olja", "guld", "ränta", "makro", "fed", "kpi", "dollar")),
    ("rörelse", ("mot index", "volym", "momentum", "trend", "utbrott", "rekyl")),
]


def reason_class(text: str) -> str:
    t = (text or "").lower()
    return next((name for name, words in REASONS if any(w in t for w in words)), "övrigt")


def _bench(rows, col, ts, last=False):
    """Indexnivån vid första ticken från och med `ts`, eller vid sista ticken till och med `ts`."""
    vals = [(r["ts"], float(r[col])) for r in rows if r.get(col)]
    if last:
        hit = [v for t, v in vals if t <= ts]
        return hit[-1] if hit else None
    return next((v for t, v in vals if t >= ts), vals[-1][1] if vals else None)


def positions(trades, equity_rows, marks=None, fx=None, reg=None):
    """En rad per position: insats, resultat, avkastning, index under samma tid och skillnaden (alfa)."""
    marks, fx, reg = marks or {}, fx or {}, reg or {}
    open_, done = {}, []
    for t in sorted(trades, key=lambda r: r["ts"]):
        qty, gross = int(t["qty"]), float(t["gross_sek"])
        fee = float(t["courtage_sek"]) + float(t["fx_fee_sek"])
        p = open_.get(t["ticker"])
        if t["side"] == "KÖP":
            if p is None:
                p = open_[t["ticker"]] = {"ticker": t["ticker"], "kind": t.get("kind") or "stock", "market": t["market"],
                                          "currency": t["currency"], "opened": t["ts"], "reason": t.get("reason", ""),
                                          "qty": 0, "invested": 0.0, "back": 0.0}
            p["qty"] += qty
            p["invested"] += gross + fee
        elif p is not None:
            p["qty"] -= qty
            p["back"] += gross - fee
            if p["qty"] <= 0:
                done.append({**open_.pop(t["ticker"]), "closed": t["ts"]})
    last_ts = equity_rows[-1]["ts"] if equity_rows else ""
    out = []
    for p in done + list(open_.values()):
        closed = p.get("closed")
        if not closed:                                          # öppen: värdera resten till senaste kurs
            px = marks.get(p["ticker"])
            if px is None:
                continue
            p["back"] += p["qty"] * px * L.fx_rate(p["currency"], fx)
        spec = reg.get(p["ticker"])
        mkt = C.market_of(spec["underlying"]) if spec else p["market"]
        col = "bench_se" if mkt == "SE" else "bench_us"
        b0, b1 = _bench(equity_rows, col, p["opened"]), _bench(equity_rows, col, closed or last_ts, last=True)
        ret = p["back"] / p["invested"] - 1 if p["invested"] else 0.0
        bench = b1 / b0 - 1 if b0 and b1 else None
        out.append({"ticker": p["ticker"], "kind": KINDS.get(p["kind"], p["kind"]), "index": "OMXS30" if mkt == "SE" else "S&P 500",
                    "opened": p["opened"], "closed": closed, "invested": round(p["invested"], 2),
                    "pnl": round(p["back"] - p["invested"], 2), "ret": round(ret, 4),
                    "bench": None if bench is None else round(bench, 4),
                    "alpha": None if bench is None else round(ret - bench, 4),
                    "reason": p["reason"], "why": reason_class(p["reason"])})
    return sorted(out, key=lambda r: r["opened"])


def _group(rows, key):
    out = []
    for name in dict.fromkeys(r[key] for r in rows):
        g = [r for r in rows if r[key] == name]
        a = [r["alpha"] for r in g if r["alpha"] is not None]
        out.append({"name": name, "n": len(g), "pnl": round(sum(r["pnl"] for r in g), 2),
                    "alpha": round(sum(a) / len(a), 4) if a else None,
                    "beat": sum(x > 0 for x in a), "measured": len(a)})
    return sorted(out, key=lambda r: -r["pnl"])


def summary(rows):
    return {"positions": rows, "by_kind": _group(rows, "kind"), "by_why": _group(rows, "why"),
            "total": _group([{**r, "all": "alla"} for r in rows], "all")[0] if rows else None}


def current(latest: dict):
    """Senaste kurser ur latest.json: aktier ur signalerna, derivat ur tickens prissättning."""
    marks = {s["ticker"]: s["last"] for s in latest.get("signals", [])}
    marks.update(latest.get("quotes", {}))
    return marks, latest.get("fx", {})


def run(latest: dict):
    marks, fx = current(latest)
    return summary(positions(L.trades(), L.equity_rows(), marks, fx, I.load()))
