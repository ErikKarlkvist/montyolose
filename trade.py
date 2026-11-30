#!/usr/bin/env python3
"""Mina order. Lägger en väntande order som fylls av nästa tick (aldrig på signalens egen kurs).

  python trade.py buy VOLV-B.ST 10 "motivering"                       aktie, antal
  python trade.py cert bull|bear NVDA 3 2000 "motivering"             dagligt hävstångscertifikat X2/X3/X5, belopp i kr
  python trade.py mini long|short ^OMX 5 1500 "motivering"            mini future, hävstång, belopp i kr
  python trade.py option put|call ^OMX 3200 2026-12 1 "motivering"    option, lösenpris, förfallomånad, kontrakt
  python trade.py sell <ticker eller instrument-id> <antal|all> "motivering"
  python trade.py cancel <order-id>
  python trade.py status
  python trade.py note "rad till dagboken"
  python trade.py watch                                               bevakningslistan och senaste ändringar
  python trade.py watch add TICKER "sökord,sökord" "motivering"       börja bevaka (likviditet och storlek kontrolleras)
  python trade.py watch drop TICKER "motivering"                      sluta bevaka (inte om den ägs)
  python trade.py bot "Portföljen 9 978 kr, månad −22 kr" "Plan: behåller BOL" "night|HODL 💎🙌" ...
                                                                      3–5 repliker till panelens maskot: status och strategi,
                                                                      högst ett meme (valfri effekt före |)
"""
import json
import sys
from datetime import datetime

from bot import config as C, hours, instruments as I, ledger as L, rotate, watchlist as W

JOURNAL = C.DATA / "journal.md"


def latest():
    """Senaste kurser från tick: aktier, index och derivat som ägs."""
    p = C.DATA / "latest.json"
    if not p.exists():
        return {}, {}
    d = json.loads(p.read_text(encoding="utf-8"))
    prices = {s["ticker"]: s["last"] for s in d["signals"]}
    for m, v in d.get("markets", {}).items():
        if v.get("bench"):
            prices[C.MARKETS[m]["benchmark"]] = v["bench"]
    fx = d.get("fx", {})
    reg = I.load()
    _, pos = L.state()
    for iid in set(pos) & set(reg):
        q = I.quote(iid, reg[iid], prices, fx)
        if q is not None:
            prices[iid] = q
    return prices, fx


def resolve_underlying(u):
    """NVDA, VOLV-B.ST, OMX eller ^OMX -> Yahoo-ticker."""
    u = u.upper()
    if u in ("OMX", "OMXS30", "^OMX"):
        return "^OMX"
    if u in C.WATCHLIST:
        return u
    if u + ".ST" in C.WATCHLIST:
        return u + ".ST"
    sys.exit(f"Nej: okänd underliggande {u}")


def deriv_exposure(pos, prices):
    reg = I.load()
    return sum(p["qty"] * prices.get(t, p["avg_local"]) for t, p in pos.items() if t in reg)


def common_checks(tk, cash, pos, eq, pending_cost, cost):
    open_names = set(pos) | {o["ticker"] for o in L.orders() if o["status"] == "väntar" and o["side"] == "KÖP"}
    if tk not in open_names and len(open_names) >= C.MAX_POSITIONS:
        sys.exit(f"Nej: redan {len(open_names)} innehav/väntande köp (max {C.MAX_POSITIONS})")
    if buys_this_week() >= C.MAX_BUYS_PER_WEEK:
        sys.exit(f"Nej: max {C.MAX_BUYS_PER_WEEK} köp per vecka")
    if cost + pending_cost > cash:
        sys.exit(f"Nej: kassa {cash:.2f} räcker inte (väntande köp {pending_cost:.0f} kr)")


def deriv_order(iid, qty, amount, est_cost, reason):
    prices, fx = latest()
    cash, pos = L.state()
    eq = cash + L.value(pos, prices, fx)
    pending_cost = pending_buys(prices, fx)
    if est_cost > eq * C.MAX_DERIV_PCT:
        sys.exit(f"Nej: {est_cost:.0f} kr > {C.MAX_DERIV_PCT:.0%} av {eq:.0f} kr för en derivatposition")
    if deriv_exposure(pos, prices) + est_cost > eq * C.MAX_DERIV_TOTAL:
        sys.exit(f"Nej: derivat totalt skulle överstiga {C.MAX_DERIV_TOTAL:.0%} av portföljen")
    common_checks(iid, cash, pos, eq, pending_cost, est_cost * 1.01)
    spec = I.get(iid)
    o = L.add_order(iid, "KÖP", qty, reason, amount)
    text = I.describe(iid, spec, "KÖP", qty or 0, (est_cost / qty) if qty else 0, est_cost)
    note(f"{text}. {reason}")
    when = "nästa tick" if I.tradable(spec, hours.is_open) else "första tick då marknaden är öppen"
    print(f"Order {o['id']} lagd, fylls vid {when}:\n  {text}")


