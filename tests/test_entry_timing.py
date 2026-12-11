"""Hur sent kom jag in: varje köp mot den underliggande aktiens kurva samma dag (q.py eval)."""
import pytest

import q
from bot import review, store

# Gårdagens stängning 100. Gap till 104 vid öppning, upp till 110, köp vid 108, stängning 106.
DAY = [("2026-12-08 09:00", 104.0, 0.04, 0.05), ("2026-12-08 09:15", 106.0, 0.06, 0.07),
       ("2026-12-08 09:45", 108.0, 0.08, 0.09), ("2026-12-08 11:00", 110.0, 0.10, 0.11),
       ("2026-12-08 17:25", 106.0, 0.06, 0.07)]
LATER = [("2026-12-09 17:25", 105.0, 105 / 106 - 1, 0.0), ("2026-12-10 17:25", 112.0, 112 / 105 - 1, 0.0),
         ("2026-12-11 17:25", 99.0, 99 / 112 - 1, 0.0), ("2026-12-12 10:00", 99.0, 99 / 112 - 1, 0.0)]   # lördag: helgsynken


def buy(ticker, price, ts="2026-12-08 09:46", reason="[styrka] test"):
    return {"ts": ts, "ticker": ticker, "side": "KÖP", "price": str(price), "reason": reason}


def test_aktie_mats_pa_fyllnadskursen_mot_dagens_basta():
    [r] = review.entry_timing([buy("VOLV-B.ST", 108.0)], {}, {"VOLV-B.ST": DAY + LATER},
                              {"VOLV-B.ST": [("2026-12-08 09:05", 104.5), ("2026-12-08 10:30", 109.0)]})
    assert r["gap"] == pytest.approx(0.04) and r["move"] == pytest.approx(0.08) and r["best"] == pytest.approx(0.10)
    assert r["taken"] == 0.8 and r["why"] == "relativ styrka"
    assert r["after_close"] == pytest.approx(106 / 108 - 1, abs=1e-4)
    assert r["after_n"] == pytest.approx(99 / 108 - 1, abs=1e-4) and r["after_days"] == 3   # lördagen räknas inte
    assert r["lag_min"] == 41 and r["since_trigger"] == pytest.approx(108 / 104.5 - 1, abs=1e-4)  # triggern efter köpet räknas inte
    assert r["trend5"] == 0.09


def test_bear_mats_at_andra_hallet_pa_underliggande():
    reg = {"BEAR-VOLV-X2-1": {"kind": "cert", "direction": "BEAR", "underlying": "VOLV-B.ST", "lev": 2}}
    down = [(ts, 200 - p, -c, -t) for ts, p, c, t in DAY]          # 96, 94, 92, 90, 94 från 100
    [r] = review.entry_timing([buy("BEAR-VOLV-X2-1", 50.0)], reg, {"VOLV-B.ST": down}, {})
    assert r["underlying"] == "VOLV-B.ST" and r["dir"] == -1
    assert r["move"] == pytest.approx(0.08) and r["best"] == pytest.approx(0.10) and r["taken"] == 0.8
    assert r["after_close"] == pytest.approx(-(94 / 92 - 1), abs=1e-4)
    assert r["lag_min"] is None and r["after_n"] is None


def test_put_och_mini_short_ar_ned_call_och_bull_upp():
    reg = {"P": {"kind": "option", "right": "PUT", "underlying": "X"}, "C": {"kind": "option", "right": "CALL", "underlying": "X"},
           "MS": {"kind": "mini", "direction": "SHORT", "underlying": "X"}, "B": {"kind": "cert", "direction": "BULL", "underlying": "X"}}
    assert [review.underlying(k, reg)[1] for k in ("P", "C", "MS", "B", "X")] == [-1, 1, -1, 1, 1]


def test_dag_utan_rorelse_at_rätt_hall_och_kop_utan_kurva():
    flat = [("2026-12-08 09:00", 99.0, -0.01, 0.0), ("2026-12-08 17:25", 98.0, -0.02, 0.0)]
    [r] = review.entry_timing([buy("A.ST", 99.0, ts="2026-12-08 09:01")], {}, {"A.ST": flat}, {})
    assert r["taken"] is None and r["best"] == pytest.approx(-0.01)
    [m] = review.entry_timing([buy("SAKNAS.ST", 10.0)], {}, {}, {})
    assert m["missing"] and review.timing_summary([m])["rows"] == []


