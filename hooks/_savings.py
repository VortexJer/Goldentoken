#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Logger compartido de ahorro estimado. Los hooks llaman a log() cuando evitan
tokens; `goldentoken --stats` agrega este fichero. Nunca lanza (si falla, calla).

Cada evento lleva `saved` (tokens evitados, estimacion) y, desde la version con economia
(`_netcost`), `net`: ahorro NETO en unidades de coste tras restar el viaje que cuesta un
deny. `net` puede ser negativo; los eventos antiguos no lo tienen y `--stats` los marca como
'legacy' (cota superior, sin descontar el viaje perdido)."""
import json
import os

# Legacy Claude hooks retain their log; neutral CLIs use bin/_savings.py.
LOG = os.environ.get("GOLDENTOKENS_SAVINGS_LOG") or os.path.join(
    os.path.expanduser("~"), ".claude", "goldentokens-savings.jsonl")


def log(tool, saved_tokens, note="", net_units=None):
    try:
        saved = int(saved_tokens)
        if saved <= 0:
            return
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        rec = {"tool": tool, "saved": saved, "note": note,
               "measurement": "heuristic_not_provider_usage"}
        if net_units is not None:
            rec["net"] = int(round(net_units))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass
