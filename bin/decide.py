#!/usr/bin/env python3
"""decide - clasifica MUCHOS items en local (modelo Laya, ~400M params, sin LLM) y devuelve
solo los que importan, para no leerlos todos. Un filtro previo, no un oraculo.

Uso:
  decide <items.json|.jsonl> --field body --choice 'bug|feature|question|spam' --keep bug
  decide app.log --lines --choice 'error|warning|noise' --keep error
  ... | decide - --lines --choice 'relevante|irrelevante' --keep relevante
  decide <items> --noul 'Is `text` spam or bulk marketing?' --keep true
  decide <items> --score 'calm|annoyed|furious' --keep furious
  decide stop | status      # apaga / consulta el servidor residente

Opciones utiles:
  --choice 'a=desc|b=desc'  opciones con descripcion (mejora el acierto)
  --ask '...'               instruccion; el item se referencia como `text`
  --keep a,b                clases que se muestran (sin --keep: solo el recuento)
  --min-conf 0.0            descarta abajo de esa confianza (0-1)
  --out res.jsonl           guarda TODOS los items con clase/probs (luego: jsonq res.jsonl ...)
  --id-field number         campo que identifica el item en la salida (por defecto el indice)
  --width 100 --limit N --model auto|english|multilingual

Como funciona: la 1a llamada lanza un servidor local (127.0.0.1:47311) que carga el modelo
(~100 s en CPU la primera vez, luego 0); se apaga solo tras 30 min sin uso. CPU: ~0.3 s/item
(1000 items ~ 5 min). GPU CUDA: ~10 ms/item.

Cuando SI: triaje de issues/tickets/emails/logs/resultados de tests (cientos de items) donde
solo te interesa una clase. Cuando NO: pocos items (leelos), buscar texto literal (grepq),
"que archivos tocan X" (grep gana), preguntas abstractas en --noul (solo entiende preguntas
concretas tipo spam/urgencia/enfado; "requiere cambiar codigo?" da basura).
Requiere: pip install laya   (checkpoints ~1.5 GB, se descargan solos de Hugging Face).
"""
import argparse
import http.client
import json
import os
import subprocess
import sys
import time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# logger de ahorro compartido (opcional; nunca rompe si no esta)
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks"))
try:
    import _savings
except Exception:
    _savings = None

HOST, PORT = "127.0.0.1", 47311
IDLE_S = 30 * 60
STATE_DIR = os.environ.get("GOLDENTOKENS_HOME") or os.path.join(os.path.expanduser("~"), ".goldentokens")
LOG_FILE = os.path.join(STATE_DIR, "decide-server.log")


def _winpath(p):
    if os.name == "nt" and len(p) > 2 and p[0] == "/" and p[2] == "/" and p[1].isalpha():
        return p[1].upper() + ":/" + p[3:]
    return p


