#!/usr/bin/env python3
"""Kort och snabb åtkomst till allt Yolobot vet, utan att fylla kontexten. Varje kommando har ett tak på antal rader.

  python q.py                      brief: läget just nu på ca 40 rader (börja alltid här)
  python q.py ticker NVDA [dagar]  allt om en aktie: kurs per dag, händelser, nyheter, insyn, blankning, rapport
  python q.py events [typ] [dagar] [--strong]   loggade triggers, t.ex. "q.py events insyn 14"
  python q.py news [TICKER] [dagar]             nyhetsrubriker med id
  python q.py read ID              brödtexten för en nyhet (max 4 000 tecken)
  python q.py learn                vad varje signaltyp gav hittills
  python q.py candidates           aktier utanför bevakningslistan som sticker ut (screener + insyn)
  python q.py journal [antal]      senaste dagboksraderna (standard 5)
  python q.py sql "SELECT ..."     egen fråga mot data/yolobot.db (skrivskyddad, max 50 rader)

Tabeller i databasen: signals, events, news, insider, macro. Se bot/store.py.
"""
import json
import re
import sqlite3
import sys
from datetime import datetime, timedelta

from bot import config as C, hours, instruments as I, ledger as L, store, wake

MAX_TEXT = 4000


def latest():
    p = C.DATA / "latest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def short(t):
    return t.replace(".ST", "").replace("^OMX", "OMXS30")


def pct(v, d=1):
    return "–" if v is None else f"{v * 100:+.{d}f}%"


