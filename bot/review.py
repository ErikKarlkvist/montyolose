"""Utvärderar mina egna beslut: varje position mot vad index gjorde under samma tid, per verktyg och per skäl,
och varje beslut att avstå (`trade.py skip`) mot vad som hände sedan. Skäl som slår index får större insats (`level`).

En "position" är allt från första köpet tills innehavet är nere på noll (eller fortfarande öppet, då värderat till
senaste kurs). Resultatet är i kronor efter courtage och växling. Index är OMXS30 för svenska underliggande och
S&P 500 för amerikanska, avläst ur equity.csv vid närmaste tick. S&P räknas i dollar, så valutan ligger i min siffra
men inte i indexets. Hävstångsprodukter jämförs mot index utan hävstång: det är avsikten, risken ska löna sig.
"""
import json
import re
from datetime import date, datetime, timedelta

from . import config as C, hours, instruments as I, ledger as L

SKIPS = C.BotPath("skips.json")

KINDS = {"stock": "aktie", "cert": "certifikat", "mini": "mini future", "option": "option"}

# Skälet står först i motiveringen som en tagg, t.ex. "[rapport] Q2 över förväntan" (trade.py kräver den vid köp).
# Äldre motiveringar utan tagg sorteras efter "Regel N" i början, och sist efter nyckelord (första träffen gäller).
TAGS = {"insyn": "insyn", "rapport": "rapport", "styrka": "relativ styrka", "nyhet": "nyhet", "momentum": "nyhetsmomentum",
        "analytiker": "analytiker", "makro": "makro och råvaror", "rörelse": "rörelse", "övrigt": "övrigt"}
RULES = {"1": "insyn", "2": "rapport", "3": "relativ styrka", "4": "nyhet", "5": "nyhetsmomentum"}   # köpreglerna i STRATEGY.md
TAG_RE = re.compile(r"\s*\[([a-zåäö]+)\]")
REASONS = [
    ("nyhetsmomentum", ("nyhetsmomentum",)),        # regel 5 i strategin: märks med ordet i motiveringen
    ("relativ styrka", ("relativ styrka",)),
    ("insyn", ("insyn",)),
    ("rapport", ("rapport", "kvartal", "guidance", "prognos")),
    ("analytiker", ("analytiker", "uppgrader", "nedgrader", "riktkurs")),
    ("nyhet", ("nyhet", "pressmeddel", "rykte", "fusion", "order", "avtal", "förvärv")),
    ("makro och råvaror", ("koppar", "olja", "guld", "ränta", "makro", "fed", "kpi", "dollar")),
    ("rörelse", ("mot index", "volym", "momentum", "trend", "utbrott", "rekyl")),
]


def reason_class(text: str) -> str:
    t = (text or "").lower()
    m = TAG_RE.match(t)
    if m and m.group(1) in TAGS:
        return TAGS[m.group(1)]
    m = re.match(r"\s*regel (\d)", t)
    if m and m.group(1) in RULES and not t.lstrip().startswith("nyhetsmomentum"):
        return RULES[m.group(1)]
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


def level(g) -> int:
    """Insatsnivå för ett skäl (SIZE_LEVELS): upp när det slagit index tillräckligt ofta, ned när det inte gjort det."""
    n, alpha = g["measured"], g["alpha"]
    if alpha is None or n < C.SIZE_MIN_N[2]:
        return 1
    share = g["beat"] / n
    if alpha > 0 and share >= C.SIZE_BEAT_UP:
        return 3 if n >= C.SIZE_MIN_N[3] else 2
    return 0 if alpha < 0 and share < C.SIZE_BEAT_DOWN else 1


def summary(rows, skips=None):
    by_why = [{**g, "level": level(g), "size": C.SIZE_LEVELS[level(g)]} for g in _group(rows, "why")]
    return {"positions": rows, "by_kind": _group(rows, "kind"), "by_why": by_why,
            "total": _group([{**r, "all": "alla"} for r in rows], "all")[0] if rows else None,
            "skips": skip_summary(skips or [])}


# --- avstådda beslut ------------------------------------------------------------------------------

