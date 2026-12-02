#!/usr/bin/env python3
"""Schemalägger tick och learn med launchd (macOS) i stället för cron.

Varför inte cron: ett cron-jobb når inte inloggningen i nyckelringen, så `claude -p` i bot/wake.py svarar
"Not logged in" och extra rundor startar aldrig. En LaunchAgent kör i den inloggade användarens session och
gör det. launchd kör dessutom ett missat jobb en gång när datorn vaknar ur vila.

  python schedule.py install      skriver ~/Library/LaunchAgents/com.yolobot.*.plist och laddar dem
  python schedule.py uninstall    stoppar jobben och tar bort filerna
  python schedule.py status       visar vilka jobb som är laddade

Tiderna är datorns lokala tid, precis som i cron. Utskrifter hamnar i data/cron.log (namnet är kvar av
historiska skäl, bot/rotate.py roterar den per månad).
"""
import os
import plistlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AGENTS = Path.home() / "Library" / "LaunchAgents"
PREFIX = "com.yolobot."
WEEKDAYS, WEEKEND = range(1, 6), (6, 0)       # launchd: 0 = söndag


def cal(days, hours, minutes):
    return [{"Weekday": d, "Hour": h, "Minute": m} for d in days for h in hours for m in minutes]


# namn -> (argument till .venv/bin/python, tider)
JOBS = {
    "tick": (["tick.py"], cal(WEEKDAYS, range(9, 23), (0, 15, 30, 45))),               # var 15:e minut 09–22 mån–fre
    "sync": (["tick.py", "--force"], cal(WEEKDAYS, [8], [45]) + cal(WEEKEND, range(8, 12), [45])),   # före öppning + helg
    "learn": (["learn.py"], cal(WEEKDAYS, [22], [45])),
}


def plist(name: str, root: Path = ROOT) -> dict:
    args, times = JOBS[name]
    log = str(root / "data" / "cron.log")
    return {
        "Label": PREFIX + name,
        "ProgramArguments": [str(root / ".venv" / "bin" / "python"), *args],
        "WorkingDirectory": str(root),
        "StartCalendarInterval": times,
        "StandardOutPath": log,
        "StandardErrorPath": log,
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
        # tick startar learn.py och extra rundor i bakgrunden. De ska leva vidare när ticken är klar.
        "AbandonProcessGroup": True,
    }


def _domain():
    return f"gui/{os.getuid()}"


def _bootout(name):
    subprocess.run(["launchctl", "bootout", f"{_domain()}/{PREFIX}{name}"], capture_output=True)


def install():
    AGENTS.mkdir(parents=True, exist_ok=True)
    (ROOT / "data").mkdir(exist_ok=True)
    for name in JOBS:
        path = AGENTS / f"{PREFIX}{name}.plist"
        _bootout(name)
        path.write_bytes(plistlib.dumps(plist(name)))
        r = subprocess.run(["launchctl", "bootstrap", _domain(), str(path)], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"Kunde inte ladda {path.name}: {r.stderr.strip()}")
        print(f"laddad: {PREFIX}{name} ({len(JOBS[name][1])} tider)")


def uninstall():
    for name in JOBS:
        _bootout(name)
        (AGENTS / f"{PREFIX}{name}.plist").unlink(missing_ok=True)
        print(f"borttagen: {PREFIX}{name}")


def status():
    for name in JOBS:
        r = subprocess.run(["launchctl", "print", f"{_domain()}/{PREFIX}{name}"], capture_output=True, text=True)
        if r.returncode:
            print(f"{PREFIX}{name}: inte laddad")
            continue
        info = {k.strip(): v.strip() for k, _, v in (line.partition("=") for line in r.stdout.splitlines()) if _}
        print(f"{PREFIX}{name}: laddad, körd {info.get('runs', '?')} gånger, senaste avslutskod {info.get('last exit code', '–')}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"install": install, "uninstall": uninstall, "status": status}.get(cmd, lambda: sys.exit(__doc__))()
