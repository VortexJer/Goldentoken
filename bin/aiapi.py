#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""aiapi - consulta el catálogo de modelos/precios de cualquier proveedor de IA por su
API OFICIAL (no rascando HTML de docs). Devuelve una tabla compacta en vez de volcar
páginas web enteras al contexto.

  aiapi providers                         lista proveedores soportados
  aiapi list <proveedor> [--grep S]       modelos (id, contexto, precio in/out)
  aiapi get  <proveedor> <substr>         solo los modelos que casan con substr
  opciones: --json  --raw-url (imprime el endpoint)  --timeout N

Claves (si el proveedor las pide) desde entorno: OPENAI_API_KEY, ANTHROPIC_API_KEY,
GROQ_API_KEY, TOGETHER_API_KEY. OpenRouter es público (sin clave).

Solo stdlib (urllib). Falla en limpio si no hay red o falta la clave (nunca crashea).
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# registro de proveedores: endpoint + cabeceras + clave-env + cómo extraer campos
PROVIDERS = {
    "openrouter": {
        "url": "https://openrouter.ai/api/v1/models", "key_env": None, "headers": {},
        "list_path": "data",
    },
    "openai": {
        "url": "https://api.openai.com/v1/models", "key_env": "OPENAI_API_KEY",
        "headers": {"Authorization": "Bearer {key}"}, "list_path": "data",
    },
    "anthropic": {
        "url": "https://api.anthropic.com/v1/models", "key_env": "ANTHROPIC_API_KEY",
        "headers": {"x-api-key": "{key}", "anthropic-version": "2023-06-01"}, "list_path": "data",
    },
    "groq": {
        "url": "https://api.groq.com/openai/v1/models", "key_env": "GROQ_API_KEY",
        "headers": {"Authorization": "Bearer {key}"}, "list_path": "data",
    },
    "together": {
        "url": "https://api.together.xyz/v1/models", "key_env": "TOGETHER_API_KEY",
        "headers": {"Authorization": "Bearer {key}"}, "list_path": None,  # devuelve lista directa
    },
}


def fetch(prov, timeout):
    p = PROVIDERS[prov]
    headers = {"Accept": "application/json", "User-Agent": "aiapi/1.0"}
    if p["key_env"]:
        key = os.environ.get(p["key_env"])
        if not key:
            raise RuntimeError(f"falta la clave: exporta {p['key_env']} para consultar '{prov}'.")
        for h, v in p["headers"].items():
            headers[h] = v.format(key=key)
    else:
        for h, v in p["headers"].items():
            headers[h] = v
    req = urllib.request.Request(p["url"], headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} de {prov}: {e.reason}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"sin conexión a {prov}: {e.reason}")
    except Exception as e:
        raise RuntimeError(f"respuesta ilegible de {prov}: {e}")
    items = data.get(p["list_path"], []) if p["list_path"] else data
    if not isinstance(items, list):
        raise RuntimeError(f"formato inesperado de {prov} (no es lista de modelos).")
    return items


def norm(m):
    """Normaliza campos comunes entre proveedores."""
    if not isinstance(m, dict):
        return None
    mid = m.get("id") or m.get("name") or m.get("model") or "?"
    ctx = (m.get("context_length") or m.get("context_window")
           or (m.get("config") or {}).get("context_length") or m.get("max_context_length"))
    pr = m.get("pricing") or {}
    pin = pr.get("prompt") or pr.get("input") or pr.get("input_cost_per_token")
    pout = pr.get("completion") or pr.get("output") or pr.get("output_cost_per_token")
    return {"id": mid, "ctx": ctx, "in": pin, "out": pout}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="aiapi", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("providers")
    pl = sub.add_parser("list")
    pl.add_argument("provider")
    pg = sub.add_parser("get")
    pg.add_argument("provider")
    pg.add_argument("substr")
    for p in (pl, pg):
        p.add_argument("--grep")
        p.add_argument("--json", action="store_true")
        p.add_argument("--raw-url", action="store_true")
        p.add_argument("--timeout", type=float, default=15)
    a = ap.parse_args(argv)

    if a.cmd == "providers":
        for k, v in PROVIDERS.items():
            need = f"(clave {v['key_env']})" if v["key_env"] else "(público)"
            print(f"{k:<12} {need:<22} {v['url']}")
        return 0

    if a.provider not in PROVIDERS:
        print(f"aiapi: proveedor desconocido '{a.provider}'. Opciones: "
              f"{', '.join(PROVIDERS)}", file=sys.stderr)
        return 2
    if a.raw_url:
        print(PROVIDERS[a.provider]["url"]); return 0

    try:
        items = fetch(a.provider, a.timeout)
    except RuntimeError as e:
        print(f"aiapi: {e}", file=sys.stderr)
        return 2

    rows = [r for r in (norm(m) for m in items) if r]
    substr = getattr(a, "substr", None) if a.cmd == "get" else None
    needle = (substr or a.grep or "").lower()
    if needle:
        rows = [r for r in rows if needle in r["id"].lower()]
    rows.sort(key=lambda r: r["id"])

    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2)); return 0
    if not rows:
        print("(sin resultados)"); return 0
    print(f"{'modelo':<44} {'ctx':>10}  {'in':>12} {'out':>12}")
    for r in rows:
        ctx = f"{r['ctx']:,}" if isinstance(r["ctx"], int) else (r["ctx"] or "-")
        print(f"{r['id'][:44]:<44} {str(ctx):>10}  {str(r['in'] or '-'):>12} {str(r['out'] or '-'):>12}")
    print(f"\n{len(rows)} modelo(s) de {a.provider}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