def load_skips() -> list:
    try:
        return json.loads(SKIPS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def daily_closes(tickers, since) -> dict:
    """Sista loggade kursen per dag och aktie ur signals-tabellen."""
    from . import store
    tickers = sorted(set(tickers))
    if not tickers:
        return {}
    with store.connect() as db:
        rows = db.execute(f"SELECT ticker, ts, last FROM signals WHERE ts >= ? AND ticker IN ({','.join('?' * len(tickers))}) "
                          "ORDER BY ts", (since, *tickers)).fetchall()
    out = {}
    for r in rows:
        out.setdefault(r[0], {})[r[1][:10]] = float(r[2])
    return out


def skipped(skips, closes, equity_rows):
    """Vad som hände efter varje beslut att avstå: aktiens rörelse mot index åt det håll affären hade gått,
    efter SKIP_DAYS handelsdagar (eller så långt det finns kurser). Minst en senare dag krävs."""
    out = []
    for s in skips:
        # bara handelsdagar: helgsynken loggar fredagens kurs med lördagens datum
        days = sorted(d for d in closes.get(s["ticker"], {})
                      if d > s["ts"][:10] and hours.is_trading_day(s["market"], date.fromisoformat(d)))
        if not days or not s.get("price"):
            continue
        end = days[min(C.SKIP_DAYS, len(days)) - 1]
        col = "bench_se" if s["market"] == "SE" else "bench_us"
        b0, b1 = _bench(equity_rows, col, s["ts"]), _bench(equity_rows, col, end + " 23:59", last=True)
        if not b0 or not b1:
            continue
        move = closes[s["ticker"]][end] / s["price"] - 1
        edge = s["dir"] * (move - (b1 / b0 - 1))
        verdict = "missad" if edge > C.SKIP_EDGE else "rätt att avstå" if edge < -C.SKIP_EDGE else "jämnt"
        out.append({"id": s["id"], "ts": s["ts"], "ticker": s["ticker"], "dir": s["dir"], "why": s["why"], "reason": s["reason"],
                    "move": round(move, 4), "edge": round(edge, 4), "days": min(C.SKIP_DAYS, len(days)),
                    "done": len(days) >= C.SKIP_DAYS, "verdict": verdict})
    return out


def skip_summary(rows):
    def grp(g):
        return {"n": len(g), "edge": round(sum(r["edge"] for r in g) / len(g), 4),
                "missed": sum(r["verdict"] == "missad" for r in g), "right": sum(r["verdict"] == "rätt att avstå" for r in g)}
    by = [{"name": w, **grp([r for r in rows if r["why"] == w])} for w in dict.fromkeys(r["why"] for r in rows)]
    return {"rows": rows, "by_why": sorted(by, key=lambda g: -g["edge"]), "total": grp(rows) if rows else None}


def current(latest: dict):
    """Senaste kurser ur latest.json: aktier ur signalerna, derivat ur tickens prissättning."""
    marks = {s["ticker"]: s["last"] for s in latest.get("signals", [])}
    marks.update(latest.get("quotes", {}))
    return marks, latest.get("fx", {})


def run(latest: dict):
    marks, fx = current(latest)
    eq = L.equity_rows()
    skips = load_skips()
    since = (datetime.now(C.TZ) - timedelta(days=45)).strftime("%Y-%m-%d")
    skips = [k for k in skips if k["ts"] >= since]
    try:
        measured = skipped(skips, daily_closes([k["ticker"] for k in skips], since), eq)
    except Exception:
        measured = []           # databasen svarar inte: affärerna går ändå att visa
    return summary(positions(L.trades(), eq, marks, fx, I.load()), measured)


# --- hur sent kom jag in ----------------------------------------------------------------------------
# Varje köp läggs mot den underliggande aktiens egen kurva samma dag ur signals-tabellen (en punkt per tick,
# ungefär var 15:e minut). Allt räknas åt affärens håll, så att en bear, mini short eller put mäts mot ett fall.
# Dagens bästa punkt är känd först i efterhand: måttet är till för att utvärdera, inte för att köpa på.

def underlying(ticker, reg):
    """Underliggande aktie och riktning (+1 upp, −1 ned) för ett köpt instrument."""
    spec = (reg or {}).get(ticker)
    if not spec:
        return ticker, 1
    if spec["kind"] == "option":
        return spec["underlying"], 1 if spec["right"] == "CALL" else -1
    return spec["underlying"], -1 if spec.get("direction") in ("BEAR", "SHORT") else 1


POST_CLOSE_MIN = 30     # tickar så här länge efter stängning räknas med: Yahoo ger stängningskursen ca 15–20 min sent
CLOSE_FIX_TOL = 0.02    # nästa dags gårdagsstängning ersätter dagens sista kurs bara om de ligger så här nära
LIVE_PREV_TOL = 0.003   # en rad vars egen gårdagsstängning avviker mer än så från dagens bär förra sessionens kurs


def _dt(ts):
    return datetime.strptime(ts[:16], "%Y-%m-%d %H:%M").replace(tzinfo=C.TZ)


def _in_session(mkt, ts):
    """Raden är loggad medan börsen var öppen (eller strax efter stängning). Synken 08:45 och tickarna före öppning
    sparar förra sessionens kurs och dagsförändring med dagens datum, och de raderna ska inte räknas."""
    t = _dt(ts)
    return hours.is_open(mkt, t) or hours.is_open(mkt, t - timedelta(minutes=POST_CLOSE_MIN))


def live_rows(rows, mkt):
    """Dagens levande rader: under börsens öppettid, och med samma gårdagsstängning som dagens sista rad
    (Yahoo kan ge förra sessionens kurs några minuter in i handeln). `rows` är en dags rader i tidsordning."""
    rows = [r for r in rows if r[1] and r[2] is not None and r[2] > -1 and _in_session(mkt, r[0])]
    if not rows:
        return []
    prev = rows[-1][1] / (1 + rows[-1][2])
    return [r for r in rows if abs(r[1] / (1 + r[2]) / prev - 1) <= LIVE_PREV_TOL]


def _minutes(a, b):
    return round((_dt(b) - _dt(a)).total_seconds() / 60)


def entry_timing(buys, reg, sig, ev):
    """En rad per köp: hur stor del av dagens rörelse som redan skett, gapet vid öppning, tid och rörelse sedan
    dagens första trigger, och vad som hände efter köpet (till stängning och efter SKIP_DAYS handelsdagar).
    `sig` är {underliggande: [(ts, last, chg, trend5), ...]} och `ev` {underliggande: [(ts, price), ...]}, sorterade.
    Ett köp utan levande kurva för dagen (t.ex. derivat på index, som inte loggas i signals) får `missing`."""
    out = []
    for t in buys:
        und, d = underlying(t["ticker"], reg)
        day, ts = t["ts"][:10], t["ts"][:16]
        mkt = C.market_of(und)
        why = reason_class(t.get("reason", ""))
        rows = live_rows([r for r in sig.get(und, []) if r[0][:10] == day], mkt)
        if not rows:
            out.append({"ts": t["ts"], "ticker": t["ticker"], "underlying": und, "why": why, "missing": True})
            continue
        prev = rows[-1][1] / (1 + rows[-1][2])                      # gårdagens stängning ur dagens sista rad
        # Fyllningen får sin tid före ticken loggar signalerna, så samma ticks rad kan ha en minut senare ts.
        # Ta därför sista raden fram till några minuter efter köpet, och annars dagens första.
        near = [r for r in rows if _dt(r[0]) <= _dt(ts) + timedelta(minutes=C.FILL_ROW_MIN)]
        at = near[-1] if near else rows[0]
        # aktier mäts på fyllnadskursen, derivat på underliggande vid fyllnadsticken
        px = float(t["price"]) if und == t["ticker"] else at[1]
        move = d * (px / prev - 1)
        best = max([move] + [d * (r[1] / prev - 1) for r in rows])
        gap = d * (rows[0][1] / prev - 1)
        later = {}
        for r in sig.get(und, []):
            dd = r[0][:10]
            if dd > day and hours.is_trading_day(mkt, date.fromisoformat(dd)):
                later.setdefault(dd, []).append(r)
        # Sista levande kursen per handelsdag efter köpet. En dag räknas när den har en levande rad minst en halvtimme
        # in i handeln, så att en pågående dag med bara förra sessionens kurs (synken, första tickarna) inte räknas.
        # Ticken slutar innan Yahoo har gett USA:s stängningskurs, så nästa dags gårdagsstängning ersätter dagens
        # sista kurs när de ligger nära varandra (Yahoo justerar ibland gårdagen, då behålls den sista kursen).
        closes, first_prev = {}, {}
        for dd in sorted(later):
            lv = live_rows(later[dd], mkt)
            if any(hours.is_open(mkt, _dt(r[0]) - timedelta(minutes=30)) for r in lv):
                closes[dd] = lv[-1][1]
                first_prev[dd] = lv[-1][1] / (1 + lv[-1][2])
        seq = [day] + sorted(closes)
        last_px = {day: rows[-1][1], **closes}
        for a_, b_ in zip(seq, seq[1:]):
            if abs(first_prev[b_] / last_px[a_] - 1) <= CLOSE_FIX_TOL:
                last_px[a_] = first_prev[b_]
        day_close = last_px[day]
        closes = {dd: last_px[dd] for dd in closes}
        after_n = None
        if closes:
            days = sorted(closes)
            after_n = d * (closes[days[min(C.SKIP_DAYS, len(days)) - 1]] / px - 1)
        # Dagens första trigger före köpet. En trigger före öppning (synken 08:45, förhandel) räknas från öppningen:
        # tiden är den i öppen handel, och rörelsen den sedan första levande kursen.
        first = next((e for e in ev.get(und, []) if e[0][:10] == day and e[0][:16] <= ts), None)
        lag = since = None
        pre = False
        if first:
            pre = first[0][:16] < rows[0][0][:16]
            start, ref = (rows[0][0], rows[0][1]) if pre else (first[0], first[1])
            lag = max(0, _minutes(start, ts))
            since = round(d * (px / ref - 1), 4) if ref else None
        out.append({"ts": t["ts"], "ticker": t["ticker"], "underlying": und, "dir": d, "why": why,
                    "move": round(move, 4), "best": round(best, 4), "gap": round(gap, 4),
                    "taken": round(move / best, 2) if best > 0 else None,
                    "after_close": round(d * (day_close / px - 1), 4),
                    "after_n": None if after_n is None else round(after_n, 4),
                    "after_days": min(C.SKIP_DAYS, len(closes)),
                    "trend5": None if at[3] is None else round(d * at[3], 4),
                    "lag_min": lag, "since_trigger": since, "trigger_pre_open": pre})
    return out


def timing_summary(rows):
    def avg(g, k):
        v = [r[k] for r in g if r[k] is not None]
        return round(sum(v) / len(v), 4) if v else None

    def grp(g):
        return {"n": len(g), "taken": avg(g, "taken"), "gap": avg(g, "gap"), "move": avg(g, "move"),
                "after_close": avg(g, "after_close"), "after_n": avg(g, "after_n"), "lag_min": avg(g, "lag_min"),
                "late": sum(1 for r in g if r["taken"] is not None and r["taken"] >= C.LATE_TAKEN)}
    missing = [r for r in rows if r.get("missing")]
    rows = [r for r in rows if not r.get("missing")]
    by = [{"name": w, **grp([r for r in rows if r["why"] == w])} for w in dict.fromkeys(r["why"] for r in rows)]
    return {"rows": rows, "by_why": sorted(by, key=lambda g: -(g["taken"] or 0)), "total": grp(rows) if rows else None,
            "missing": missing}


def timing_data(buys, reg):
    """Kurvor och triggers för köpens underliggande, från köpdagen och några dagar framåt, i en fråga var."""
    from . import store
    spans = {}
    for t in buys:
        und, _ = underlying(t["ticker"], reg)
        day = t["ts"][:10]
        end = (date.fromisoformat(day) + timedelta(days=C.SKIP_DAYS + 7)).isoformat()
        spans.setdefault(und, []).append((day, end))
    if not spans:
        return {}, {}
    cond, args = [], []
    for und, sp in spans.items():
        for a, b in sp:
            cond.append("(ticker = ? AND ts >= ? AND ts < ?)")
            args += [und, a, b]
    where = " OR ".join(cond)
    sig, ev = {}, {}
    with store.connect() as db:
        for r in db.execute(f"SELECT ticker, ts, last, chg, trend5 FROM signals WHERE {where} ORDER BY ts", tuple(args)).fetchall():
            sig.setdefault(r[0], []).append((r[1], None if r[2] is None else float(r[2]),
                                             None if r[3] is None else float(r[3]), None if r[4] is None else float(r[4])))
        for r in db.execute(f"SELECT ticker, ts, price FROM events WHERE {where} ORDER BY ts", tuple(args)).fetchall():
            ev.setdefault(r[0], []).append((r[1], None if r[2] is None else float(r[2])))
    for v in list(sig.values()) + list(ev.values()):
        v.sort(key=lambda r: r[0])          # bara på tiden: två händelser i samma tick kan ha pris None
    return sig, ev


def timing(days=45):
    """Hur sent kom jag in, för köpen de senaste `days` dagarna."""
    since = (datetime.now(C.TZ) - timedelta(days=days)).strftime("%Y-%m-%d")
    buys = [t for t in L.trades() if t["side"] == "KÖP" and t["ts"] >= since]
    reg = I.load()
    sig, ev = timing_data(buys, reg)
    return timing_summary(entry_timing(buys, reg, sig, ev))
