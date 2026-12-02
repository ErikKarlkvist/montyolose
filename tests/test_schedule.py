"""launchd-schemat ska motsvara de gamla cron-raderna. Testet laddar ingenting i launchd."""
import plistlib
from pathlib import Path

import schedule


def times(name):
    return {(t["Weekday"], t["Hour"], t["Minute"]) for t in schedule.JOBS[name][1]}


def test_tick_var_15e_minut_vardagar_9_till_22():
    t = times("tick")
    assert len(t) == 5 * 14 * 4
    assert (1, 9, 0) in t and (5, 22, 45) in t
    assert not any(d in (0, 6) for d, _, _ in t) and not any(h < 9 or h > 22 for _, h, _ in t)


def test_synk_fore_oppning_och_pa_helgen():
    assert times("sync") == {(d, 8, 45) for d in range(1, 6)} | {(d, h, 45) for d in (6, 0) for h in range(8, 12)}
    assert schedule.JOBS["sync"][0] == ["tick.py", "--force"]


def test_learn_22_45_vardagar():
    assert times("learn") == {(d, 22, 45) for d in range(1, 6)}


def test_plist_pekar_pa_projektet_och_gar_att_skriva():
    root = Path("/tmp/exempel")
    p = schedule.plist("tick", root)
    assert p["Label"] == "com.yolobot.tick"
    assert p["ProgramArguments"] == ["/tmp/exempel/.venv/bin/python", "tick.py"]
    assert p["WorkingDirectory"] == "/tmp/exempel" and p["StandardOutPath"] == "/tmp/exempel/data/cron.log"
    assert p["AbandonProcessGroup"] is True          # extra rundor ska överleva ticken
    assert plistlib.loads(plistlib.dumps(p)) == p
