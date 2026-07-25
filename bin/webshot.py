#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""webshot - captura de una página web en un comando (playwright/chromium) lista para
leerla barata con `img`. Sustituye los scripts de screenshot de usar-y-tirar.

  webshot <url> [--out PATH] [--full-page] [--width N] [--height N]
                [--wait MS] [--selector CSS] [--max N] [--json]

Por defecto guarda un PNG en el scratchpad y RECOMIENDA leerlo con `img view` (o lo
reduce ya a --max px si lo pides). NO vuelca la imagen a resolución completa.

Dependencia: playwright (`pip install playwright && playwright install chromium`).
Si no está, falla en limpio con la instrucción exacta (nunca crashea).
"""
import argparse
import os
import re
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def slug(url):
    s = re.sub(r"^https?://", "", url)
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")
    return (s[:60] or "webshot") + ".png"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="webshot", description=__doc__.splitlines()[0])
    ap.add_argument("url")
    ap.add_argument("--out")
    ap.add_argument("--full-page", action="store_true", help="captura la página entera, no solo el viewport")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--wait", type=int, default=0, help="ms extra a esperar tras cargar")
    ap.add_argument("--selector", help="captura solo el elemento CSS dado")
    ap.add_argument("--max", type=int, help="reduce el PNG a esta anchura máx (como img view)")
    ap.add_argument("--timeout", type=float, default=30, help="s de timeout de carga")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    if not re.match(r"^https?://", a.url):
        a.url = "https://" + a.url

    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print("webshot: falta playwright. Instálalo con:\n"
              "  pip install playwright\n  playwright install chromium", file=sys.stderr)
        return 4

    out = a.out or os.path.join(tempfile.gettempdir(), "webshot", slug(a.url))
    os.makedirs(os.path.dirname(out), exist_ok=True)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": a.width, "height": a.height})
            page.goto(a.url, timeout=int(a.timeout * 1000), wait_until="load")
            if a.wait:
                page.wait_for_timeout(a.wait)
            if a.selector:
                el = page.query_selector(a.selector)
                if not el:
                    browser.close()
                    print(f"webshot: no se encontró el selector '{a.selector}'.", file=sys.stderr)
                    return 1
                el.screenshot(path=out)
            else:
                page.screenshot(path=out, full_page=a.full_page)
            browser.close()
    except Exception as e:
        print(f"webshot: fallo al capturar {a.url}: {e}", file=sys.stderr)
        return 1

    # opcional: reducir ya con img (encadenar, no reintroducir full-res)
    final = out
    if a.max:
        import subprocess
        img = os.path.join(os.path.dirname(os.path.abspath(__file__)), "img.py")
        r = subprocess.run([sys.executable, img, "view", out, "--max", str(a.max)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        first = (r.stdout or "").strip().splitlines()[0] if r.stdout.strip() else ""
        m = re.match(r"wrote (.+?) \d+x\d+ \(from", first)
        if m:
            final = m.group(1)

    if a.json:
        import json
        print(json.dumps({"url": a.url, "path": final, "reduced": bool(a.max)}, ensure_ascii=False))
    else:
        print(f"webshot -> {final}")
        if not a.max:
            print(f"  léelo barato con:  python bin/img.py view \"{final}\" --max 768")
    return 0


if __name__ == "__main__":
    sys.exit(main())
