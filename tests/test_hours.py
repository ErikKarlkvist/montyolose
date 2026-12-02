"""Öppettider och helgdagar för Stockholm och New York, i svensk tid."""
from datetime import datetime

from bot import hours
from bot.config import TZ


def at(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)


def test_vanlig_mandag():
    assert hours.is_open("SE", at("2026-11-30 10:00"))
    assert not hours.is_open("US", at("2026-11-30 10:00"))
    assert hours.is_open("US", at("2026-11-30 16:00"))
    assert not hours.is_open("SE", at("2026-11-30 17:26"))
    assert hours.status("US", at("2026-11-30 10:00")) == "före öppning"


def test_helg():
    assert not hours.any_open(at("2026-11-28 12:00"))
    assert hours.status("SE", at("2026-11-28 12:00")).startswith("stängd")


def test_julafton():
    assert not hours.is_open("SE", at("2026-12-24 10:00"))
    assert hours.is_open("US", at("2026-12-24 18:30"))      # halvdag, stänger 13:00 i New York
    assert not hours.is_open("US", at("2026-12-24 19:30"))


def test_thanksgiving():
    assert not hours.is_open("US", at("2026-11-26 17:00"))
    assert hours.is_open("SE", at("2026-11-26 10:00"))


def test_oppettider_i_svensk_tid():
    assert hours.hours_today("SE", at("2026-11-30 10:00")) == "09:00–17:25"
    assert hours.hours_today("US", at("2026-11-30 10:00")) == "15:30–22:00"


def test_nasta_runda_hoppar_over_helgen():
    assert hours.next_round(at("2026-11-27 21:00")) == at("2026-11-30 09:45")
    assert hours.next_round(at("2026-11-30 10:00")) == at("2026-11-30 12:45")