def pending_buys(prices, fx):
    total = 0.0
    for o in L.orders():
        if o["status"] == "väntar" and o["side"] == "KÖP":
            if o.get("amount"):
                total += float(o["amount"])
            else:
                total += int(o["qty"]) * sek(o["ticker"], prices.get(o["ticker"], 0), fx)
    return total


def cert(direction, und, lev, amount, reason):
    und = resolve_underlying(und)
    iid = I.make_cert(direction, und, int(lev))
    deriv_order(iid, 0, float(amount), float(amount), reason)


def mini(direction, und, lev, amount, reason):
    und = resolve_underlying(und)
    iid = I.make_mini(direction, und, float(lev))
    deriv_order(iid, 0, float(amount), float(amount), reason)


def option(right, und, strike, ym, contracts, reason):
    und = resolve_underlying(und)
    iid = I.make_option(right, und, float(strike), ym)
    prices, fx = latest()
    q = I.quote(iid, I.get(iid), prices, fx)
    if q is None:
        sys.exit("Nej: ingen kurs på underliggande")
    contracts = int(contracts)
    est = q * (1 + I.OPT_SPREAD) * contracts
    print(f"Teoretisk premie {q / I.OPT_MULT:.2f} kr per aktie, {q:.0f} kr per kontrakt (vol {I.vol(und):.0%})")
    deriv_order(iid, contracts, "", est, reason)


def sek(ticker, px, fx):
    return px * L.fx_rate(C.MARKETS[C.market_of(ticker)]["currency"], fx)


def buys_this_week():
    wk = datetime.now(C.TZ).isocalendar()[:2]
    n = 0
    for o in L.orders():
        if o["side"] == "KÖP" and o["status"] in ("väntar", "fylld"):
            d = datetime.strptime(o["created"], "%Y-%m-%d %H:%M")
            n += d.isocalendar()[:2] == wk
    return n


def note(text):
    C.DATA.mkdir(exist_ok=True)
    rotate.journal()                     # förra månadens dagbok flyttas till data/journal/ÅÅÅÅ-MM.md
    with JOURNAL.open("a", encoding="utf-8") as f:
        f.write(f"\n**{datetime.now(C.TZ):%Y-%m-%d %H:%M}** {text}\n")


BOT = C.DATA / "bot.json"
BOT_FX = {"rocket", "stonks", "rainUp", "bull", "crab", "candles", "sweat", "sad", "paper", "night"}