def _read_text(path):
    if path == "-":
        return sys.stdin.read()
    wp = _winpath(path)
    if not os.path.isfile(wp):
        print(f"decide: no existe {path}", file=sys.stderr)
        sys.exit(2)
    raw = open(wp, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def _get(obj, dotted):
    for k in dotted.split("."):
        if isinstance(obj, dict):
            obj = obj.get(k)
        else:
            return None
    return obj


def load_items(path, lines, field, id_field, limit, max_chars):
    """Devuelve lista de (id, texto). JSON array / JSONL de objetos (con --field) o lineas."""
    data = _read_text(path).lstrip("﻿")
    out = []
    if lines:
        for i, ln in enumerate(data.splitlines()):
            if ln.strip():
                out.append((i + 1, ln.strip()))
    else:
        try:
            recs = json.loads(data)
            if isinstance(recs, dict):
                recs = [recs]
        except Exception:
            recs = [json.loads(l) for l in data.splitlines() if l.strip()]
        for i, r in enumerate(recs):
            if isinstance(r, str):
                txt, rid = r, i
            else:
                if not field:
                    print("decide: los items son objetos; indica --field <campo de texto>", file=sys.stderr)
                    sys.exit(2)
                txt = _get(r, field)
                rid = _get(r, id_field) if id_field else i
                if txt is None:
                    continue
            out.append((rid, str(txt)))
    if limit:
        out = out[:limit]
    return [(rid, t[:max_chars]) for rid, t in out]


def build_question(args):
    if args.choice:
        crit = {}
        for part in args.choice.split("|"):
            name, _, desc = part.partition("=")
            crit[name.strip()] = desc.strip() or None
        if len(crit) < 2:
            print("decide: --choice necesita al menos 2 opciones separadas por |", file=sys.stderr)
            sys.exit(2)
        return {"type": "choice", "instructions": args.ask or "Which option best describes `text`?",
                "criteria": crit}, list(crit)
    if args.noul:
        return {"type": "noul", "instructions": args.noul}, ["true", "false"]
    if args.score:
        levels = [s.strip() for s in args.score.split("|")]
        return {"type": "score", "instructions": args.ask or "Which level describes `text`?",
                "criteria": levels}, levels
    print("decide: indica --choice, --noul o --score", file=sys.stderr)
    sys.exit(2)


# ------------------------------------------------------------------ servidor residente
def serve():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    from laya import Router
    router = Router(max_loaded=2, preload=False)
    last = {"t": time.time()}
    lock = threading.Lock()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/stop":
                self._send(200, {"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            self._send(200, {"ok": True, "loaded": router.loaded, "pid": os.getpid(),
                             "idle_s": int(time.time() - last["t"])})

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(n) or b"{}")
            last["t"] = time.time()
            model = req.get("model") or "english"
            with lock:
                agent = router.load(model)
                res = []
                for txt in req["items"]:
                    try:
                        r = agent.system_one({"text": txt}, {"q": req["question"]})["answers"]["q"]
                    except Exception as e:
                        r = {"error": str(e)}
                    res.append(r)
                    last["t"] = time.time()
            self._send(200, {"results": res, "model": model})

    srv = ThreadingHTTPServer((HOST, PORT), H)

    def reaper():
        while True:
            time.sleep(30)
            if time.time() - last["t"] > IDLE_S:
                srv.shutdown()
                return
    threading.Thread(target=reaper, daemon=True).start()
    srv.serve_forever()


def _http(method, path, body=None, timeout=10):
    c = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    c.request(method, path, body=json.dumps(body).encode() if body is not None else None,
              headers={"Content-Type": "application/json"})
    r = c.getresponse()
    return json.loads(r.read())


def ensure_server():
    try:
        return _http("GET", "/health", timeout=3)
    except Exception:
        pass
    os.makedirs(STATE_DIR, exist_ok=True)
    log = open(LOG_FILE, "ab")
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "serve"], stdout=log, stderr=log,
                     stdin=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    print("decide: arrancando servidor local (primera vez: descarga/carga del modelo, hasta ~3 min)...",
          file=sys.stderr)
    t0 = time.time()
    while time.time() - t0 < 900:
        time.sleep(2)
        try:
            return _http("GET", "/health", timeout=3)
        except Exception:
            continue
    print(f"decide: el servidor no arranca; mira {LOG_FILE}", file=sys.stderr)
    sys.exit(1)