def test_sammanstallning_och_sena_kop():
    rows = review.entry_timing([buy("A.ST", 108.0), buy("B.ST", 104.0, ts="2026-12-08 09:01", reason="[rapport] x")], {},
                               {"A.ST": DAY, "B.ST": DAY}, {})
    s = review.timing_summary(rows)
    assert s["total"]["n"] == 2 and s["total"]["late"] == 1                     # 80 % sent, 40 % inte
    assert [g["name"] for g in s["by_why"]] == ["relativ styrka", "rapport"]
    assert review.timing_summary([])["total"] is None


def test_eval_visar_hur_sent_ur_databasen(monkeypatch, capsys):
    store.put_signals("2026-12-08 09:00", [{"ticker": "VOLV-B.ST", "market": "SE", "last": 104.0, "chg": 0.04, "rel": 0,
                                            "vs_vwap": 0, "vol_ratio": 1, "trend5": 0.05}])
    store.put_signals("2026-12-08 11:00", [{"ticker": "VOLV-B.ST", "market": "SE", "last": 110.0, "chg": 0.10, "rel": 0,
                                            "vs_vwap": 0, "vol_ratio": 1, "trend5": 0.11}])
    store.put_events([{"ts": "2026-12-08 09:00", "date": "2026-12-08", "ticker": "VOLV-B.ST", "type": "rörelse", "strong": 1,
                       "price": 104.0, "why": "test"}])
    monkeypatch.setattr(review.L, "trades", lambda: [buy("VOLV-B.ST", 108.0)])
    monkeypatch.setattr(review, "datetime", type("D", (review.datetime,), {"now": classmethod(
        lambda cls, tz=None: review.datetime(2026, 12, 10, 12, 0, tzinfo=tz))}))
    q.late()
    out = capsys.readouterr().out
    assert "Hur sent kom jag in" in out and "VOLV-B" in out and "80%" in out and "46 min" in out


# USA: synken 08:45 och tickarna före 15:30 sparar gårdagens kurs (100, +5 %) med dagens datum.
US_DAY = [("2026-12-08 08:45", 100.0, 0.05, 0.10), ("2026-12-08 09:00", 100.0, 0.05, 0.10),
          ("2026-12-08 15:31", 100.0, 0.05, 0.10),                        # Yahoo ger förra sessionens kurs en stund in i handeln
          ("2026-12-08 15:45", 101.0, 0.01, 0.06), ("2026-12-08 16:17", 102.0, 0.02, 0.07),
          ("2026-12-08 21:45", 103.0, 0.03, 0.08), ("2026-12-08 22:15", 103.5, 0.035, 0.08)]   # stängningen loggas 22:15


def test_rader_fore_oppning_ger_inte_gardagens_rorelse():
    [r] = review.entry_timing([buy("NVDA", 102.0, ts="2026-12-08 16:16")], {}, {"NVDA": US_DAY},
                              {"NVDA": [("2026-12-08 08:45", 100.0)]})
    assert r["gap"] == pytest.approx(0.01) and r["move"] == pytest.approx(0.02) and r["best"] == pytest.approx(0.035)
    assert r["taken"] == pytest.approx(0.57, abs=0.01)                  # inte sent: 87 % om gårdagens rader räknades
    assert r["after_close"] == pytest.approx(103.5 / 102 - 1, abs=1e-4)
    # triggern från synken räknas från första levande kursen 15:45, inte från 08:45
    assert r["trigger_pre_open"] and r["lag_min"] == 31 and r["since_trigger"] == pytest.approx(102 / 101 - 1, abs=1e-4)


def test_derivat_mats_pa_fyllnadstickens_rad_aven_nar_den_loggas_minuten_efter():
    reg = {"BULL-NVDA-X2-1": {"kind": "cert", "direction": "BULL", "underlying": "NVDA", "lev": 2}}
    [r] = review.entry_timing([buy("BULL-NVDA-X2-1", 100.2, ts="2026-12-08 16:16")], reg, {"NVDA": US_DAY}, {})
    assert r["move"] == pytest.approx(0.02) and r["trend5"] == 0.07       # raden 16:17, inte förra ticken 15:45