def bot(lines):
    """Skriver maskotens repliker (data/bot.json) som report.py lägger i data.json. next_check = nästa schemalagda runda."""
    out = []
    for raw in lines:
        fx, sep, text = raw.partition("|")
        if not sep or fx.strip() not in BOT_FX:
            text, sep, fx = raw.rpartition("|")      # tillåt också "text|effekt"
            if not sep or fx.strip() not in BOT_FX:
                fx, text = "", raw
        text = " ".join(text.split())
        if not text:
            continue
        if len(text) > 90:
            sys.exit(f"För lång replik ({len(text)} tecken, max ca 80): {text}")
        out.append({"text": text, **({"fx": fx.strip()} if fx else {})})
    if not 3 <= len(out) <= 5:
        sys.exit(f"Skriv 3–5 repliker, fick {len(out)}.")
    if sum("fx" in l for l in out) > 1:
        sys.exit("Högst en replik med effekt (det är meme-repliken). Status och strategi skrivs utan effekt.")
    now = datetime.now(C.TZ).replace(microsecond=0)
    block = {"written": now.isoformat(), "next_check": hours.next_round(now).isoformat(), "lines": out}
    BOT.write_text(json.dumps(block, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"bot.json: {len(out)} repliker, nästa koll {block['next_check'][:16].replace('T', ' ')}")


def buy(tk, qty, reason):
    if tk not in C.WATCHLIST:
        sys.exit(f"Nej: {tk} finns inte i bevakningslistan")
    prices, fx = latest()
    px = prices.get(tk)
    if px is None:
        sys.exit("Nej: ingen aktuell kurs, kör tick.py först")
    mkt = C.market_of(tk)
    cash, pos = L.state()
    eq = cash + L.value(pos, prices, fx)
    pending_cost = pending_buys(prices, fx)
    rate = L.fx_rate(C.MARKETS[mkt]["currency"], fx)
    cost = px * qty * (1 + C.SLIPPAGE) * rate
    fees = sum(L.costs(mkt, px * qty, rate))
    held = pos.get(tk, {}).get("qty", 0) * px * rate
    if held + cost > eq * C.MAX_POSITION_PCT:
        sys.exit(f"Nej: {held + cost:.0f} kr > {C.MAX_POSITION_PCT:.0%} av {eq:.0f} kr")
    common_checks(tk, cash, pos, eq, pending_cost, cost + fees)
    o = L.add_order(tk, "KÖP", qty, reason)
    cur = C.MARKETS[mkt]["currency"]
    note(f"KÖP {qty} {tk} (~{px:.2f} {cur}): {reason}")
    when = "nästa tick" if hours.is_open(mkt) else f"första tick när {C.MARKETS[mkt]['name']} öppnar"
    print(f"Order {o['id']} lagd: KÖP {qty} {tk} ~{cost:.0f} kr + avgifter {fees:.2f} kr, fylls vid {when}")


def sell(tk, qty, reason):
    _, pos = L.state()
    if qty == "all":
        qty = pos.get(tk, {}).get("qty", 0)
    qty = int(qty)
    if qty <= 0 or pos.get(tk, {}).get("qty", 0) < qty:
        sys.exit(f"Nej: äger {pos.get(tk, {}).get('qty', 0)} {tk}")
    o = L.add_order(tk, "SÄLJ", qty, reason)
    note(f"SÄLJ {qty} {tk}: {reason}")
    print(f"Order {o['id']} lagd: SÄLJ {qty} {tk}, fylls vid nästa tick")


def cancel(oid):
    rows = L.orders()
    for o in rows:
        if o["id"] == oid and o["status"] == "väntar":
            o["status"] = "makulerad"
            L._write(L.ORDERS, L.ORDER_COLS, rows)
            print("Makulerad")
            return
    sys.exit("Hittade ingen väntande order med det id:t")


def watch(args):
    if not args:
        d = W.load()
        cur = W.current()
        se = sorted(t for t in cur if C.market_of(t) == "SE")
        us = sorted(t for t in cur if C.market_of(t) == "US")
        print(f"Bevakar {len(cur)} av max {C.WATCH_MAX} ({len(se)} Stockholm, {len(us)} USA). "
              f"Ändringar idag {W.changes_today(d)}/{C.WATCH_MAX_CHANGES_PER_DAY}.")
        for t, v in d["added"].items():
            print(f"  + {t} sedan {v['added'][:10]}: {v['reason'][:90]}")
        for t, v in d["removed"].items():
            print(f"  - {t} (startlistan) borttagen {v['date'][:10]}: {v['reason'][:80]}")
        print("Stockholm: " + " ".join(x.removesuffix(".ST") for x in se))
        print("USA: " + " ".join(us))
        return
    op = args[0]
    try:
        if op == "add" and len(args) >= 4:
            r = W.add(args[1], args[2].split(","), args[3])
            note(f"BEVAKNING + {r}: {args[3]}")
            print(f"Bevakar nu {r}. Kurser, nyheter och insyn kommer från nästa tick.")
        elif op == "drop" and len(args) >= 3:
            _, pos = L.state()
            reg = I.load()
            held = set(pos) | {reg[i]["underlying"] for i in pos if i in reg}
            for o in L.orders():
                if o["status"] == "väntar":
                    held.add(o["ticker"])
                    if o["ticker"] in reg:
                        held.add(reg[o["ticker"]]["underlying"])
            t = W.drop(args[1], args[2], held)
            note(f"BEVAKNING − {t}: {args[2]}")
            print(f"Slutar bevaka {t}.")
        else:
            sys.exit('Använd: trade.py watch add TICKER "sökord,sökord" "motivering" | watch drop TICKER "motivering"')
    except ValueError as ex:
        sys.exit(f"Nej: {ex}")


def status():
    cash, pos = L.state()
    prices, fx = latest()
    print(f"Kassa: {cash:.2f} kr   Värde: {cash + L.value(pos, prices, fx):.2f} kr   USD/SEK {fx.get('USD', '?')}")
    for m in C.MARKETS:
        print(f"  {C.MARKETS[m]['name']}: {hours.status(m)} ({hours.hours_today(m)} svensk tid)")
    for tk, p in pos.items():
        px = prices.get(tk, p["avg_local"])
        print(f"  {tk:16} {p['kind']:6} {p['qty']:>5} st  inköp {p['avg_local']:.2f} {p['currency']}  nu {px:.2f}  {px / p['avg_local'] - 1:+.2%}")
    for o in L.orders():
        if o["status"] == "väntar":
            print(f"  väntar {o['id']} {o['side']} {o['qty']} {o['ticker']}")
    print(f"Köp denna vecka: {buys_this_week()}/{C.MAX_BUYS_PER_WEEK}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    cmd = a[0]
    if cmd == "buy":
        buy(a[1], int(a[2]), a[3])
    elif cmd == "cert":
        cert(a[1], a[2], a[3], a[4], a[5])
    elif cmd == "mini":
        mini(a[1], a[2], a[3], a[4], a[5])
    elif cmd == "option":
        option(a[1], a[2], a[3], a[4], a[5], a[6])
    elif cmd == "sell":
        sell(a[1], a[2], a[3])
    elif cmd == "cancel":
        cancel(a[1])
    elif cmd == "note":
        note(a[1])
    elif cmd == "bot":
        bot(a[1:])
    elif cmd == "watch":
        watch(a[1:])
    else:
        status()
