"""Bokföringen: avgifter, fyllningar, kassa och positioner."""
import pytest

from bot import config as C, ledger as L


def test_courtage_sverige():
    assert L.costs("SE", 10_000, 1.0) == (25.0, 0.0)          # 0,25 %, ingen växling
    assert L.costs("SE", 100, 1.0) == (1.0, 0.0)              # minimicourtage 1 kr


def test_courtage_och_vaxling_usa():
    # 1 000 USD à 10 kr: courtage 2,50 USD = 25 kr, växling 0,25 % av 10 000 kr = 25 kr
    assert L.costs("US", 1_000, 10.0) == (25.0, 25.0)
    assert L.costs("US", 100, 10.0) == (10.0, 2.5)            # minimicourtage 1 USD


def test_kop_och_salj_ger_ratt_kassa(open_markets):
    L.add_order("BOL.ST", "KÖP", 5, "test")
    [buy] = L.fill_pending({"BOL.ST": 480.0}, {"USD": 10.0})
    price = round(480 * (1 + C.SLIPPAGE), 4)
    assert buy["price"] == price
    gross = round(price * 5, 2)
    fee = L.costs("SE", price * 5, 1.0)[0]
    cash, pos = L.state()
    assert cash == pytest.approx(C.START_CASH - gross - fee, abs=0.01)
    assert pos["BOL.ST"]["qty"] == 5
    assert pos["BOL.ST"]["avg_local"] == pytest.approx(price)
    assert "BOL" in buy["avanza"]

    L.add_order("BOL.ST", "SÄLJ", 5, "test")
    [sell] = L.fill_pending({"BOL.ST": 500.0}, {"USD": 10.0})
    assert sell["price"] == round(500 * (1 - C.SLIPPAGE), 4)
    cash2, pos2 = L.state()
    assert "BOL.ST" not in pos2
    assert cash2 == pytest.approx(cash + sell["gross_sek"] - sell["courtage_sek"], abs=0.01)


def test_usa_kop_vaxlas_till_sek(open_markets):
    L.add_order("NVDA", "KÖP", 2, "test")
    [t] = L.fill_pending({"NVDA": 150.0}, {"USD": 10.0})
    assert t["currency"] == "USD" and t["fx"] == 10.0
    assert t["gross_sek"] == pytest.approx(150 * (1 + C.SLIPPAGE) * 2 * 10, abs=0.01)
    assert t["fx_fee_sek"] > 0


def test_order_vantar_nar_borsen_ar_stangd(closed_markets):
    L.add_order("BOL.ST", "KÖP", 5, "test")
    assert L.fill_pending({"BOL.ST": 480.0}, {}) == []
    [o] = L.orders()
    assert o["status"] == "väntar" and "öppen marknad" in o["note"]


def test_for_lite_kassa_avvisas(open_markets):
    L.add_order("BOL.ST", "KÖP", 1000, "test")
    assert L.fill_pending({"BOL.ST": 480.0}, {}) == []
    assert L.orders()[0]["status"] == "avvisad"


def test_kan_inte_salja_mer_an_man_ager(open_markets):
    L.add_order("BOL.ST", "SÄLJ", 1, "test")
    L.fill_pending({"BOL.ST": 480.0}, {})
    o = L.orders()[0]
    assert o["status"] == "avvisad" and "äger bara 0" in o["note"]


def test_ingen_kurs_forsoker_igen(open_markets):
    L.add_order("BOL.ST", "KÖP", 1, "test")
    L.fill_pending({}, {})
    assert L.orders()[0]["status"] == "väntar"
