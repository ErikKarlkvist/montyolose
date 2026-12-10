"""Utvärdering av egna affärer, ekonomisk kalender och optionsflöde. Allt utan nätverk."""
import json
from datetime import datetime, timedelta

import pytest

import trade
from bot import config as C, macrocal as MC, optflow as OF, review


# --- egna affärer mot index ----------------------------------------------------------------------

def tr(ts, ticker, side, qty, gross, kind="stock", market="SE", reason="", fee=1.0):
    return {"ts": ts, "ticker": ticker, "kind": kind, "market": market, "side": side, "qty": str(qty), "price": "0",
            "currency": "SEK" if market == "SE" else "USD", "gross_sek": str(gross), "courtage_sek": str(fee),
            "fx_fee_sek": "0", "reason": reason}


EQ = [{"ts": "2026-12-01 10:00", "bench_se": "2500", "bench_us": "6000"},
      {"ts": "2026-12-02 10:00", "bench_se": "2550", "bench_us": "6000"},
      {"ts": "2026-12-03 10:00", "bench_se": "2600", "bench_us": "5700"}]


def test_stangd_position_mot_index_efter_avgifter():
    rows = review.positions([tr("2026-12-01 10:00", "BOL.ST", "KÖP", 10, 1000, reason="Insynsköp av vd"),
                             tr("2026-12-02 10:00", "BOL.ST", "SÄLJ", 10, 1100)], EQ)
    [r] = rows
    assert r["invested"] == 1001 and r["pnl"] == 98                       # 1 099 tillbaka efter courtage
    assert r["ret"] == pytest.approx(98 / 1001, abs=1e-4) and r["bench"] == 0.02
    assert r["alpha"] == pytest.approx(98 / 1001 - 0.02, abs=1e-4) and r["why"] == "insyn" and r["kind"] == "aktie"


def test_oppen_position_varderas_och_derivat_mats_mot_underliggandes_index():
    trades = [tr("2026-12-01 10:00", "MINI-L-TSLA", "KÖP", 2, 1400, kind="mini", market="SE", reason="Rykte om fusion"),
              tr("2026-12-02 10:00", "MINI-L-TSLA", "SÄLJ", 1, 800, kind="mini", market="SE")]
    [r] = review.positions(trades, EQ, marks={"MINI-L-TSLA": 900.0}, reg={"MINI-L-TSLA": {"underlying": "TSLA"}})
    assert r["closed"] is None and r["pnl"] == pytest.approx(799 + 900 - 1401)
    assert r["index"] == "S&P 500" and r["bench"] == -0.05 and r["alpha"] > 0.2 and r["why"] == "nyhet"
    assert review.positions(trades, EQ) == []                             # utan kurs går en öppen position inte att mäta


def test_sammanstallning_per_verktyg_och_skal():
    trades = [tr("2026-12-01 10:00", "A.ST", "KÖP", 1, 1000, reason="insyn"), tr("2026-12-03 10:00", "A.ST", "SÄLJ", 1, 900),
              tr("2026-12-01 10:00", "B.ST", "KÖP", 1, 1000, reason="koppar stiger"), tr("2026-12-03 10:00", "B.ST", "SÄLJ", 1, 1200)]
    s = review.summary(review.positions(trades, EQ))
    assert s["total"]["n"] == 2 and s["total"]["pnl"] == pytest.approx(96) and s["total"]["beat"] == 1
    assert [g["name"] for g in s["by_why"]] == ["makro och råvaror", "insyn"]          # bäst resultat först
    assert review.summary([])["total"] is None and review.reason_class("") == "övrigt"


# --- ekonomisk kalender --------------------------------------------------------------------------

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=C.TZ)


def utc(day, hour, minute=0):
    from datetime import timezone
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


