"""Hur sent kom jag in: varje köp mot den underliggande aktiens kurva samma dag (q.py eval)."""
import pytest

import q
from bot import review, store

# Gårdagens stängning 100. Gap till 104 vid öppning, upp till 110, köp vid 108, stängning 106.
DAY = [("2026-12-08 09:00", 104.0, 0.04, 0.05), ("2026-12-08 09:15", 106.0, 0.06, 0.07),
       ("2026-12-08 09:45", 108.0, 0.08, 0.09), ("2026-12-08 11:00", 110.0, 0.10, 0.11),
       ("2026-12-08 17:25", 106.0, 0.06, 0.07)]
LATER = [("2026-12-09 17:25", 105.0, -0.01, 0.0), ("2026-12-10 17:25", 112.0, 0.07, 0.0),
         ("2026-12-11 17:25", 99.0, -0.12, 0.0), ("2026-12-12 10:00", 99.0, -0.12, 0.0)]   # lördag: helgsynken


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
    assert review.entry_timing([buy("SAKNAS.ST", 10.0)], {}, {}, {}) == []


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
