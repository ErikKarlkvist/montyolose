"""Ett lås för allt som fyller eller lägger order. Cron-ticken, beslutsrundans `tick.py --force` och `trade.py`
kan annars köra samtidigt, och då kan samma order fyllas två gånger eller en ny order skrivas över."""
import fcntl
from contextlib import contextmanager

from . import cloud, config as C


@contextmanager
def held():
    """Väntar tills låset är ledigt. Inte återinträdbart: ta det bara ytterst (tick.main, trade.py:s kommandon)."""
    if cloud.enabled():
        with cloud.lock():
            yield
        return
    C.DATA.mkdir(parents=True, exist_ok=True)
    with open(C.DATA / ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