def test_kalendern_valjer_tunga_besked_och_svensk_tid(monkeypatch):
    monkeypatch.setattr(MC, "_fetch", lambda now: [
        ("US", "FOMC Decision Fed Funds Tgt Rate", utc(9, 19), "N/A", float("nan"), 3.88),
        ("US", "CPI MM, SA", utc(10, 13, 30), "Nov", 0.3, 0.4), ("US", "Core CPI MM, SA", utc(10, 13, 30), "Nov", None, 0.3),
        ("US", "WSD-Corn Output 26/27", utc(10, 17), "Dec", None, 15.9), ("NZ", "CPI MM, SA", utc(10, 2), "Nov", None, 1.0),
        ("SE", "CPIF YY*", utc(11, 7), "Nov", None, None), ("SE", "Riksbank Rate", utc(17, 8, 30), None, None, 1.75),
        ("US", "Non-Farm Payrolls", utc(4, 13, 30), "Nov", None, 165.0), ("US", "Non-Farm Payrolls", utc(4, 13, 30), "Nov", None, 165.0)])
    evs = MC.events(now=NOW)
    assert [(e["ts"], e["label"], e["tier"]) for e in evs] == [
        ("2026-12-04 14:30", "USA jobbrapport", 1), ("2026-12-09 20:00", "Fed räntebesked", 1), ("2026-12-10 14:30", "USA KPI", 1),
        ("2026-12-11 08:00", "Sverige KPIF", 2), ("2026-12-17 09:30", "Riksbankens räntebesked", 1)]
    fed = evs[1]
    assert fed["expected"] is None and fed["last"] == 3.88 and fed["period"] is None and evs[2]["expected"] == 0.3
    monkeypatch.setattr(MC, "_fetch", lambda now: 1 / 0)                  # cachen gäller i tolv timmar
    assert MC.events(now=NOW + timedelta(hours=11)) == evs and MC.cached() == evs
    up = MC.upcoming(evs, days=3, now=NOW)
    assert [e["label"] for e in up] == ["USA jobbrapport"] and up[0]["hours"] == 50.5
    assert MC.when_text(evs[0], NOW) == "fre 4/12 14:30" and MC.when_text(evs[0], NOW + timedelta(days=1)) == "imorgon 14:30"


def test_havstangsorder_varnar_fore_tungt_besked(monkeypatch):
    soon = (datetime.now(C.TZ) + timedelta(hours=5)).strftime("%Y-%m-%d %H:%M")
    later = (datetime.now(C.TZ) + timedelta(hours=40)).strftime("%Y-%m-%d %H:%M")
    def save(evs):
        MC.ECON.write_text(json.dumps({"fetched": datetime.now(C.TZ).isoformat(), "events": evs}), encoding="utf-8")
    assert trade.calendar_warning() == ""                                 # ingen kalender, ingen varning
    save([{"ts": later, "label": "Fed räntebesked", "tier": 1}, {"ts": soon, "label": "USA ISM", "tier": 2}])
    assert trade.calendar_warning() == ""                                 # för långt bort, eller inte tungt
    save([{"ts": soon, "label": "Fed räntebesked", "tier": 1}])
    assert "Fed räntebesked" in trade.calendar_warning() and "cancel" in trade.calendar_warning()


