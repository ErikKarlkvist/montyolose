"""pg_cron-schemat i supabase/migrations: den sista cron.schedule per jobb är den som gäller efter `bot.cloud init`."""
import re
from pathlib import Path

MIG = Path(__file__).resolve().parent.parent / "supabase" / "migrations"


def _jobs():
    jobs = {}
    for f in sorted(MIG.glob("*.sql")):
        for name, spec in re.findall(r"cron\.schedule\('([^']+)',\s*'([^']+)'", f.read_text(encoding="utf-8")):
            jobs[name] = spec
    return jobs


def _hours(field):
    out = set()
    for part in field.split(","):
        a, _, b = part.partition("-")
        out.update(range(int(a), int(b or a) + 1))
    return out


def test_sync_fore_oppning_0845_svensk_tid_aret_runt():
    minute, hour, *_ , dow = _jobs()["stockbot-sync"].split()
    assert minute == "45" and dow == "1-5"
    # 08:45 svensk tid är 07:45 UTC på vintern och 06:45 UTC på sommaren
    assert {6, 7} <= _hours(hour)