def pick_model(items, want):
    """english = ModernBERT-large: mas preciso y aguanta bien el espanol (28/30 vs 25/30 del
    multilingual en la bateria). multilingual solo si hay alfabetos no latinos."""
    if want != "auto":
        return want
    try:
        from laya import detect_script
    except Exception:
        return "english"
    non_latin = sum(1 for _, t in items if detect_script(t) != "latin")
    return "multilingual" if non_latin >= max(1, len(items) // 10) else "english"


# ------------------------------------------------------------------ CLI
def main():
    if any(arg in ("-h", "--help") for arg in sys.argv[1:]):
        print(__doc__)
        return
    if len(sys.argv) > 1 and sys.argv[1] in ("serve", "stop", "status"):
        cmd = sys.argv[1]
        if cmd == "serve":
            return serve()
        try:
            r = _http("GET", "/stop" if cmd == "stop" else "/health", timeout=3)
            print("decide: servidor parado" if cmd == "stop" else
                  f"decide: servidor activo pid {r['pid']}, modelos {r['loaded']}, idle {r['idle_s']}s")
        except Exception:
            print("decide: no hay servidor activo")
        return

    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("path")
    ap.add_argument("--lines", action="store_true")
    ap.add_argument("--field")
    ap.add_argument("--id-field")
    ap.add_argument("--choice")
    ap.add_argument("--noul")
    ap.add_argument("--score")
    ap.add_argument("--ask")
    ap.add_argument("--keep")
    ap.add_argument("--min-conf", type=float, default=0.0)
    ap.add_argument("--out")
    ap.add_argument("--width", type=int, default=100)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-chars", type=int, default=1500)
    ap.add_argument("--model", default="auto", choices=["auto", "english", "multilingual"])
    ap.add_argument("-h", "--help", action="store_true")
    args = ap.parse_args()
    if args.help:
        print(__doc__)
        return

    items = load_items(args.path, args.lines, args.field, args.id_field, args.limit, args.max_chars)
    if not items:
        print("decide: 0 items", file=sys.stderr)
        sys.exit(2)
    question, labels = build_question(args)
    keep = [k.strip() for k in args.keep.split(",")] if args.keep else []
    for k in keep:
        if k not in labels:
            print(f"decide: --keep {k} no esta entre las opciones {labels}", file=sys.stderr)
            sys.exit(2)

    ensure_server()
    model = pick_model(items, args.model)
    t0 = time.time()
    # en trozos para que una peticion larga no se coma el timeout
    results = []
    CH = 50
    for i in range(0, len(items), CH):
        chunk = [t for _, t in items[i:i + CH]]
        r = _http("POST", "/predict", {"items": chunk, "question": question, "model": model},
                  timeout=60 * CH)
        results.extend(r["results"])
        if len(items) > CH:
            print(f"decide: {min(i + CH, len(items))}/{len(items)}", file=sys.stderr, end="\r")
    dt = time.time() - t0

    rows, counts = [], {}
    for (rid, txt), r in zip(items, results):
        if "error" in r:
            label, conf = "error", 0.0
        elif question["type"] == "choice":
            label, conf = r["choice"], r["probabilities"].get(r["choice"], r.get("confidence", 0.0))
        elif question["type"] == "noul":
            p = r["noul"]
            label, conf = ("true", p) if p >= 0.5 else ("false", 1 - p)
        else:
            # score = valor esperado (p.ej. 1.7 en 0..2); la etiqueta es el nivel mas probable
            probs = r.get("probabilities") or {}
            best = max(probs, key=probs.get) if probs else str(int(round(r.get("score", 0))))
            label, conf = labels[int(best)], probs.get(best, r.get("confidence", 0.0))
        counts[label] = counts.get(label, 0) + 1
        rows.append({"id": rid, "label": label, "conf": round(float(conf), 3), "text": txt,
                     "probs": r.get("probabilities")})

    if args.out:
        with open(_winpath(args.out), "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary = " · ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
    print(f"decide: {len(items)} items · {summary}   [{model}, {dt / len(items):.2f}s/item]")
    if keep:
        kept = [r for r in rows if r["label"] in keep and r["conf"] >= args.min_conf]
        print(f"kept ({','.join(keep)}, conf>={args.min_conf}): {len(kept)}")
        for r in kept:
            t = r["text"].replace("\n", " ")
            if len(t) > args.width:
                t = t[:args.width - 1] + "…"
            print(f"#{r['id']} ({r['conf']:.2f}) {t}")
        hidden = sum(len(r["text"]) for r in rows) - sum(min(len(r["text"]), args.width) for r in kept)
        if _savings and hidden > 0:
            _savings.log("decide", hidden // 4, note=f"{len(items)} items -> {len(kept)} mostrados")
    if args.out:
        print(f"(todo en {args.out}; jsonq {args.out} --where '.label==X' --pick id,conf)")


if __name__ == "__main__":
    main()
