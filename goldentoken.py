#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""goldentoken — instalador por NIVEL DE RIESGO para Claude Code (Windows).

  goldentoken -s / --safe        solo hooks de riesgo BAJO (correctness pura)
  goldentoken -m / --medium      hasta riesgo MEDIO (incluye lo de -s)
  goldentoken -d / --dangerous   activa TODO, incl. el de riesgo ALTO (incluye -m)
  goldentoken --uninstall        quita todo lo instalado

Cada componente se activa solo si su tier <= el elegido. Reejecutar con otro nivel
RECONFIGURA (quita lo que sobra, añade lo que falta). No pisa tus otros hooks
(p.ej. globalcontext); usa rutas cortas 8.3 sin comillas; hace backup y manifiesto.

Riesgo de cada componente (ver RISK-TRACKING.md), de menor a mayor:
  safe      output-cap    solo AVISA de salidas enormes (no corta nada) -> 0 degradación
  safe      shell-guard   deniega footguns de shell Windows de alta confianza, con el fix
  medium    read-guard    bloquea RELEER un fichero de contenido idéntico (R3)
  medium    conciso       output-style que recorta prosa (R4; opt-in vía /output-style)
  dangerous img-redirect  auto-downscale de imágenes (R1: el mayor ahorro, riesgo de
                          perder detalle fino) -> por eso es el único 'dangerous'