def test_varningen_skrivs_ut_men_stoppar_inte_ordern(latest, open_markets, capsys):
    latest({"NVDA": 150.0})
    soon = (datetime.now(C.TZ) + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")
    MC.ECON.write_text(json.dumps({"fetched": datetime.now(C.TZ).isoformat(),
                                   "events": [{"ts": soon, "label": "USA KPI", "tier": 1}]}), encoding="utf-8")
    trade.cert("bull", "NVDA", "3", "1000", "test")
    out = capsys.readouterr().out
    assert "lagd" in out and "OBS: tungt besked inom ett dygn: USA KPI" in out
    from bot import ledger as L
    assert [o["status"] for o in L.orders()] == ["väntar"]


# --- optionsflöde --------------------------------------------------------------------------------

def opt(strike, vol, oi, px=2.0, day="2026-12-01"):
    return {"strike": strike, "lastPrice": px, "volume": vol, "openInterest": oi, "lastTradeDate": day + " 20:59"}


def test_optioner_summeras_och_ovanliga_kontrakt_hittas():
    s = OF.summarize([("2026-12-18", [opt(160, 12000, 2000, 1.5), opt(170, 900, 10), opt(150, float("nan"), 500)],
                       [opt(140, 3000, 5000), opt(130, 5000, 0)])])
    assert (s["call_vol"], s["put_vol"], s["pc"], s["date"], s["oi_seen"]) == (12900, 8000, 0.62, "2026-12-01", True)
    assert s["unusual"] == [{"right": "C", "strike": 160.0, "expiry": "2026-12-18", "vol": 12000, "oi": 2000, "premium": 1800000}]
    assert OF.describe(s["unusual"][0]) == "12 000 st 160C 18/12 mot 2 000 öppna, ca 1,8 MUSD"
    assert OF.summarize([("2026-12-18", [opt(160, 5000, 0)], [])])["oi_seen"] is False      # utan OI går inget att bedöma


def test_optionsflodet_sparar_historik_och_ger_triggers(monkeypatch):
    monkeypatch.setattr(C, "WATCHLIST_US", {"NVDA": [], "TSLA": [], "TRASIG": []})
    day = {"n": 0}

    def chains(ticker, today):
        if ticker == "TRASIG":
            raise RuntimeError("Yahoo svarar inte")
        d = f"2026-11-{20 + day['n']:02d}"
        vol = 40000 if day["n"] == 6 and ticker == "TSLA" else 10000
        calls = [opt(160, vol, 100000, day=d)] + ([opt(170, 9000, 1000, 3.0, day=d)] if day["n"] == 6 and ticker == "NVDA" else [])
        return [("2026-12-18", calls, [opt(140, 5000, 100000, day=d)])]
    monkeypatch.setattr(OF, "_chains", chains)
    for i in range(7):
        day["n"] = i
        block = OF.flow(force=True, now=datetime(2026, 11, 20 + i, 18, 0, tzinfo=C.TZ))
    t = block["tickers"]
    assert set(t) == {"NVDA", "TSLA"} and t["TSLA"]["vol_ratio"] == 3.0 and t["NVDA"]["vol_ratio"] == 1.6
    trig = {x["ticker"]: x["why"] for x in OF.triggers(block)}
    assert trig["NVDA"].startswith("optioner: ovanlig volym i köpoptioner, 9 000 st 170C 18/12 mot 1 000 öppna, ca 2,7 MUSD")
    assert trig["TSLA"] == "optioner: volym 3,0x normalt, P/C 0,12"
    from bot import edge
    assert edge.event_type(trig["TSLA"]) == "optioner"
    monkeypatch.setattr(OF, "_chains", lambda *a: 1 / 0)                  # inom en timme läses cachen
    assert OF.flow(now=datetime(2026, 11, 26, 18, 30, tzinfo=C.TZ)) == block


def test_tick_tar_med_kalender_och_optioner(offline, monkeypatch):
    import report
    import tick
    now = datetime.now(C.TZ)
    monkeypatch.setattr(MC, "_fetch", lambda n: [("US", "Non-Farm Payrolls", now + timedelta(days=2), "Nov", None, 165.0)])
    monkeypatch.setattr(OF, "_chains", lambda ticker, today: [("2099-01-15", [opt(160, 9000, 1000, 3.0, day=now.strftime("%Y-%m-%d"))], [])]
                        if ticker == "NVDA" else [])
    tick.main(force=True)
    d = json.loads((C.DATA / "latest.json").read_text(encoding="utf-8"))
    assert d["calendar"][0]["label"] == "USA jobbrapport" and list(d["optflow"]["tickers"]) == ["NVDA"]
    assert any(t["ticker"] == "NVDA" and t["why"].startswith("optioner:") for t in d["triggers"])
    report.main()
    out = json.loads((C.DASHBOARD / "data.json").read_text(encoding="utf-8"))
    assert out["calendar"] == d["calendar"] and out["review"]["positions"] == [] and "tickers" in out["optflow"]


def test_bortfallna_aktier_hamtas_en_gang_till(monkeypatch):
    """På en ny maskin tappar den parallella hämtningen ibland en aktie. Den ska hämtas om, inte saknas i ticken."""
    import pandas as pd
    from bot import data as D
    idx = pd.DatetimeIndex(["2026-12-02 10:00", "2026-12-02 10:15"], tz="UTC")
    frame = pd.DataFrame({"Close": [1.0, 2.0], "Volume": [10, 20]}, index=idx)
    calls = []

    def download(tickers, threads=True, **k):
        calls.append((list(tickers), threads))
        got = [t for t in tickers if t != "CRM" or not threads]          # CRM faller bort i den parallella hämtningen
        return pd.concat({t: frame for t in got}, axis=1)

    monkeypatch.setattr(D.yf, "download", download)
    bars = D.fetch_bars(["NVDA", "CRM"])
    assert set(bars) == {"NVDA", "CRM"}
    assert calls == [(["NVDA", "CRM"], True), (["CRM"], False)]


def _volymdagar(idag):
    """Sex vanliga dagar med 1 000 aktier per stapel (10 000 i öppningen), och en sista dag med volymerna i `idag`."""
    import pandas as pd
    idx, vol = [], []
    for d in range(6, -1, -1):
        day = (datetime.now(C.TZ).replace(hour=9, minute=0, second=0, microsecond=0) - timedelta(days=d))
        v = idag if d == 0 else [10_000] + [1_000] * 7
        idx += [day + timedelta(minutes=15 * i) for i in range(len(v))]
        vol += v
    return pd.DataFrame({"Open": 100.0, "High": 100.0, "Low": 100.0, "Close": 100.0, "Volume": vol}, index=pd.DatetimeIndex(idx))


def test_en_blockaffar_ar_inte_hog_volym():
    """En enda jättestapel (som Yahoo ibland räknar in och ibland inte) ska inte ge en volymtrigger."""
    from bot import data as D
    block = D.signals({"ERIC-B.ST": _volymdagar([10_000, 1_000, 1_000, 100_000, 1_000, 1_000, 1_000, 1_000])}, {})[0]
    assert block["vol_ratio"] < C.TRIG_VOLUME_RATIO
    assert block["vol_ratio"] == pytest.approx((16_000 + C.VOL_BAR_CAP * 1_000) / 17_000, abs=0.01)


def test_hog_volym_over_flera_staplar_syns_fortfarande():
    from bot import data as D
    surge = D.signals({"ERIC-B.ST": _volymdagar([30_000] + [3_000] * 7)}, {})[0]
    assert surge["vol_ratio"] == pytest.approx(3.0)
    lugn = D.signals({"ERIC-B.ST": _volymdagar([10_000] + [1_000] * 7)}, {})[0]
    assert lugn["vol_ratio"] == pytest.approx(1.0)


def test_strategin_och_onskelistan_har_startversioner_och_ligger_i_data():
    assert C.STRATEGY.parent == C.DATA and C.FEATURES.parent == C.DATA and C.REFLECTION.parent == C.DATA
    for name in ("STRATEGY.md", "FEATURE_REQUESTS.md", "REFLECTION.md"):
        assert (C.ROOT / "seed" / name).read_text(encoding="utf-8").strip()


def _ods(rows_xml):
    import io, zipfile
    ns = " ".join(f'xmlns:{n}="urn:oasis:names:tc:opendocument:xmlns:{n}:1.0"' for n in ("office", "table", "text"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("content.xml", f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {ns}><office:body>'
                                  f'<office:spreadsheet><table:table table:name="Blad1">{rows_xml}</table:table>'
                                  f'</office:spreadsheet></office:body></office:document-content>')
    return buf.getvalue()


def _cell(v):
    if isinstance(v, float):
        return f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
    if v.startswith("20"):
        return f'<table:table-cell office:value-type="date" office:date-value="{v}T00:00:00"><text:p>{v}</text:p></table:table-cell>'
    return f'<table:table-cell office:value-type="string"><text:p>{v}</text:p></table:table-cell>'


def test_blankningsregistret_lases_utan_extra_paket(tmp_path, monkeypatch):
    """FI:s fil är en ODS. Den läses med standardbiblioteket: odfpy gick inte att bygga i Claudes molnmiljö 2026-12-04,
    vilket fällde hela installationen och därmed alla rundor."""
    from bot import extras as X
    rows = "".join(f"<table:table-row>{''.join(_cell(v) for v in r)}</table:table-row>" for r in [
        ["Aggregerade korta nettopositioner"], ["Publiceringsdatum", "2026-12-04"],
        ["Emittent", "LEI", "Position i procent", "Datum"],
        ["Volvo, AB", "549300HGV012CNC8JD22", 1.23, "2026-12-03"],
        ["Bolaget Som Ingen Bevakar AB", "X", 9.9, "2026-12-03"]])
    rows += ('<table:table-row table:number-rows-repeated="1000"><table:table-cell table:number-columns-repeated="16384"/>'
             '</table:table-row>')
    got = X.ods_rows(_ods(rows))
    assert got[3][:4] == ["Volvo, AB", "549300HGV012CNC8JD22", 1.23, "2026-12-03T00:00:00"] and len(got[-1]) == 50

    class R:
        content = _ods(rows)
        def raise_for_status(self): pass
    monkeypatch.setattr(X, "SHORTS", tmp_path / "shorts.json")
    monkeypatch.setattr(X.requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(C, "WATCHLIST_SE", {"VOLV-B.ST": ["volvo"]})
    assert X.shorts(force=True) == {"VOLV-B.ST": {"pct": 1.23, "date": "2026-12-03", "issuer": "Volvo, AB", "prev_pct": None, "changed": None}}


def test_blankningsandring_syns_bara_samma_dag(tmp_path, monkeypatch):
    """prev_pct låg förr kvar för alltid när andelen var oförändrad, och då loggades en blankningstrigger varje dag."""
    from datetime import date, timedelta
    from bot import extras as X
    monkeypatch.setattr(X, "SHORTS", tmp_path / "shorts.json")
    monkeypatch.setattr(X, "ods_rows", lambda content: [["Volvo, AB", "L", pct[0], "2026-12-03"]])
    monkeypatch.setattr(X.requests, "get", lambda *a, **k: type("R", (), {"content": b"", "raise_for_status": lambda s: None})())
    monkeypatch.setattr(C, "WATCHLIST_SE", {"VOLV-B.ST": ["volvo"]})
    pct = [0.4]
    X.shorts(force=True)
    pct[0] = 1.0
    assert X.shorts(force=True)["VOLV-B.ST"]["prev_pct"] == 0.4          # ändrad idag: trigger
    assert X.shorts(force=True)["VOLV-B.ST"]["prev_pct"] == 0.4          # samma dag, oförändrad: kvar
    d = json.loads((tmp_path / "shorts.json").read_text())
    d["VOLV-B.ST"]["changed"] = (date.today() - timedelta(days=1)).isoformat()
    (tmp_path / "shorts.json").write_text(json.dumps(d))
    assert X.shorts(force=True)["VOLV-B.ST"]["prev_pct"] is None         # nästa dag: borta