def test_derivat_pa_index_saknar_kurva_och_syns_som_bortfall(capsys, monkeypatch):
    reg = {"MINIL-OMX": {"kind": "mini", "direction": "LONG", "underlying": "^OMX", "lev": 5}}
    rows = review.entry_timing([buy("MINIL-OMX", 50.0), buy("VOLV-B.ST", 108.0)], reg, {"VOLV-B.ST": DAY}, {})
    s = review.timing_summary(rows)
    assert [r["ticker"] for r in s["missing"]] == ["MINIL-OMX"] and s["total"]["n"] == 1
    monkeypatch.setattr(review, "timing", lambda: s)
    q.late()
    assert "Utan kurva (1 köp" in capsys.readouterr().out


def test_dag_med_bara_rader_fore_oppning_raknas_inte_som_handelsdag():
    stale = [("2026-12-09 08:45", 106.0, 0.06, 0.07), ("2026-12-09 09:01", 106.0, 0.06, 0.07)]   # synk och första ticken
    [r] = review.entry_timing([buy("VOLV-B.ST", 108.0)], {}, {"VOLV-B.ST": DAY + stale}, {})
    assert r["after_n"] is None and r["after_days"] == 0


def test_eval_gar_vidare_nar_kurvorna_inte_gar_att_lasa(monkeypatch, capsys):
    def boom():
        raise RuntimeError("Supabase svarade 500")
    monkeypatch.setattr(review, "timing", boom)
    trade = {"ts": "2026-12-08 09:46", "ticker": "VOLV-B.ST", "side": "KÖP", "qty": "1", "price": "108", "gross_sek": "108",
             "courtage_sek": "1", "fx_fee_sek": "0", "market": "SE", "currency": "SEK", "kind": "stock", "reason": "[styrka] x"}
    rv = review.summary(review.positions([trade], [], {"VOLV-B.ST": 110.0}))
    monkeypatch.setattr(review, "run", lambda latest: rv)
    monkeypatch.setattr(q, "latest", lambda: {})
    q.evaluate()
    out = capsys.readouterr().out
    assert "kunde inte läsa kurvorna (Supabase svarade 500)" in out and "Avstådda beslut" in out


def test_fragan_gar_genom_molnets_oversattning_och_tal_med_samma_tid(monkeypatch):
    from bot import cloud
    sent = []

    class Fake:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql, args=()):
            sent.append(cloud.translate(sql) % tuple(cloud.lit(a) for a in args))
            rows = ([("VOLV-B.ST", "2026-12-08 09:00", 104.0, 0.04, 0.05)] if "FROM signals" in sql else
                    [("VOLV-B.ST", "2026-12-08 09:00", None), ("VOLV-B.ST", "2026-12-08 09:00", 104.0)])   # samma tick, ett pris saknas
            return type("C", (), {"fetchall": lambda self: rows})()

    monkeypatch.setattr(store, "connect", lambda: Fake())
    sig, ev = review.timing_data([buy("VOLV-B.ST", 108.0), buy("VOLV-B.ST", 109.0, ts="2026-12-09 10:00")], {})
    assert len(ev["VOLV-B.ST"]) == 2 and sig["VOLV-B.ST"][0][1] == 104.0
    assert all("?" not in s and "ticker = 'VOLV-B.ST' AND ts >= '2026-12-08'" in s and " OR " in s for s in sent)


def test_usa_stangningen_tas_ur_nasta_dags_gardagsstangning():
    nxt = [("2026-12-09 15:45", 104.5, 104.5 / 104.0 - 1, 0.0), ("2026-12-09 21:45", 105.0, 105 / 104.0 - 1, 0.0)]
    [r] = review.entry_timing([buy("NVDA", 102.0, ts="2026-12-08 16:16")], {}, {"NVDA": US_DAY + nxt}, {})
    assert r["after_close"] == pytest.approx(104 / 102 - 1, abs=1e-4)      # 104, inte sista ticken 103,5
    assert r["after_n"] == pytest.approx(105 / 102 - 1, abs=1e-4) and r["after_days"] == 1
