#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Logger compartido de ahorro estimado. Los hooks llaman a log() cuando evitan
tokens; `goldentoken --stats` agrega este fichero. Nunca lanza (si falla, calla)."""
import json
import os

LOG = os.path.join(os.path.expanduser("~"), ".claude", "goldentokens-savings.jsonl")


def log(tool, saved_tokens, note=""):
    try:
        saved = int(saved_tokens)
        if saved <= 0:
            return
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"tool": tool, "saved": saved, "note": note}, ensure_ascii=False) + "\n")
    except Exception:
        pass