def cut(s, n):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def since(days):
    return (datetime.now(C.TZ) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M")


def journal_entries():
    p = C.DATA / "journal.md"
    if not p.exists():
        return []
    return [e.strip() for e in re.split(r"\n(?=\*\*\d{4}-\d\d-\d\d \d\d:\d\d\*\*)", p.read_text(encoding="utf-8")) if e.strip()]


# --- brief ---------------------------------------------------------------------------------------------

def brief():
    d = latest()
    prices = {s["ticker"]: s["last"] for s in d.get("signals", [])}
    for m, v in d.get("markets", {}).items():
        if v.get("bench"):
            prices[C.MARKETS[m]["benchmark"]] = v["bench"]
    fx = d.get("fx", {})
    reg = I.load()
    cash, pos = L.state()
    for iid in set(pos) & set(reg):
        q = I.quote(iid, reg[iid], prices, fx)
        if q is not None:
            prices[iid] = q
    eq = cash + L.value(pos, prices, fx)
    rows = L.equity_rows()
    month = datetime.now(C.TZ).strftime("%Y-%m")
    prev = [r for r in rows if r["ts"] < month]
    m_start = float(prev[-1]["equity"]) if prev else C.START_CASH
    age = ""
    if d.get("ts"):
        mins = (datetime.now(C.TZ) - datetime.strptime(d["ts"], "%Y-%m-%d %H:%M").replace(tzinfo=C.TZ)).total_seconds() / 60
        age = f"data {d['ts']} ({mins:.0f} min gammal{', kör tick.py --force' if mins > 20 and any(hours.is_open(m) for m in C.MARKETS) else ''})"

    def bench_ret(col, m):
        first = next((float(r[col]) for r in rows if r.get(col)), None)
        last = (d.get("markets", {}).get(m) or {}).get("bench")
        return last / first - 1 if first and last else None

    out = [f"YOLOBOT {datetime.now(C.TZ):%Y-%m-%d %H:%M} · {age}"]
    out.append("Börser: " + " · ".join(f"{C.MARKETS[m]['name']} {hours.status(m)} {hours.hours_today(m)}" for m in C.MARKETS)
               + (f" · USD/SEK {fx['USD']:.3f}" if fx.get("USD") else ""))
    werr = wake.last_error()
    if werr:
        out.append(f"VARNING: extra rundor startar inte ({werr['ts']}): {cut(werr['msg'], 90)}")
    out.append(f"Portfölj {eq:,.0f} kr ({pct(eq / C.START_CASH - 1, 2)}) · kassa {cash:,.0f} · månad {eq - m_start:+,.0f} av 1 000 kr"
               f" · OMXS30 {pct(bench_ret('bench_se', 'SE'), 2)} · S&P {pct(bench_ret('bench_us', 'US'), 2)}".replace(",", " "))
    for t, p in pos.items():
        px = prices.get(t, p["avg_local"])
        out.append(f"  innehav {short(t)} [{p['kind']}] {p['qty']} st inköp {p['avg_local']:.2f} nu {px:.2f} ({pct(px / p['avg_local'] - 1)})")
    for o in L.orders():
        if o["status"] == "väntar":
            out.append(f"  väntar {o['id']} {o['side']} {short(o['ticker'])} {o['amount'] or o['qty']} · {cut(o['reason'], 60)}")
    mac = d.get("macro", {})
    if mac:
        out.append("Makro: " + " · ".join(f"{v['name'].split(' (')[0]} {pct(v['chg'])}" for k, v in mac.items()
                                          if k in ("ES=F", "NQ=F", "^VIX", "^STOXX50E", "^N225", "CL=F", "HG=F", "^TNX")))
    trig = sorted(d.get("triggers", []), key=lambda t: not t.get("strong"))
    if trig:
        out.append(f"Triggers ({len(trig)}):")
        out += [f"  {'!' if t.get('strong') else '-'} {short(t['ticker'])}: {cut(t['why'], 100)}" for t in trig[:10]]
    open_m = {m for m, v in d.get("markets", {}).items() if v.get("status") == "öppen"}
    movers = [s for s in d.get("signals", []) if s["market"] in open_m][:6]
    if movers:
        out.append("Mot index: " + " · ".join(f"{short(s['ticker'])} {pct(s['rel'])} (v{s['vol_ratio'] or 0:.1f}x)" for s in movers))
    news = [n for n in d.get("news", []) if n.get("new")][:5]
    if news:
        out.append("Nya nyheter (q.py read ID):")
        out += [f"  {n['id']} {short(n['ticker'])} [{n['source']}] {cut(n['title'], 90)}" for n in news]
    ins = d.get("insider", [])[:3]
    if ins:
        out.append("Insynsköp: " + " · ".join(f"{short(i['ticker'])} {i['role']} {i['value']:,.0f} {i['currency']}".replace(",", " ") for i in ins))
    if d.get("earnings"):
        out.append("Rapporter: " + " · ".join(f"{short(e['ticker'])} {e['date']}" for e in d["earnings"]))
    att = [f"{short(t)} {v['ratio']}x" for t, v in d.get("attention", {}).items() if v["ratio"] >= 2]
    if att:
        out.append("Wikipedia-uppmärksamhet: " + " · ".join(att))
    lj = json.loads((C.DATA / "learn.json").read_text(encoding="utf-8")) if (C.DATA / "learn.json").exists() else {}
    good = [t for t in lj.get("types", []) if (t.get("1d") or {}).get("n", 0) >= 5]
    if good:
        out.append("Learn (+1d mot index): " + " · ".join(f"{t['type']} {pct(t['1d']['avg'], 2)} n={t['1d']['n']}" for t in good))
    else:
        out.append(f"Learn: för lite data än ({lj.get('n_events', 0)} händelser loggade)")
    cj = C.DATA / "candidates.json"
    if cj.exists():
        cd = json.loads(cj.read_text(encoding="utf-8"))
        cs = [c for c in cd.get("candidates", []) if c.get("ticker")][:6]
        if cs:
            out.append(f"Kandidater utanför listan ({cd['ts'][11:]}, q.py candidates): "
                       + " · ".join(f"{short(c['ticker'])} {cut(c['why'], 40)}" for c in cs))
        if cd.get("stale"):
            out.append("Inaktiva tillagda (överväg watch drop): " + " · ".join(short(c["ticker"]) for c in cd["stale"]))
    tj = C.DATA / "talk.json"
    if tj.exists():
        asked = [q for q in json.loads(tj.read_text(encoding="utf-8")).get("questions", []) if not q.get("a")]
        if asked:
            out.append('Frågor från Erik (svara med trade.py answer ID "svar"): '
                       + " · ".join(f"[{q['id']}] {cut(q['q'], 200)}" for q in asked))
    out.append("Dagbok (senaste 3):")
    out += [f"  {cut(e, 260)}" for e in journal_entries()[-3:]]
    print("\n".join(out))


# --- detaljer --------------------------------------------------------------------------------------------

def ticker(t, days=5):
    t = t.upper()
    if t not in C.WATCHLIST and t + ".ST" in C.WATCHLIST:
        t += ".ST"
    con = store.connect()
    print(f"{t} ({C.MARKETS[C.market_of(t)]['name']})")
    rows = con.execute("""SELECT substr(ts,1,10) d, min(ts), max(ts), count(*) FROM signals WHERE ticker=? AND ts>=?
                          GROUP BY d ORDER BY d""", (t, since(days))).fetchall()
    for d, first, last, n in rows:
        a = con.execute("SELECT last FROM signals WHERE ticker=? AND ts=?", (t, first)).fetchone()[0]
        b = con.execute("SELECT last, chg, rel, vol_ratio FROM signals WHERE ticker=? AND ts=?", (t, last)).fetchone()
        print(f"  {d} {a:.2f} -> {b['last']:.2f} · dag {pct(b['chg'])} · mot index {pct(b['rel'])} · volym {b['vol_ratio'] or 0:.1f}x")
    for e in con.execute("SELECT ts, type, why FROM events WHERE ticker=? ORDER BY ts DESC LIMIT 8", (t,)):
        print(f"  händelse {e['ts']} [{e['type']}] {cut(e['why'], 90)}")
    for n in con.execute("SELECT id, ts, source, title FROM news WHERE ticker=? ORDER BY ts DESC LIMIT 5", (t,)):
        print(f"  nyhet {n['id']} {n['ts']} [{n['source']}] {cut(n['title'], 80)}")
    for i in con.execute("SELECT published, role, type, value, currency FROM insider WHERE ticker=? ORDER BY published DESC LIMIT 5", (t,)):
        print(f"  insyn {i['published'][:16]} {i['role']} {i['type']} {i['value']:,.0f} {i['currency']}".replace(",", " "))
    d = latest()
    if t in d.get("shorts", {}):
        print(f"  blankat {d['shorts'][t]['pct']} % ({d['shorts'][t]['date']})")
    e = json.loads((C.DATA / "earnings.json").read_text(encoding="utf-8")).get(t) if (C.DATA / "earnings.json").exists() else None
    if e:
        print(f"  rapport {e}")
    a = json.loads((C.DATA / "attention.json").read_text(encoding="utf-8")).get(t) if (C.DATA / "attention.json").exists() else None
    if a:
        print(f"  Wikipedia igår {a['yesterday']} visningar, {a['ratio']}x normalt")


def events(typ=None, days=7, strong=False):
    con = store.connect()
    sql = "SELECT ts, ticker, type, strong, price, why FROM events WHERE ts>=?"
    args = [since(days)]
    if typ:
        sql += " AND type=?"
        args.append(typ)
    if strong:
        sql += " AND strong=1"
    rows = con.execute(sql + " ORDER BY ts DESC LIMIT 25", args).fetchall()
    total = con.execute("SELECT count(*) FROM events WHERE ts>=?", (since(days),)).fetchone()[0]
    print(f"{len(rows)} av {total} händelser senaste {days} dagarna" + (f" (typ {typ})" if typ else ""))
    for r in rows:
        print(f"  {r['ts']} {'!' if r['strong'] else '-'} {short(r['ticker'])} [{r['type']}] @ {r['price']:.2f} {cut(r['why'], 80)}")


def news(t=None, days=2):
    con = store.connect()
    sql, args = "SELECT id, ts, source, ticker, title FROM news WHERE ts>=? AND source != '?'", [since(days)]
    if t:
        t = t.upper()
        t = t + ".ST" if t not in C.WATCHLIST and t + ".ST" in C.WATCHLIST else t
        sql += " AND ticker=?"
        args.append(t)
    for n in con.execute(sql + " ORDER BY ts DESC LIMIT 20", args):
        print(f"  {n['id']} {n['ts']} {short(n['ticker'])} [{n['source']}] {cut(n['title'], 90)}")


def read(nid):
    r = store.connect().execute("SELECT * FROM news WHERE id=?", (nid,)).fetchone()
    if not r:
        sys.exit("Hittade ingen nyhet med det id:t")
    print(f"{r['title']}\n{r['link']}\n")
    print((r["text"] or "(ingen text sparad)")[:MAX_TEXT])


def candidates():
    cj = C.DATA / "candidates.json"
    if not cj.exists():
        print("Inga kandidater än. Kör .venv/bin/python -m bot.discover --force")
        return
    cd = json.loads(cj.read_text(encoding="utf-8"))
    print(f"Kandidater {cd['ts']} (bevakar {len(C.WATCHLIST)} av max {C.WATCH_MAX}). Lägg till: trade.py watch add TICKER \"sökord\" \"motivering\"")
    for c in cd.get("candidates", []):
        extra = f" {pct(c['chg'])} v{c['vol_ratio']:.1f}x oms {c['turnover_m']} M/dag" if "chg" in c else ""
        print(f"  {c.get('ticker') or '(ingen ticker)':12} {cut(c['name'], 30):30} {c['why']}{extra}")
    for c in cd.get("stale", []):
        print(f"  inaktiv {c['ticker']}: {c['why']}")


def learn():
    lj = json.loads((C.DATA / "learn.json").read_text(encoding="utf-8")) if (C.DATA / "learn.json").exists() else {}
    print(f"{lj.get('n_events', 0)} händelser, uppdaterat {lj.get('generated', '–')}")
    for r in lj.get("types", []):
        cells = "  ".join(f"{k} {pct(r[k]['avg'], 2)} n={r[k]['n']}" if r[k]["avg"] is not None else f"{k} –" for k in ("1h", "eod", "1d", "3d"))
        print(f"  {r['type']:14} {r['n']:>4}  {cells}")


def journal(n=5):
    for e in journal_entries()[-n:]:
        print(cut(e, 600) + "\n")


def sql(q):
    con = sqlite3.connect(f"file:{store.DB}?mode=ro", uri=True)
    cur = con.execute(q)
    cols = [c[0] for c in cur.description]
    print(" | ".join(cols))
    for row in cur.fetchmany(50):
        print(" | ".join(cut(v, 60) for v in row))


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else "brief"
    if cmd == "brief":
        brief()
    elif cmd == "ticker":
        ticker(a[1], int(a[2]) if len(a) > 2 else 5)
    elif cmd == "events":
        rest = [x for x in a[1:] if x != "--strong"]
        typ = next((x for x in rest if not x.isdigit()), None)
        days = next((int(x) for x in rest if x.isdigit()), 7)
        events(typ, days, "--strong" in a)
    elif cmd == "news":
        rest = a[1:]
        t = next((x for x in rest if not x.isdigit()), None)
        days = next((int(x) for x in rest if x.isdigit()), 2)
        news(t, days)
    elif cmd == "read":
        read(a[1])
    elif cmd == "learn":
        learn()
    elif cmd == "candidates":
        candidates()
    elif cmd == "journal":
        journal(int(a[1]) if len(a) > 1 else 5)
    elif cmd == "sql":
        sql(a[1])
    else:
        print(__doc__)
