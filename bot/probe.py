"""Prov av en ny körmiljö (till exempel Claudes molnmiljö): når den det boten behöver? Skriver ingenting och
behöver ingen hemlighet. Databasen provas bara med en TCP-anslutning och en TLS-förfrågan, utan inloggning.

  python -m bot.probe [databasvärd]
"""
import socket
import struct
import sys

HOSTS_HTTPS = ["query1.finance.yahoo.com", "query2.finance.yahoo.com", "fc.yahoo.com", "mfn.se", "news.cision.com",
               "www.di.se", "marknadssok.fi.se", "wikimedia.org", "pypi.org"]


def line(ok, what, detail=""):
    print(f"{'OK  ' if ok else 'FEL '} {what}" + (f": {detail}" if detail else ""))
    return ok


def tcp_postgres(host, port=5432):
    """Postgres svarar 'S' på en SSLRequest om porten verkligen leder till en Postgres-server."""
    try:
        with socket.create_connection((host, port), timeout=10) as s:
            s.sendall(struct.pack("!II", 8, 80877103))
            return line(s.recv(1) == b"S", f"databasen {host}:{port}", "Postgres svarar")
    except OSError as ex:
        return line(False, f"databasen {host}:{port}", str(ex)[:120])


def https(host):
    import requests
    try:
        r = requests.get(f"https://{host}/", timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        return line(True, f"https {host}", f"svar {r.status_code}")
    except Exception as ex:
        return line(False, f"https {host}", str(ex)[:120])


def yahoo():
    try:
        from . import data as D
        b = D.fetch_bars(["ABB.ST", "NVDA", "^OMX"])
        return line(len(b) == 3, "Yahoo-kurser via yfinance", f"{sorted(b)} ({', '.join(str(len(v)) for v in b.values())} staplar)")
    except Exception as ex:
        return line(False, "Yahoo-kurser via yfinance", str(ex)[:160])


if __name__ == "__main__":
    print(f"Python {sys.version.split()[0]}")
    host = sys.argv[1] if len(sys.argv) > 1 else "aws-1-eu-west-1.pooler.supabase.com"
    results = [tcp_postgres(host)] + [https(h) for h in HOSTS_HTTPS] + [yahoo()]
    print(f"{sum(results)} av {len(results)} gick igenom")