"""
import argparse
import ctypes
import json
import os
import shutil
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO = os.path.dirname(os.path.abspath(__file__))
HOOKS_DIR = os.path.join(REPO, "hooks")
HOME = os.path.expanduser("~")
CLAUDE = os.path.join(HOME, ".claude")
SETTINGS = os.path.join(CLAUDE, "settings.json")
STYLES_DIR = os.path.join(CLAUDE, "output-styles")
STYLE_DST = os.path.join(STYLES_DIR, "conciso.md")
MANIFEST = os.path.join(CLAUDE, "goldentokens-install.json")
BACKUP = os.path.join(CLAUDE, "settings.json.gt-backup")
SKILL_SRC = os.path.join(REPO, "skills", "goldentokens", "SKILL.md")
SKILL_DIR = os.path.join(CLAUDE, "skills", "goldentokens")
SKILL_DST = os.path.join(SKILL_DIR, "SKILL.md")
TAG = "goldentokens"

TIER_LEVEL = {"safe": 1, "medium": 2, "dangerous": 3}

# name, tier, kind, (event, matcher, file) para hooks
COMPONENTS = [
    {"name": "capability-guard", "tier": "safe", "kind": "hook",
     "event": "PreToolUse", "matcher": "Bash|PowerShell", "file": "capability_guard.py",
     "desc": "candado: deniega operaciones por encima del nivel instalado (techo real)"},
    {"name": "output-cap",   "tier": "safe",      "kind": "hook",
     "event": "PostToolUse", "matcher": "*",               "file": "output_cap.py",
     "desc": "avisa de salidas enormes (no corta) — 0 degradación"},
    {"name": "shell-guard",  "tier": "safe",      "kind": "hook",
     "event": "PreToolUse",  "matcher": "Bash|PowerShell", "file": "shell_guard.py",
     "desc": "deniega footguns de shell Windows (alta confianza, con fix)"},
    {"name": "read-guard",   "tier": "medium",    "kind": "hook",
     "event": "PreToolUse",  "matcher": "Read",            "file": "read_guard.py",
     "desc": "bloquea releer un fichero de contenido idéntico (R3)"},
    {"name": "conciso",      "tier": "medium",    "kind": "style",
     "desc": "output-style que recorta prosa (R4; opt-in vía /output-style)"},
    {"name": "img-redirect", "tier": "dangerous", "kind": "hook",
     "event": "PreToolUse",  "matcher": "Read",            "file": "img_redirect.py",
     "desc": "auto-downscale de imágenes (R1: mayor ahorro, riesgo de detalle fino)"},
]


def short(p):
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, 1024)
    return buf.value if n else str(p)


def is_ours(cmd):
    c = str(cmd).replace("/", "\\").lower()
    return TAG in c or short(HOOKS_DIR).lower() in c or HOOKS_DIR.lower() in c


def strip_ours(event_list):
    out = []
    for grp in event_list:
        if not isinstance(grp, dict):
            out.append(grp)
            continue
        hooks = [h for h in grp.get("hooks", [])
                 if not (isinstance(h, dict) and is_ours(h.get("command", "")))]
        if hooks:
            g = dict(grp)
            g["hooks"] = hooks
            out.append(g)
    return out


def load_settings():
    if os.path.isfile(SETTINGS):
        with open(SETTINGS, encoding="utf-8-sig") as f:
            return json.load(f), True
    os.makedirs(CLAUDE, exist_ok=True)
    return {}, False


def save_settings(settings):
    with open(SETTINGS, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)


def check_deps():
    missing = [("pillow" if m == "PIL" else m) for m in ("PIL", "numpy")
               if not _has(m)]
    if missing:
        print(f"  [!] Faltan (solo las necesita `img`): {', '.join(missing)} "
              f"-> pip install {' '.join(missing)}")
    else:
        print("  [ok] Dependencias presentes (Pillow, numpy).")


def _has(m):
    try:
        __import__(m); return True
    except Exception:
        return False


def clear_ours(settings):
    """Quita hooks de goldentokens del settings y borra el output-style."""
    hooks_cfg = settings.get("hooks", {})
    for ev in ("PreToolUse", "PostToolUse"):
        if ev in hooks_cfg and isinstance(hooks_cfg[ev], list):
            hooks_cfg[ev] = strip_ours(hooks_cfg[ev])
            if not hooks_cfg[ev]:
                del hooks_cfg[ev]
    if "hooks" in settings and not settings["hooks"]:
        settings.pop("hooks", None)
    if os.path.isfile(STYLE_DST):
        os.remove(STYLE_DST)
    if os.path.isfile(SKILL_DST):
        os.remove(SKILL_DST)
        try:
            os.rmdir(SKILL_DIR)
        except OSError:
            pass


def install_skill(tier):
    """Copia la skill estampando el nivel activo (enseña a la IA el catálogo)."""
    os.makedirs(SKILL_DIR, exist_ok=True)
    with open(SKILL_SRC, encoding="utf-8") as f:
        body = f.read().replace("{{TIER}}", tier)
    with open(SKILL_DST, "w", encoding="utf-8") as f:
        f.write(body)
    return SKILL_DST


def do_install(tier):
    lvl = TIER_LEVEL[tier]
    print(f"== goldentoken: instalando nivel '{tier}' ==")
    print(f"  repo: {REPO}")
    check_deps()

    settings, existed = load_settings()
    if existed and not os.path.isfile(BACKUP):
        shutil.copy2(SETTINGS, BACKUP)
        print(f"  [ok] backup -> {BACKUP}")

    clear_ours(settings)  # reconfigurable: parte de limpio
    hooks_cfg = settings.setdefault("hooks", {})
    py = short(sys.executable)

    on, off = [], []
    added = []
    groups = {}
    for c in COMPONENTS:
        active = TIER_LEVEL[c["tier"]] <= lvl
        (on if active else off).append(c)
        if not active:
            continue
        if c["kind"] == "hook":
            path = short(os.path.join(HOOKS_DIR, c["file"]))
            if " " in path:
                print(f"  [!] AVISO: ruta corta de {c['file']} con espacios; ¿8.3 desactivado?")
            cmd = f"{py} {path}"
            ev_list = hooks_cfg.setdefault(c["event"], [])
            key = (c["event"], c["matcher"])
            if key not in groups:
                grp = {"matcher": c["matcher"], "hooks": []}
                ev_list.append(grp)
                groups[key] = grp
            groups[key]["hooks"].append({"type": "command", "command": cmd})
            added.append({"event": c["event"], "matcher": c["matcher"], "command": cmd})
        elif c["kind"] == "style":
            os.makedirs(STYLES_DIR, exist_ok=True)
            shutil.copy2(os.path.join(REPO, "config", "output-style-conciso.md"), STYLE_DST)

    if not settings.get("hooks"):
        settings.pop("hooks", None)
    save_settings(settings)

    skill_dst = install_skill(tier)  # la skill se instala en todos los niveles (enseña + marca el techo)

    json.dump({"version": 3, "repo": REPO, "tier": tier, "hooks_added": added,
               "output_style": STYLE_DST if any(c["kind"] == "style" for c in on) else None,
               "skill": skill_dst,
               "settings_backup": BACKUP if os.path.isfile(BACKUP) else None},
              open(MANIFEST, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    print(f"\n  ACTIVADOS ({tier}):")
    for c in on:
        print(f"    [x] {c['name']:<13} {c['tier']:<9} — {c['desc']}")
    if off:
        print("  no activados (nivel superior):")
        for c in off:
            print(f"    [ ] {c['name']:<13} {c['tier']:<9} — {c['desc']}")
    if any(c["kind"] == "style" for c in on):
        print("\n  output-style 'conciso' instalado pero opt-in: /output-style conciso")
    print("  Reinicia Claude Code para cargar los hooks.  Desinstalar: goldentoken --uninstall")
    return 0


def do_uninstall():
    print("== goldentoken: desinstalando ==")
    if os.path.isfile(SETTINGS):
        settings, _ = load_settings()
        before = 0
        for ev in ("PreToolUse", "PostToolUse"):
            before += sum(len(g.get("hooks", [])) for g in settings.get("hooks", {}).get(ev, [])
                          if isinstance(g, dict))
        clear_ours(settings)
        after = 0
        for ev in ("PreToolUse", "PostToolUse"):
            after += sum(len(g.get("hooks", [])) for g in settings.get("hooks", {}).get(ev, [])
                         if isinstance(g, dict))
        save_settings(settings)
        print(f"  [ok] {before - after} hooks retirados; output-style eliminado.")
    if os.path.isfile(MANIFEST):
        os.remove(MANIFEST)
        print("  [ok] manifiesto eliminado.")
    print("  (backup settings.json.gt-backup conservado.)  Reinicia Claude Code.")
    return 0


def interactive_select():
    """Menú de selección de nivel. ESC o entorno no interactivo -> 'safe' de serie."""
    opts = [
        ("safe", "solo avisos + shell-guard. Bloquea todo ship. Cero cambios automáticos."),
        ("medium", "+ read-guard + estilo conciso. Permite ship commit local; bloquea push."),
        ("dangerous", "+ img-redirect (auto-downscale, el 88% del ahorro). Permite ship push."),
    ]
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return "safe"
    try:
        import msvcrt
        idx = 1  # por defecto resalta 'medium'
        print("\n  Elige el nivel de goldentokens (flechas, Enter; ESC = safe):\n")
        first = True
        while True:
            if not first:
                sys.stdout.write(f"\033[{len(opts)}A")
            first = False
            for i, (name, desc) in enumerate(opts):
                mark = ">" if i == idx else " "
                col = "\033[1m" if i == idx else "\033[2m"
                sys.stdout.write(f"\r  {col}{mark} {name:<10}\033[0m {desc}\033[K\n")
            sys.stdout.flush()
            k = msvcrt.getwch()
            if k == "\r":
                print()
                return opts[idx][0]
            if k == "\x1b":
                print("\n  (ESC) -> safe\n")
                return "safe"
            if k in ("\xe0", "\x00"):
                a = msvcrt.getwch()
                if a == "H":
                    idx = (idx - 1) % len(opts)
                elif a == "P":
                    idx = (idx + 1) % len(opts)
    except Exception:
        try:
            print("\n  Nivel: 1) safe  2) medium  3) dangerous  [Enter=safe]")
            c = input("  > ").strip()
            return {"1": "safe", "2": "medium", "3": "dangerous"}.get(c, "safe")
        except Exception:
            return "safe"


def do_stats():
    log = os.path.join(CLAUDE, "goldentokens-savings.jsonl")
    if not os.path.isfile(log):
        print("goldentoken --stats: aún no hay registro de ahorro "
              "(se genera cuando los hooks actúan: img-redirect, read-guard).")
        return 0
    by, total, n = {}, 0, 0
    try:
        with open(log, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                    s = int(d.get("saved", 0))
                except Exception:
                    continue
                tool = d.get("tool", "?")
                by[tool] = by.get(tool, 0) + s
                total += s
                n += 1
    except Exception as e:
        print(f"goldentoken --stats: no pude leer el registro: {e}", file=sys.stderr)
        return 1
    print("== goldentokens - ahorro estimado acumulado ==")
    print(f"  eventos registrados: {n}")
    for tool, s in sorted(by.items(), key=lambda x: -x[1]):
        print(f"    {tool:<14} ~{s:,} tok")
    print(f"  TOTAL estimado ahorrado: ~{total:,} tokens")
    print("  (estimacion: cota superior; no descuenta relecturas del original tras un downscale.)")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="goldentoken", add_help=True,
                                 description="Instalador por nivel de riesgo de goldentokens.")
    g = ap.add_mutually_exclusive_group(required=False)
    g.add_argument("-s", "--safe", action="store_const", dest="tier", const="safe",
                   help="solo hooks de riesgo BAJO")
    g.add_argument("-m", "--medium", action="store_const", dest="tier", const="medium",
                   help="hasta riesgo MEDIO (incluye -s)")
    g.add_argument("-d", "--dangerous", action="store_const", dest="tier", const="dangerous",
                   help="TODO, incl. riesgo ALTO (incluye -m)")
    g.add_argument("--uninstall", action="store_true", help="quitar todo")
    g.add_argument("--stats", "-sts", action="store_true", dest="stats",
                   help="ver el ahorro estimado acumulado")
    args = ap.parse_args(argv)
    if args.stats:
        return do_stats()
    if args.uninstall:
        return do_uninstall()
    tier = args.tier or interactive_select()  # sin flag -> menú interactivo (o 'safe' si no es TTY/ESC)
    return do_install(tier)


if __name__ == "__main__":
    sys.exit(main())
