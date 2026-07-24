#!/usr/bin/env python3
"""waitfor - espera a que un servidor/puerto local este listo, sin bucles urlopen improvisados.

Sustituye los bucles python de urlopen+try/except+sleep (44 en los transcritos) y
los curl+sleep para esperar al visor de solidsight u otros servicios locales.

Uso:
  waitfor <url> [--field state=serving] [--timeout 120] [--interval 2] [--json]
  waitfor --port 8377 [--host 127.0.0.1]
"""
import argparse
import json
import socket
import sys
import time
import urllib.request

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def port_open(host, port):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1.5)
            return s.connect_ex((host, port)) == 0
    except (socket.gaierror, OSError):
        return False  # DNS no resuelve / host inalcanzable -> aun no listo


def http_ok(url, field):
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            body = r.read().decode("utf-8", "replace")
        if not field:
            return 200 <= r.status < 400
        k, _, v = field.partition("=")
        try:
            data = json.loads(body)
            return str(data.get(k.strip())) == v.strip()
        except Exception:
            return v.strip() in body
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser(prog="waitfor")
    ap.add_argument("url", nargs="?")
    ap.add_argument("--port", type=int)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--field")
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--interval", type=float, default=2)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if not a.url and not a.port:
        ap.error("pasa una url o --port")
    if a.port is not None and not (1 <= a.port <= 65535):
        print(f"waitfor: --port fuera de rango (1..65535): {a.port}", file=sys.stderr)
        return 2
    if a.interval <= 0:
        print(f"waitfor: --interval debe ser > 0 (recibido {a.interval})", file=sys.stderr)
        return 2

    deadline = time.monotonic() + a.timeout
    t0 = time.monotonic()
    while time.monotonic() < deadline:
        ok = port_open(a.host, a.port) if a.port else http_ok(a.url, a.field)
        if ok:
            el = time.monotonic() - t0
            msg = {"ready": True, "waited_s": round(el, 1), "target": a.url or f"{a.host}:{a.port}"}
            print(json.dumps(msg) if a.json else f"listo en {el:.1f}s: {msg['target']}")
            return 0
        time.sleep(a.interval)
    print(json.dumps({"ready": False}) if a.json else f"timeout ({a.timeout}s) esperando", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
