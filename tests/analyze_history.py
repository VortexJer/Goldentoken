#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""analyze_history - mide, sobre TODO el historial local de Claude Code, donde se van
los tokens y que hicieron los guards de goldentokens. Solo lectura.

Salida:
  --out FILE        informe AGREGADO (cifras, sin contenido ni rutas) -> versionable
  --corpus FILE     corpus de reproduccion LOCAL (entradas de herramientas + tamanos
                    reales) para tests/replay_hooks.py. Contiene comandos/rutas: NO se
                    versiona; por defecto vive en ~/.goldentokens/history-corpus.json.
  --check           verifica el informe (cobertura minima, coherencia) y escribe
                    'HISTORY ANALYSIS OK' si todo cuadra.

Modelo de coste (estimacion, etiquetada como tal en el informe):
  tokens de texto  = caracteres / 4            (la misma regla que usa todo goldentokens)
  tokens de imagen = min(1600, w*h/750) tras reescalar a 1568 px de lado mayor
  coste de arrastre = T * (1.25 + 0.10 * turnos_posteriores_sin_compactar)
     (1 escritura de cache + una lectura de cache por cada turno en que sigue en contexto;
      es lo que hace que un resultado temprano y grande cueste mucho mas que uno final)
"""
import argparse
import base64
import collections
import datetime
import glob
import json
import math
import os
import re
import struct
import sys

HOME = os.path.expanduser("~")
PROJECTS = os.path.join(HOME, ".claude", "projects")
GT_DIR = os.path.join(HOME, ".goldentokens")
DEFAULT_CORPUS = os.path.join(GT_DIR, "history-corpus.json")

GUARD_RE = re.compile(r"\[(bigread-guard|read-guard|toolq-guard|shell-guard|capability-guard|"
                      r"img-redirect|output-cap)\]")
GT_CLIS = ("jsonq", "grepq", "peek", "runq", "csvq", "repomap", "pdftext", "nbstrip",
           "img ", "img.py", "handoff", "decide")
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
CODE_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".h", ".cpp", ".rs", ".go",
            ".cs", ".lua", ".luau", ".sh", ".ps1", ".css", ".html", ".md", ".txt", ".toml",
            ".yml", ".yaml", ".ini", ".cfg", ".xml"}
GEN_DIR_RE = re.compile(r"(?:^|[\\/])(?:node_modules|dist|build|out|vendor|target|\.next|"
                        r"coverage|__pycache__)[\\/]", re.I)


# ----------------------------------------------------------------- estimacion de tokens
def text_tokens(s):
    return len(s) / 4.0


def _jpeg_dims(raw):
    i = 2
    n = len(raw)
    while i + 9 < n:
        if raw[i] != 0xFF:
            i += 1
            continue
        m = raw[i + 1]
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        seg = struct.unpack(">H", raw[i + 2:i + 4])[0]
        if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", raw[i + 5:i + 9])
            return w, h
        i += 2 + seg
    return None


def img_dims(b64):
    try:
        head = b64[:262144]
        head = head[:len(head) - len(head) % 4]
        raw = base64.b64decode(head)
    except Exception:
        return None
    try:
        if raw[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", raw[16:24])
        if raw[:2] == b"\xff\xd8":
            return _jpeg_dims(raw)
        if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            if raw[12:16] == b"VP8X":
                return (1 + int.from_bytes(raw[24:27], "little"),
                        1 + int.from_bytes(raw[27:30], "little"))
            if raw[12:16] == b"VP8 ":
                w, h = struct.unpack("<HH", raw[26:30])
                return w & 0x3FFF, h & 0x3FFF
            if raw[12:16] == b"VP8L":
                b = raw[21:25]
                v = int.from_bytes(b, "little")
                return (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1
        if raw[:3] == b"GIF":
            return struct.unpack("<HH", raw[6:10])
    except Exception:
        return None
    return None


def image_tokens(b64):
    d = img_dims(b64)
    if not d:
        return min(1600.0, len(b64) * 0.75 / 1500.0), None
    w, h = d
    s = min(1.0, 1568.0 / max(w, h, 1))
    return min(1600.0, (w * s) * (h * s) / 750.0), (w, h)


# ----------------------------------------------------------------- lectura del historial
def block_cost(content):
    """(tokens_texto, tokens_imagen, chars, n_imagenes, bytes_imagen) de un tool_result."""
    if isinstance(content, str):
        return text_tokens(content), 0.0, len(content), 0, 0
    tt = ti = 0.0
    chars = nimg = bimg = 0
    if isinstance(content, list):
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text":
                t = b.get("text") or ""
                tt += text_tokens(t)
                chars += len(t)
            elif b.get("type") == "image":
                src = b.get("source") or {}
                data = src.get("data") or ""
                tok, _ = image_tokens(data)
                ti += tok
                nimg += 1
                bimg += int(len(data) * 0.75)
    return tt, ti, chars, nimg, bimg


def result_text_head(content, n=700):
    if isinstance(content, str):
        return content[:n]
    if isinstance(content, list):
        for b in content:
            if isinstance(b, dict) and b.get("type") == "text":
                return (b.get("text") or "")[:n]
    return ""


def category(name):
    if name.startswith("mcp__"):
        parts = name.split("__")
        return "mcp:" + (parts[1] if len(parts) > 1 else "?")
    return name


def read_class(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in IMG_EXT:
        return "image"
    if ext == ".pdf":
        return "pdf"
    if ext in (".json", ".jsonl"):
        return "json"
    if ext in (".csv", ".tsv", ".log"):
        return "tabular_log"
    if ext in CODE_EXT:
        return "text_code"
    return "other"


def cmd_head(cmd):
    c = (cmd or "").strip()
    c = re.sub(r"^(?:cd\s+(?:\"[^\"]*\"|'[^']*'|\S+)\s*(?:&&|;)\s*)+", "", c)
    m = re.match(r"([A-Za-z0-9_.\-]+)", c)
    h = (m.group(1) if m else "?").lower()
    if h in ("python", "python3", "py", "node", "npm", "npx", "git", "pip", "cargo"):
        m2 = re.match(r"\S+\s+(-\S+\s+)*([A-Za-z0-9_.\-]+)", c)
        if m2 and h in ("git", "npm", "cargo", "pip"):
            h = h + " " + m2.group(2).lower()
    return h[:24]


def pct(vals, p):
    if not vals:
        return 0
    v = sorted(vals)
    return v[min(len(v) - 1, int(len(v) * p))]


class Stream:
    """Una secuencia ordenada de turnos de un transcript (principal o subagente)."""

    def __init__(self, key):
        self.key = key
        self.turns = 0
        self.seen_msg = set()
        self.boundaries = []   # turno en el que hubo compactacion
        self.uses = {}         # id -> dict
        self.use_order = []
        self.results = []      # dicts
        self.usage = collections.Counter()
        self.msg_usage = {}
        self.mid_turn = {}
        self.comp = []        # (categoria, tokens, turno) de todo lo que entra en contexto
        self.hookctx = collections.Counter()      # avisos de guards inyectados como contexto
        self.hookctx_tok = collections.Counter()


def parse_all(files, progress=False):
    streams = {}
    nlines = 0
    for fi, f in enumerate(files):
        sid_base = os.path.basename(f)
        try:
            fh = open(f, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                nlines += 1
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                t = d.get("type")
                if t not in ("assistant", "user", "system", "attachment"):
                    continue
                key = (sid_base, bool(d.get("isSidechain")))
                st = streams.get(key)
                if st is None:
                    st = streams[key] = Stream(key)
                if t == "attachment":
                    a = d.get("attachment") or {}
                    at = a.get("type") or "?"
                    if at == "prompt_snapshot":
                        continue          # registro del prefijo, no contexto adicional
                    raw = json.dumps(a)
                    st.comp.append(("attachment:" + at, text_tokens(raw), st.turns))
                    g2 = GUARD_RE.search(raw)
                    if g2:
                        st.hookctx[g2.group(1)] += 1
                        st.hookctx_tok[g2.group(1)] += text_tokens(raw)
                    continue
                if t == "system":
                    if d.get("subtype") == "compact_boundary":
                        st.boundaries.append(st.turns)
                    continue
                m = d.get("message")
                if not isinstance(m, dict):
                    continue
                if d.get("isCompactSummary"):
                    st.boundaries.append(st.turns)
                content = m.get("content")
                if t == "assistant":
                    mid = m.get("id") or d.get("uuid")
                    new_turn = mid not in st.seen_msg
                    if new_turn:
                        st.seen_msg.add(mid)
                        st.turns += 1
                        st.mid_turn[mid] = st.turns
                    u = m.get("usage")
                    if isinstance(u, dict):
                        st.msg_usage[mid] = u
                    if isinstance(content, list):
                        for b in content:
                            if isinstance(b, dict) and b.get("type") == "text":
                                st.comp.append(("assistant_text", text_tokens(b.get("text") or ""), st.turns))
                            elif isinstance(b, dict) and b.get("type") == "thinking":
                                st.comp.append(("thinking", text_tokens(b.get("thinking") or ""), st.turns))
                            if isinstance(b, dict) and b.get("type") == "tool_use":
                                st.comp.append(("tool_use_input", text_tokens(json.dumps(b.get("input") or {})), st.turns))
                                rec = {"id": b.get("id"), "name": b.get("name") or "?",
                                       "input": b.get("input") if isinstance(b.get("input"), dict) else {},
                                       "turn": st.turns}
                                st.uses[rec["id"]] = rec
                                st.use_order.append(rec["id"])
                elif t == "user" and isinstance(content, str):
                    st.comp.append(("user_text", text_tokens(content), st.turns))
                elif t == "user" and isinstance(content, list):
                    for b in content:
                        if isinstance(b, dict) and b.get("type") == "text":
                            st.comp.append(("user_text", text_tokens(b.get("text") or ""), st.turns))
                        if not (isinstance(b, dict) and b.get("type") == "tool_result"):
                            continue
                        c = b.get("content")
                        tt, ti, chars, nimg, bimg = block_cost(c)
                        head = result_text_head(c)
                        g = GUARD_RE.search(head)
                        st.results.append({
                            "use_id": b.get("tool_use_id"), "turn": st.turns,
                            "tt": tt, "ti": ti, "chars": chars, "nimg": nimg, "bimg": bimg,
                            "err": bool(b.get("is_error")),
                            "guard": g.group(1) if g else None,
                            "gmsg": head if g else "",
                            "ts": d.get("timestamp"),
                        })
        if progress:
            print("  [%d/%d] %s" % (fi + 1, len(files), sid_base[:12]), file=sys.stderr)
    return streams, nlines


# ----------------------------------------------------------------- analisis
def turns_after(st, turn):
    later = [b for b in st.boundaries if b >= turn]
    end = later[0] if later else st.turns
    return max(0, end - turn)


def usage_units(u):
    """coste de entrada de un turno en 'unidades de token' (lectura cache 0.1, escritura 1.25)."""
    return (0.10 * int(u.get("cache_read_input_tokens") or 0)
            + 1.25 * int(u.get("cache_creation_input_tokens") or 0)
            + int(u.get("input_tokens") or 0))


def carry_units(res, st):
    """coste ponderado de mantener ese resultado en contexto hasta la proxima compactacion."""
    t = res["tt"] + res["ti"]
    later = [b for b in st.boundaries if b >= res["turn"]]
    end = later[0] if later else st.turns
    turns_after = max(0, end - res["turn"])
    return t * (1.25 + 0.10 * turns_after)


def followup(st, idx_use, use):
    """Que hizo el agente tras un deniego: 'retry_same' | 'bypass' | 'adapted' | 'other'."""
    order = st.use_order
    try:
        pos = order.index(use["id"])
    except ValueError:
        return "other"
    nxt = [st.uses[i] for i in order[pos + 1:pos + 4]]
    inp = use["input"]
    name = use["name"]
    for n in nxt:
        if n["name"] == name and n["input"] == inp:
            return "retry_same"
    if name == "Read":
        fp = str(inp.get("file_path") or "")
        base = os.path.basename(fp).lower()
        for n in nxt:
            if n["name"] == "Read" and str(n["input"].get("file_path") or "") == fp and \
                    (n["input"].get("offset") or n["input"].get("limit")):
                return "adapted"
            if n["name"] in ("Bash", "PowerShell"):
                c = str(n["input"].get("command") or "").lower()
                if base and base in c:
                    if any(k in c for k in GT_CLIS):
                        return "adapted"
                    if re.search(r"\b(cat|type|get-content|python|head|tail|sed)\b", c):
                        return "bypass"
        return "other"
    if name in ("Bash", "PowerShell"):
        for n in nxt:
            if n["name"] in ("Bash", "PowerShell"):
                c = str(n["input"].get("command") or "").lower()
                if any(k in c for k in GT_CLIS):
                    return "adapted"
        return "other"
    return "other"


def analyze(streams):
    cats = collections.defaultdict(lambda: {"n": 0, "tok": 0.0, "carry": 0.0, "img_tok": 0.0,
                                             "sizes": []})
    read_by_class = collections.defaultdict(lambda: {"n_full": 0, "n_range": 0, "tok_full": 0.0,
                                                      "carry_full": 0.0, "sizes_full": []})
    big_text_reads = collections.Counter()
    bash_heads = collections.defaultdict(lambda: {"n": 0, "tok": 0.0, "carry": 0.0, "big_n": 0,
                                                   "big_tok": 0.0, "big_carry": 0.0})
    guards = collections.defaultdict(lambda: collections.Counter())
    guard_claimed = collections.defaultdict(float)
    guard_real = collections.defaultdict(float)
    readguard_audit = collections.Counter()
    img_reads = {"n": 0, "tok": [], "bytes": []}
    img_big_bytes_reads = []
    corpus = {"read": [], "bash": [], "denied": []}
    usage_tot = collections.Counter()
    totals = {"streams": len(streams), "results": 0, "uses": 0, "compactions": 0,
              "result_tok": 0.0, "result_carry": 0.0}
    BIG_CHARS = 8000  # = output_cap.CAP_CHARS
    comp_carry = collections.Counter()
    in_units = out_units = 0.0
    ctx_sizes = []          # contexto total por turno (cr+cc+in)
    first_ctx = []          # contexto del primer turno de cada stream (prefijo base)
    deny_turn_cost = collections.defaultdict(list)
    calls_per_turn = []
    bigread_rows = collections.defaultdict(lambda: {"n": 0, "bytes": 0})
    mcp_tools = collections.defaultdict(lambda: {"n": 0, "tok": 0.0, "carry": 0.0, "img": 0.0})
    ctx_bucket = collections.defaultdict(lambda: {"turns": 0, "units": 0.0})
    hookctx = collections.Counter()
    hookctx_tok = collections.Counter()
    readguard_gaps = []
    BUCKETS = [(100000, "<100k"), (200000, "100-200k"), (400000, "200-400k"),
               (700000, "400-700k"), (10 ** 12, ">=700k")]

    for st in streams.values():
        totals["compactions"] += len(st.boundaries)
        totals["uses"] += len(st.uses)
        turn_usage = {st.mid_turn[m]: u for m, u in st.msg_usage.items() if m in st.mid_turn}
        for u in st.msg_usage.values():
            for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                      "cache_creation_input_tokens"):
                usage_tot[k] += int(u.get(k) or 0)
            in_units += usage_units(u)
            out_units += 5.0 * int(u.get("output_tokens") or 0)
            cs = (int(u.get("cache_read_input_tokens") or 0)
                  + int(u.get("cache_creation_input_tokens") or 0)
                  + int(u.get("input_tokens") or 0))
            ctx_sizes.append(cs)
            for lim, lab in BUCKETS:
                if cs < lim:
                    ctx_bucket[lab]["turns"] += 1
                    ctx_bucket[lab]["units"] += usage_units(u) + 5.0 * int(u.get("output_tokens") or 0)
                    break
        if turn_usage:
            u1 = turn_usage[min(turn_usage)]
            first_ctx.append(int(u1.get("cache_read_input_tokens") or 0)
                             + int(u1.get("cache_creation_input_tokens") or 0)
                             + int(u1.get("input_tokens") or 0))
        hookctx.update(st.hookctx)
        hookctx_tok.update(st.hookctx_tok)
        per_turn = collections.Counter(u["turn"] for u in st.uses.values())
        calls_per_turn.extend(per_turn.values())
        for cat, tok, turn in st.comp:
            comp_carry[cat] += tok * (1.25 + 0.10 * turns_after(st, turn))
        read_turn_by_path = {}
        read_chars_by_path = {}
        for res in st.results:
            totals["results"] += 1
            use = st.uses.get(res["use_id"])
            name = use["name"] if use else "?"
            tok = res["tt"] + res["ti"]
            cu = carry_units(res, st)
            comp_carry["tool_results"] += cu
            totals["result_tok"] += tok
            totals["result_carry"] += cu
            c = cats[category(name)]
            c["n"] += 1
            c["tok"] += tok
            c["carry"] += cu
            c["img_tok"] += res["ti"]
            c["sizes"].append(tok)
            if name.startswith("mcp__"):
                mt = mcp_tools[name]
                mt["n"] += 1
                mt["tok"] += tok
                mt["carry"] += cu
                mt["img"] += res["ti"]

            if res["guard"]:
                g = res["guard"]
                guards[g]["denies"] += 1
                if use:
                    tu = turn_usage.get(use["turn"])
                    if tu:
                        deny_turn_cost[g].append(usage_units(tu) + 5.0 * int(tu.get("output_tokens") or 0))
                    fup = followup(st, 0, use)
                    guards[g][fup] += 1
                    mm0 = re.search(r"pesa ([\d,]+) bytes", res["gmsg"])
                    corpus["denied"].append({
                        "guard": g, "tool": use["name"], "input": use["input"],
                        "bytes": int(mm0.group(1).replace(",", "")) if mm0 else None,
                        "prev_read_chars": None,   # se completa abajo para read-guard
                        "ctx": (int(tu.get("cache_read_input_tokens") or 0)
                                + int(tu.get("cache_creation_input_tokens") or 0)
                                + int(tu.get("input_tokens") or 0)) if tu else None,
                        "turn_cost": round(usage_units(tu) + 5.0 * int(tu.get("output_tokens") or 0)) if tu else None,
                        "k": turns_after(st, res["turn"]), "followup": fup})
                    if g == "read-guard":
                        fp = str(use["input"].get("file_path") or "")
                        corpus["denied"][-1]["prev_read_chars"] = read_chars_by_path.get(fp)
                        prev = read_turn_by_path.get(fp)
                        if prev is not None:
                            readguard_gaps.append((res["turn"] - prev, followup(st, 0, use)))
                        if prev is None:
                            readguard_audit["no_prior_read_seen_in_stream"] += 1
                        elif any(prev <= b <= res["turn"] for b in st.boundaries):
                            readguard_audit["deny_after_compaction"] += 1
                        else:
                            readguard_audit["deny_valid"] += 1
                    if g == "bigread-guard":
                        fp = str(use["input"].get("file_path") or "")
                        cls = read_class(fp)
                        mm = re.search(r"pesa ([\d,]+) bytes", res["gmsg"])
                        why = ("size" if mm else "generated_file" if "generado (lockfile" in res["gmsg"]
                               else "generated_dir" if "carpeta generada" in res["gmsg"] else "base64")
                        row = bigread_rows[cls + "/" + why]
                        row["n"] += 1
                        row["bytes"] += int(mm.group(1).replace(",", "")) if mm else 0
                continue

            if not use:
                continue
            inp = use["input"]
            if name == "Read":
                fp = str(inp.get("file_path") or "")
                cls = read_class(fp)
                rc = read_by_class[cls]
                ranged = bool(inp.get("offset") or inp.get("limit"))
                if not res["err"]:
                    if ranged:
                        rc["n_range"] += 1
                    else:
                        rc["n_full"] += 1
                        rc["tok_full"] += tok
                        rc["carry_full"] += cu
                        rc["sizes_full"].append(tok)
                        read_turn_by_path[fp] = res["turn"]
                        read_chars_by_path[fp] = res["chars"]
                    if cls == "image":
                        img_reads["n"] += 1
                        img_reads["tok"].append(tok)
                        img_reads["bytes"].append(res["bimg"])
                    tu = turn_usage.get(use["turn"])
                    corpus["read"].append({
                        "path": fp, "ranged": ranged, "chars": res["chars"],
                        "img_bytes": res["bimg"], "tok": round(tok, 1), "turn": res["turn"],
                        "k": turns_after(st, res["turn"]),
                        "turn_cost": round(usage_units(tu) + 5.0 * int(tu.get("output_tokens") or 0)) if tu else None})
                    if not ranged and cls != "image" and res["chars"] > 200000:
                        big_text_reads["over_200k_chars"] += 1
            elif name in ("Bash", "PowerShell"):
                cmd = str(inp.get("command") or "")
                h = cmd_head(cmd)
                b = bash_heads[h]
                b["n"] += 1
                b["tok"] += tok
                b["carry"] += cu
                if res["chars"] > BIG_CHARS:
                    b["big_n"] += 1
                    b["big_tok"] += tok
                    b["big_carry"] += cu
                tu = turn_usage.get(use["turn"])
                corpus["bash"].append({"tool": name, "command": cmd[:4000],
                                       "chars": res["chars"], "tok": round(tok, 1),
                                       "err": res["err"], "turn": res["turn"],
                                       "k": turns_after(st, res["turn"]),
                                       "turn_cost": round(usage_units(tu) + 5.0 * int(tu.get("output_tokens") or 0)) if tu else None})

    # ---------------- agregados serializables
    def catrow(v):
        s = v["sizes"]
        return {"n": v["n"], "tokens": round(v["tok"]), "image_tokens": round(v["img_tok"]),
                "carry_units": round(v["carry"]),
                "p50": round(pct(s, 0.5)), "p90": round(pct(s, 0.9)), "p99": round(pct(s, 0.99)),
                "max": round(max(s)) if s else 0}

    cat_rows = {k: catrow(v) for k, v in cats.items()}
    tot_carry = totals["result_carry"] or 1.0
    tot_tok = totals["result_tok"] or 1.0
    for v in cat_rows.values():
        v["share_tokens"] = round(v["tokens"] / tot_tok, 4)
        v["share_carry"] = round(v["carry_units"] / tot_carry, 4)
    top_cats = dict(sorted(cat_rows.items(), key=lambda kv: -kv[1]["carry_units"])[:25])

    read_rows = {}
    for k, v in read_by_class.items():
        s = v["sizes_full"]
        read_rows[k] = {"n_full": v["n_full"], "n_range": v["n_range"],
                        "tokens_full": round(v["tok_full"]), "carry_full": round(v["carry_full"]),
                        "p50": round(pct(s, 0.5)), "p90": round(pct(s, 0.9)),
                        "p99": round(pct(s, 0.99)), "max": round(max(s)) if s else 0}

    bash_rows = {}
    for k, v in sorted(bash_heads.items(), key=lambda kv: -kv[1]["big_carry"])[:20]:
        bash_rows[k] = {kk: (round(vv) if isinstance(vv, float) else vv) for kk, vv in v.items()}
    big_total = {"n": sum(v["big_n"] for v in bash_heads.values()),
                 "tokens": round(sum(v["big_tok"] for v in bash_heads.values())),
                 "carry_units": round(sum(v["big_carry"] for v in bash_heads.values()))}

    guard_rows = {}
    for g, cn in guards.items():
        n = cn["denies"]
        guard_rows[g] = {
            "denies": n, "retry_same": cn["retry_same"], "bypass": cn["bypass"],
            "adapted": cn["adapted"], "other": cn["other"],
            "friction_rate": round((cn["retry_same"] + cn["bypass"]) / n, 4) if n else 0.0}

    # lo que el log de ahorro de goldentokens AFIRMA vs el coste real de las imagenes
    claimed = {}
    sav = os.path.join(HOME, ".claude", "goldentokens-savings.jsonl")
    if os.path.isfile(sav):
        agg = collections.Counter()
        cnt = collections.Counter()
        with open(sav, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                agg[r.get("tool")] += int(r.get("saved") or 0)
                cnt[r.get("tool")] += 1
        claimed = {k: {"events": cnt[k], "claimed_tokens": agg[k]} for k in agg}

    img_stat = {
        "full_image_reads": img_reads["n"],
        "tokens_p50": round(pct(img_reads["tok"], 0.5)),
        "tokens_p90": round(pct(img_reads["tok"], 0.9)),
        "tokens_max": round(max(img_reads["tok"])) if img_reads["tok"] else 0,
        "bytes_p50": round(pct(img_reads["bytes"], 0.5)),
        "bytes_p90": round(pct(img_reads["bytes"], 0.9)),
        "bytes_max": max(img_reads["bytes"]) if img_reads["bytes"] else 0,
        "reads_over_200k_bytes": sum(1 for b in img_reads["bytes"] if b > 200000),
        "tokens_if_priced_as_bytes_div_4_for_those": round(
            sum(b / 4.0 for b in img_reads["bytes"] if b > 200000)),
        "real_tokens_for_those": round(
            sum(t for t, b in zip(img_reads["tok"], img_reads["bytes"]) if b > 200000)),
    }

    modeled = sum(comp_carry.values())
    cr_cc_in = in_units
    comp_rows = {k: {"carry_units": round(v), "share_of_input_side": round(v / cr_cc_in, 4)}
                 for k, v in sorted(comp_carry.items(), key=lambda kv: -kv[1])}
    comp_rows["unmodeled_prefix_and_error"] = {
        "carry_units": round(max(0.0, cr_cc_in - modeled)),
        "share_of_input_side": round(max(0.0, cr_cc_in - modeled) / cr_cc_in, 4)}
    turns_info = {
        "assistant_turns": len(ctx_sizes),
        "context_tokens_p50": round(pct(ctx_sizes, 0.5)),
        "context_tokens_p90": round(pct(ctx_sizes, 0.9)),
        "context_tokens_mean": round(sum(ctx_sizes) / max(1, len(ctx_sizes))),
        "first_turn_prefix_p50": round(pct(first_ctx, 0.5)),
        "first_turn_prefix_min": min(first_ctx) if first_ctx else 0,
        "input_side_units_total": round(in_units),
        "output_units_total_x5": round(out_units),
        "output_share_of_total": round(out_units / max(1.0, in_units + out_units), 4),
        "tool_calls_per_turn_mean": round(sum(calls_per_turn) / max(1, len(calls_per_turn)), 3),
        "turns_with_parallel_calls": sum(1 for c in calls_per_turn if c > 1),
        "turns_with_tool_calls": len(calls_per_turn),
    }
    deny_cost_rows = {g: {"n": len(v), "turn_cost_mean": round(sum(v) / len(v)),
                          "turn_cost_p50": round(pct(v, 0.5)), "turn_cost_total": round(sum(v))}
                      for g, v in deny_turn_cost.items() if v}

    report = {
        "generated": datetime.datetime.now().isoformat(timespec="seconds"),
        "model": {
            "text_tokens": "chars/4", "image_tokens": "min(1600, w*h/750) @1568px",
            "carry": "T*(1.25+0.10*turns_until_compaction)", "estimate": True},
        "meta": {k: (round(v) if isinstance(v, float) else v) for k, v in totals.items()},
        "usage_totals_api": dict(usage_tot),
        "categories_top25_by_carry": top_cats,
        "read_by_class": read_rows,
        "image_reads": img_stat,
        "bash_big_outputs_over_8000_chars": big_total,
        "bash_big_outputs_by_command_head": bash_rows,
        "guards": guard_rows,
        "guard_denial_turn_cost": deny_cost_rows,
        "bigread_denials_by_class_and_reason": dict(bigread_rows),
        "hook_context_injections": {k: {"n": v, "tokens": round(hookctx_tok[k])}
                                    for k, v in hookctx.items()},
        "cost_by_context_size": {lab: {"turns": v["turns"], "units": round(v["units"]),
                                       "share_units": round(v["units"] / max(1.0, in_units + out_units), 4)}
                                 for lab, v in ctx_bucket.items()},
        "mcp_tools_top15_by_carry": {k: {"n": v["n"], "tokens": round(v["tok"]),
                                         "image_tokens": round(v["img"]), "carry_units": round(v["carry"])}
                                     for k, v in sorted(mcp_tools.items(), key=lambda kv: -kv[1]["carry"])[:15]},
        "context_composition_by_carry": comp_rows,
        "turns": turns_info,
        "readguard_audit": dict(readguard_audit),
        "readguard_gap_turns_and_followup": sorted(readguard_gaps),
        "savings_log_claims": claimed,
    }
    return report, corpus


def check(report):
    errs = []
    m = report["meta"]
    if m["streams"] < 100:
        errs.append("streams<100 (%d)" % m["streams"])
    if m["results"] < 5000:
        errs.append("results<5000 (%d)" % m["results"])
    sh = sum(v["share_carry"] for v in report["categories_top25_by_carry"].values())
    if not (0.5 <= sh <= 1.0001):
        errs.append("top25 carry share fuera de rango: %.3f" % sh)
    if not report["guards"]:
        errs.append("no se vio ningun deniego de guard")
    blob = json.dumps(report)
    if re.search(r"[A-Za-z]:\\\\Users|/c/Users|@gmail", blob):
        errs.append("el informe contiene rutas/identidad")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--projects", default=PROJECTS)
    ap.add_argument("--out", default=None)
    ap.add_argument("--corpus", default=DEFAULT_CORPUS)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--progress", action="store_true")
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.projects, "**", "*.jsonl"), recursive=True))
    if not files:
        print("sin transcripts en", a.projects)
        return 2
    streams, nlines = parse_all(files, a.progress)
    report, corpus = analyze(streams)
    report["meta"]["files"] = len(files)
    report["meta"]["lines"] = nlines
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1, ensure_ascii=False)
    if a.corpus:
        os.makedirs(os.path.dirname(os.path.abspath(a.corpus)), exist_ok=True)
        with open(a.corpus, "w", encoding="utf-8") as f:
            json.dump(corpus, f, ensure_ascii=False)
    if a.check:
        errs = check(report)
        for e in errs:
            print("FALLO:", e)
        if errs:
            return 1
        print("HISTORY ANALYSIS OK files=%d streams=%d results=%d" % (
            len(files), report["meta"]["streams"], report["meta"]["results"]))
        return 0
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
