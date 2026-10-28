#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""goldentoken - niveles y gestión global para Claude Code y Codex (Windows).

  goldentoken -s / --safe        low-risk hooks only (pure correctness)
  goldentoken -m / --medium      up to MEDIUM risk (includes -s)
  goldentoken -d / --dangerous   enables EVERYTHING, incl. HIGH risk (includes -m)
  goldentoken --uninstall        remove everything installed

Each component activates only if its tier <= the chosen one. Re-running with another
level RECONFIGURES (removes what is above, adds what is below). Does not overwrite your
other hooks (e.g. globalcontext); uses 8.3 short paths without quotes; backup + manifest.

Risk of each component (see RISK-TRACKING.md), lowest to highest:
  safe      output-cap    only WARNS about huge outputs (cuts nothing) -> 0 degradation
  safe      shell-guard   denies high-confidence Windows shell footguns, with the fix
  medium    read-guard    blocks RE-READING a byte-identical file (R3)
  medium    bigread-guard blocks reading a huge/generated file whole (lockfiles, minified, >200KB)
  medium    toolq-guard   denies wasteful shell (grep -r, sed -n range, python -c json) -> grepq/jsonq/peek
  medium    concise       output-style that trims prose (R4; opt-in via /output-style)
  dangerous img-redirect  auto-downscale of images (R1: the biggest saving, risk of
                          losing fine detail) -> that is why it is the only 'dangerous'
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
BIN_SRC = os.path.join(REPO, "bin")
HOME = os.path.expanduser("~")
CLAUDE = os.path.join(HOME, ".claude")
BIN_DST = os.path.join(CLAUDE, "bin")  # las CLIs se COPIAN aqui (ruta estable en cualquier maquina)
SETTINGS = os.path.join(CLAUDE, "settings.json")
STYLES_DIR = os.path.join(CLAUDE, "output-styles")
STYLE_DST = os.path.join(STYLES_DIR, "concise.md")
MANIFEST = os.path.join(CLAUDE, "goldentokens-install.json")
HOOKS_DST = os.path.join(CLAUDE, "goldentokens", "hooks")
HOOK_EVENTS = ("PreToolUse", "PostToolUse", "UserPromptSubmit")
BACKUP = os.path.join(CLAUDE, "settings.json.gt-backup")
SKILL_SRC = os.path.join(REPO, "skills", "goldentokens", "SKILL.md")
SKILL_DIR = os.path.join(CLAUDE, "skills", "goldentokens")
SKILL_DST = os.path.join(SKILL_DIR, "SKILL.md")
CLAUDE_MD = os.path.join(CLAUDE, "CLAUDE.md")
MD_BEGIN = "<!-- goldentokens:begin (managed by the goldentokens installer) -->"
MD_END = "<!-- goldentokens:end -->"
TAG = "goldentokens"

TIER_LEVEL = {"safe": 1, "medium": 2, "dangerous": 3}

# Nivel de cada CLI copiada a ~/.claude/bin (default 'safe'). El copiado respeta el tier
# instalado: una CLI solo se copia si su nivel <= el elegido. Todas las actuales son safe
# (solo LEEN, o escriben unicamente en .goldentokens/); sube una aqui si algun dia es mas
# arriesgada. bigread-guard NO va aqui: es un HOOK (auto-interviene) y vive en COMPONENTS.
CLI_TIER = {
    "grepq": "safe", "csvq": "safe", "nbstrip": "safe", "repomap": "safe",
    "pdftext": "safe", "handoff": "safe", "runq": "safe",
}


def cli_tier(fn):
    return CLI_TIER.get(os.path.splitext(fn)[0], "safe")

# name, tier, kind, (event, matcher, file) para hooks
COMPONENTS = [
    {"name": "capability-guard", "tier": "safe", "kind": "hook",
     "event": "PreToolUse", "matcher": "Bash|PowerShell", "file": "capability_guard.py",
     "desc": "lock: denies operations above the installed level (real ceiling)"},
    {"name": "output-cap",   "tier": "safe",      "kind": "hook",
     "event": "PostToolUse", "matcher": "*",               "file": "output_cap.py",
     "desc": "after a huge Bash/PowerShell output, hints (max 3) to use runq; cuts nothing — 0 degradation"},
    {"name": "shell-guard",  "tier": "safe",      "kind": "hook",
     "event": "PreToolUse",  "matcher": "Bash|PowerShell", "file": "shell_guard.py",
     "desc": "denies Windows shell footguns (high confidence, with the fix)"},
    {"name": "read-guard",   "tier": "medium",    "kind": "hook",
     "event": "PreToolUse",  "matcher": "Read",            "file": "read_guard.py",
     "desc": "blocks re-reading a byte-identical file only when it is still in context (same agent, no compaction since, recent) AND the deny pays for its round-trip (R3)"},
    {"name": "bigread-guard", "tier": "medium",   "kind": "hook",
     "event": "PreToolUse",  "matcher": "Read",            "file": "bigread_guard.py",
     "desc": "blocks reading huge/generated TEXT files whole when the deny pays for its round-trip; never images; suggests peek/jsonq"},
    {"name": "toolq-guard",  "tier": "medium",    "kind": "hook",
     "event": "PreToolUse",  "matcher": "Bash|PowerShell", "file": "toolq_guard.py",
     "desc": "denies only a measured huge `cat` that pays for the deny; grep -r / sed -n / python -c json run normally with a one-line hint (max 3) to grepq/jsonq/peek"},
    {"name": "ctxwatch",     "tier": "safe",      "kind": "hook",
     "event": "UserPromptSubmit", "matcher": "*",           "file": "ctxwatch.py",
     "desc": "tells the USER (not the model) when the context grows past 300/500/700/900k tokens; informational only"},
    {"name": "concise",      "tier": "medium",    "kind": "style",
     "desc": "output-style that trims prose (R4; opt-in via /output-style)"},
    {"name": "img-redirect", "tier": "dangerous", "kind": "hook",
     "event": "PreToolUse",  "matcher": "Read",            "file": "img_redirect.py",
     "desc": "auto-downscale of images (R1: biggest saving, fine-detail risk)"},
]



def short(p):
    # 8.3 short path (no spaces) + FORWARD slashes: works both in bash (which eats
    # backslashes) and cmd. Backslash paths break under bash -> "command not found".
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, 1024)
    val = buf.value if n else str(p)
    return val.replace("\\", "/")


def is_ours(cmd):
    c = str(cmd).replace("\\", "/").lower()
    return (TAG in c or short(HOOKS_DIR).lower() in c
            or HOOKS_DIR.replace("\\", "/").lower() in c
            or short(HOOKS_DST).lower() in c or HOOKS_DST.replace("\\", "/").lower() in c
            or _is_gt_hook_path(cmd))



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
        print(f"  [!] Missing (only `img` needs them): {', '.join(missing)} "
              f"-> pip install {' '.join(missing)}")
    else:
        print("  [ok] Dependencies present (Pillow, numpy).")


def _has(m):
    try:
        __import__(m); return True
    except Exception:
        return False


def clear_ours(settings):
    """Removes goldentokens hooks from settings and deletes the output-style."""
    clear_hooks(settings)
    if os.path.isfile(STYLE_DST):
        os.remove(STYLE_DST)
    if os.path.isfile(SKILL_DST):
        os.remove(SKILL_DST)
        try:
            os.rmdir(SKILL_DIR)
        except OSError:
            pass
    # quitar las CLIs copiadas a ~/.claude/bin (nuestros .py, sus shims .cmd y _savings),
    # sacar del PATH y borrar el dir si queda vacio
    if os.path.isdir(BIN_DST):
        stems = {fn[:-3] for fn in os.listdir(BIN_SRC) if fn.endswith(".py")} | {"_savings"}
        for fn in os.listdir(BIN_DST):
            stem, ext = os.path.splitext(fn)
            if stem in stems and ext in (".py", ".cmd"):
                try:
                    os.remove(os.path.join(BIN_DST, fn))
                except OSError:
                    pass
        pyc = os.path.join(BIN_DST, "__pycache__")
        if os.path.isdir(pyc):
            shutil.rmtree(pyc, ignore_errors=True)
        try:
            os.rmdir(BIN_DST)  # solo si quedo vacio
        except OSError:
            pass
    remove_from_path()
    strip_claude_md()


def install_clis(tier):
    """Copia a ~/.claude/bin las CLIs cuyo nivel <= `tier` (ruta ESTABLE en cualquier
    maquina, sobrevive si borras el clon). Incluye _savings.py para que runq registre
    ahorro como hermano, y genera un shim `<tool>.cmd` por herramienta para llamarla por
    su nombre en cmd Y PowerShell (con la carpeta en el PATH). Devuelve (copiadas, omitidas)."""
    os.makedirs(BIN_DST, exist_ok=True)
    lvl = TIER_LEVEL[tier]
    copied, skipped = [], []
    for fn in os.listdir(BIN_SRC):
        if not fn.endswith(".py") or fn == "__init__.py":
            continue
        if TIER_LEVEL[cli_tier(fn)] > lvl:   # CLI por encima del nivel elegido -> no se instala
            skipped.append(fn[:-3])
            continue
        shutil.copy2(os.path.join(BIN_SRC, fn), os.path.join(BIN_DST, fn))
        # shim .cmd: %~dp0 = la propia carpeta del shim -> funciona sin depender del cwd,
        # y cmd/PowerShell lo resuelven por PATH (via PATHEXT). Bash usa `python <ruta>`.
        with open(os.path.join(BIN_DST, fn[:-3] + ".cmd"), "w", encoding="ascii") as f:
            f.write(f'@python "%~dp0{fn}" %*\r\n')
        copied.append(fn[:-3])
    # runq/otros loguean ahorro via _savings (vive en hooks/); copiar como hermano
    sav = os.path.join(HOOKS_DIR, "_savings.py")
    if os.path.isfile(sav):
        shutil.copy2(sav, os.path.join(BIN_DST, "_savings.py"))
    return copied, skipped


def _broadcast_env():
    """Avisa a las shells nuevas de que el entorno cambio (WM_SETTINGCHANGE)."""
    try:
        HWND_BROADCAST, WM_SETTINGCHANGE = 0xFFFF, 0x1A
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment", 0x0002, 5000, None)
    except Exception:
        pass


def _user_path():
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ) as k:
        try:
            val, typ = winreg.QueryValueEx(k, "Path")
        except FileNotFoundError:
            return "", winreg.REG_EXPAND_SZ
        return val, typ


def _set_user_path(val, typ):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_WRITE) as k:
        winreg.SetValueEx(k, "Path", 0, typ, val)
    _broadcast_env()


def ensure_on_path():
    """Anade BIN_DST al PATH de USUARIO (no el del sistema) si no esta ya. Idempotente.
    Asi `img`, `csvq`, etc. se llaman por su nombre en cmd Y PowerShell (ventana nueva)."""
    if os.environ.get("GOLDENTOKENS_NO_PATH") == "1":
        return False
    try:
        cur, typ = _user_path()
    except Exception:
        return False  # sin registro accesible: los .cmd siguen valiendo por ruta completa
    parts = [p for p in cur.split(";") if p]
    if any(os.path.normcase(os.path.normpath(p)) == os.path.normcase(BIN_DST) for p in parts):
        return False  # ya estaba
    new = (cur + ";" if cur and not cur.endswith(";") else cur) + BIN_DST
    try:
        _set_user_path(new, typ or 1)
        return True
    except Exception:
        return False


def remove_from_path():
    """Quita BIN_DST del PATH de usuario (para --uninstall)."""
    if os.environ.get("GOLDENTOKENS_NO_PATH") == "1":
        return
    try:
        cur, typ = _user_path()
    except Exception:
        return
    parts = [p for p in cur.split(";") if p]
    kept = [p for p in parts if os.path.normcase(os.path.normpath(p)) != os.path.normcase(BIN_DST)]
    if len(kept) != len(parts):
        try:
            _set_user_path(";".join(kept), typ or 1)
        except Exception:
            pass


def install_skill(tier):
    """Copies the skill stamping the active level + the real bin path (so the AI
    never has to hunt for the CLIs — that hunt cost ~5 wasted tool calls)."""
    os.makedirs(SKILL_DIR, exist_ok=True)
    bin_fwd = BIN_DST.replace("\\", "/")
    with open(SKILL_SRC, encoding="utf-8") as f:
        body = f.read().replace("{{TIER}}", tier).replace("{{BIN}}", bin_fwd)
    with open(SKILL_DST, "w", encoding="utf-8") as f:
        f.write(body)
    return SKILL_DST


def strip_claude_md():
    """Removes the goldentokens block from CLAUDE.md (if present)."""
    if not os.path.isfile(CLAUDE_MD):
        return
    with open(CLAUDE_MD, encoding="utf-8-sig") as f:
        text = f.read()
    if MD_BEGIN not in text:
        return
    pre, _, rest = text.partition(MD_BEGIN)
    _, _, post = rest.partition(MD_END)
    new = (pre.rstrip("\n") + "\n" + post.lstrip("\n")).strip("\n") + "\n"
    with open(CLAUDE_MD, "w", encoding="utf-8") as f:
        f.write(new)


def write_claude_md(tier):
    """Registers goldentokens in CLAUDE.md so the AI knows to use the CLIs.

    Idempotent: strips any prior block first, then appends the level-stamped one.
    """
    strip_claude_md()
    bin_fwd = BIN_DST.replace("\\", "/")
    block = (
        f"{MD_BEGIN}\n"
        f"# goldentokens (token-saving tools) — installed level: {tier}\n"
        "- **goldentokens** (`~/.claude/skills/goldentokens/SKILL.md`) — spend fewer\n"
        "  tokens on images, JSON, logs, code and git. Use these CLIs INSTEAD of dumping\n"
        "  whole files/images into context or writing throwaway scripts. Trigger: `/goldentokens`\n"
        "When a task would read an image, or a large JSON/log/file, or query git/an API,\n"
        "prefer the goldentokens CLIs (img, jsonq, runq, peek, repomap, pdftext, ...) over a\n"
        "raw Read/Bash dump OR a throwaway `python -c \"import json...\"` (inspecting/aggregating\n"
        "a JSON with a one-off script is the anti-pattern; use `jsonq ... --group`).\n"
        f"The CLIs live in `{bin_fwd}` — call one with\n"
        f'`python \"{bin_fwd}/<tool>.py\" ...` (that path is stable; don\'t hunt elsewhere).\n'
        f"The installed level '{tier}' is the capability ceiling — do not attempt operations\n"
        "above it (the capability-guard hook denies them anyway).\n"
        f"{MD_END}\n"
    )
    existing = ""
    if os.path.isfile(CLAUDE_MD):
        with open(CLAUDE_MD, encoding="utf-8-sig") as f:
            existing = f.read()
    os.makedirs(CLAUDE, exist_ok=True)
    sep = "" if not existing or existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")
    with open(CLAUDE_MD, "w", encoding="utf-8") as f:
        f.write(existing + sep + block)
    return CLAUDE_MD


def do_install(tier, hooks_only=False):
    lvl = TIER_LEVEL[tier]
    print(f"== goldentoken: installing level '{tier}'{' (hooks only)' if hooks_only else ''} ==")
    print(f"  repo: {REPO}")
    check_deps()

    settings, existed = load_settings()
    if existed and not os.path.isfile(BACKUP):
        shutil.copy2(SETTINGS, BACKUP)
        print(f"  [ok] backup -> {BACKUP}")
    if existed and hooks_only:   # una copia fechada por cada actualizacion de hooks
        import time
        stamp = os.path.join(CLAUDE, "settings.json.pre-hooks-update-" + time.strftime("%Y%m%d-%H%M%S"))
        shutil.copy2(SETTINGS, stamp)
        print(f"  [ok] backup -> {stamp}")

    if hooks_only:
        clear_hooks(settings)      # solo las entradas de hooks: NADA mas en disco
    else:
        clear_ours(settings)       # reconfigurable: start clean
    hooks_cfg = settings.setdefault("hooks", {})
    py = short(sys.executable)

    n_hooks = install_hook_files()
    print(f"  [ok] {n_hooks} hook files -> {HOOKS_DST} (live hooks run from this stable copy)")
    on, off = [], []
    added = []
    groups = {}
    for c in COMPONENTS:
        active = TIER_LEVEL[c["tier"]] <= lvl
        (on if active else off).append(c)
        if not active:
            continue
        if c["kind"] == "hook":
            path = short(os.path.join(HOOKS_DST, c["file"]))
            if " " in path:
                print(f"  [!] WARNING: short path of {c['file']} has spaces; is 8.3 disabled?")
            cmd = f"{py} {path}"
            ev_list = hooks_cfg.setdefault(c["event"], [])
            key = (c["event"], c["matcher"])
            if key not in groups:
                grp = {"matcher": c["matcher"], "hooks": []}
                ev_list.append(grp)
                groups[key] = grp
            groups[key]["hooks"].append({"type": "command", "command": cmd})
            added.append({"event": c["event"], "matcher": c["matcher"], "command": cmd})
        elif c["kind"] == "style" and not hooks_only:
            os.makedirs(STYLES_DIR, exist_ok=True)
            shutil.copy2(os.path.join(REPO, "config", "output-style-concise.md"), STYLE_DST)

    if not settings.get("hooks"):
        settings.pop("hooks", None)
    save_settings(settings)

    if hooks_only:
        # solo hooks: NO se tocan CLIs, skill, CLAUDE.md ni PATH (pueden ser mas nuevos que este repo)
        try:
            man = json.load(open(MANIFEST, encoding="utf-8"))
        except Exception:
            man = {"version": 3, "repo": REPO, "tier": tier}
        man["tier"] = tier
        man["hooks_added"] = added
        json.dump(man, open(MANIFEST, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
        print(f"\n  ACTIVE hooks ({tier}):")
        for c in on:
            if c["kind"] == "hook":
                print(f"    [x] {c['name']:<13} {c['tier']:<9} — {c['desc']}")
        print("  CLIs, skill, CLAUDE.md and PATH untouched. Restart Claude Code to load the new hooks.")
        return 0

    cli_on, cli_off = install_clis(tier)  # copia solo las CLIs de nivel <= tier
    path_added = ensure_on_path()  # bare-name en cmd Y PowerShell (via .cmd + PATH de usuario)
    skill_dst = install_skill(tier)  # the skill installs at every level (teaches + marks the ceiling)
    claude_md = write_claude_md(tier)  # register in CLAUDE.md so the AI reaches for the CLIs

    json.dump({"version": 3, "repo": REPO, "tier": tier, "hooks_added": added,
               "output_style": STYLE_DST if any(c["kind"] == "style" for c in on) else None,
               "skill": skill_dst, "claude_md": claude_md, "bin_dir": BIN_DST,
               "clis": cli_on, "clis_skipped": cli_off,
               "settings_backup": BACKUP if os.path.isfile(BACKUP) else None},
              open(MANIFEST, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    print(f"\n  ACTIVE ({tier}):")
    for c in on:
        print(f"    [x] {c['name']:<13} {c['tier']:<9} — {c['desc']}")
    if off:
        print("  not active (higher level):")
        for c in off:
            print(f"    [ ] {c['name']:<13} {c['tier']:<9} — {c['desc']}")
    if any(c["kind"] == "style" for c in on):
        print("\n  output-style 'concise' installed but opt-in: /output-style concise")
    # CLIs destacadas por nivel (las clasificadas; el resto de bin/*.py son safe por defecto)
    featured = sorted(CLI_TIER.items(), key=lambda kv: (TIER_LEVEL[kv[1]], kv[0]))
    print(f"\n  CLI tools ({len(cli_on)} copied to {BIN_DST}, callable by name):")
    for name, t in featured:
        mark = "[x]" if name in cli_on else "[ ]"
        print(f"    {mark} {name:<13} {t}")
    if cli_off:
        print(f"    (skipped, above '{tier}': {', '.join(cli_off)})")
    if path_added:
        print("  [ok] added to your user PATH -> open a NEW terminal to call them by name")
    print("  [ok] skill installed + registered in CLAUDE.md (bin path + level stamped).")
    print("  Restart Claude Code to load the hooks.  Uninstall: goldentoken --uninstall")
    return 0



def do_uninstall():
    print("== goldentoken: uninstalling ==")
    if os.path.isfile(SETTINGS):
        settings, _ = load_settings()
        before = 0
        for ev in HOOK_EVENTS:
            before += sum(len(g.get("hooks", [])) for g in settings.get("hooks", {}).get(ev, [])
                          if isinstance(g, dict))
        clear_ours(settings)
        after = 0
        for ev in HOOK_EVENTS:
            after += sum(len(g.get("hooks", [])) for g in settings.get("hooks", {}).get(ev, [])
                         if isinstance(g, dict))
        save_settings(settings)
        print(f"  [ok] {before - after} hooks removed; CLIs + output-style + skill deleted.")
    else:
        clear_ours({})
    strip_claude_md()
    print("  [ok] CLAUDE.md block removed.")
    from pathlib import Path
    stable = Path(HOOKS_DST).resolve()
    generated = [(stable, [p.name for p in Path(HOOKS_DIR).glob("*.py")]),
                 (stable.parent / "bin", ["img.py", "_gtpaths.py"])]
    for folder, names in generated:
        for name in names:
            target = folder / name
            if target.is_file() and target.resolve().parent == folder.resolve():
                target.unlink()
    if os.path.isfile(MANIFEST):
        os.remove(MANIFEST)
        print("  [ok] manifest deleted.")
    print("  (backup settings.json.gt-backup kept.)  Restart Claude Code.")
    return 0


def interactive_select():
    """Level selection menu. ESC or non-interactive environment -> 'safe' by default."""
    opts = [
        ("safe", "warnings + shell-guard only. Blocks all ship. Zero automatic changes."),
        ("medium", "+ read-guard + concise style. Allows local ship commit; blocks push."),
        ("dangerous", "+ img-redirect (auto-downscale, 88% of savings). Allows ship push."),
    ]
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return "safe"
    try:
        import msvcrt
        idx = 1  # highlight 'medium' by default
        print("\n  Choose the goldentokens level (arrows, Enter; ESC = safe):\n")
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
            print("\n  Level: 1) safe  2) medium  3) dangerous  [Enter=safe]")
            c = input("  > ").strip()
            return {"1": "safe", "2": "medium", "3": "dangerous"}.get(c, "safe")
        except Exception:
            return "safe"


def do_stats():
    log = os.path.join(CLAUDE, "goldentokens-savings.jsonl")
    if not os.path.isfile(log):
        print("goldentoken --stats: no savings record yet "
              "(generated when the hooks act: img-redirect, read-guard).")
        return 0
    by, total, n = {}, 0, 0           # eventos legacy (sin coste del deny)
    by_net, tot_net, n_net, tot_net_units = {}, 0, 0, 0   # eventos con economia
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
                if "net" in d:
                    by_net[tool] = by_net.get(tool, 0) + s
                    tot_net += s
                    n_net += 1
                    tot_net_units += int(d.get("net") or 0)
                else:
                    by[tool] = by.get(tool, 0) + s
                    total += s
                    n += 1
    except Exception as e:
        print(f"goldentoken --stats: could not read the record: {e}", file=sys.stderr)
        return 1
    print("== goldentokens - estimated cumulative savings ==")
    if n_net:
        print(f"  with cost-aware guards: {n_net} events, ~{tot_net:,} tok avoided, "
              f"NET {tot_net_units:+,} cost units after the denied round-trip")
        for tool, s in sorted(by_net.items(), key=lambda x: -x[1]):
            print(f"    {tool:<14} ~{s:,} tok")
    print(f"  legacy events (before cost-aware guards): {n}")
    for tool, s in sorted(by.items(), key=lambda x: -x[1]):
        print(f"    {tool:<14} ~{s:,} tok")
    print(f"  legacy total (UPPER BOUND, not net): ~{total:,} tokens")
    print("  legacy caveats: a denial wastes a whole round-trip (~25-45k cost units at a typical")
    print("  context) and image reads cost <=1600 tok whatever their bytes, so legacy bigread")
    print("  figures overstate. For the audited picture run: python tests/analyze_history.py")
    return 0



def _long(p):
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetLongPathNameW(str(p), buf, 1024)
    return buf.value if n else str(p)


def _is_gt_hook_path(cmd):
    """Reconoce un hook nuestro aunque el comando use rutas 8.3 (GOLDEN~1/hooks/SHELL_~1.PY) o
    venga de OTRA copia del repo (worktree, clon antiguo): expande a ruta larga y compara el
    nombre del fichero con los hooks conocidos."""
    toks = str(cmd).replace("\\", "/").split()
    if not toks:
        return False
    lp = _long(toks[-1]).replace("\\", "/").lower()
    hook_files = {c["file"] for c in COMPONENTS if c["kind"] == "hook"}
    return os.path.basename(lp) in hook_files and "goldentoken" in lp


def clear_hooks(settings):
    """Removes ONLY goldentokens hook entries from settings (nothing else on disk)."""
    hooks_cfg = settings.get("hooks", {})
    for ev in HOOK_EVENTS:
        if ev in hooks_cfg and isinstance(hooks_cfg[ev], list):
            hooks_cfg[ev] = strip_ours(hooks_cfg[ev])
            if not hooks_cfg[ev]:
                del hooks_cfg[ev]
    if "hooks" in settings and not settings["hooks"]:
        settings.pop("hooks", None)


def install_hook_files():
    """Copia hooks/*.py a ~/.claude/goldentokens/hooks (todos, sea cual sea el nivel: el nivel
    solo decide cuales se CABLEAN en settings.json). Devuelve cuantos ficheros copio."""
    os.makedirs(HOOKS_DST, exist_ok=True)
    n = 0
    for fn in os.listdir(HOOKS_DIR):
        if fn.endswith(".py"):
            shutil.copy2(os.path.join(HOOKS_DIR, fn), os.path.join(HOOKS_DST, fn))
            n += 1
    # img_redirect resolves ../bin/img.py; keep these private dependencies
    # beside the stable hooks without replacing the user's installed CLIs.
    private_bin = os.path.join(os.path.dirname(HOOKS_DST), "bin")
    os.makedirs(private_bin, exist_ok=True)
    for name in ("img.py", "_gtpaths.py"):
        shutil.copy2(os.path.join(BIN_SRC, name), os.path.join(private_bin, name))
    return n


def installed_tier():
    try:
        return json.load(open(MANIFEST, encoding="utf-8")).get("tier") or "medium"
    except Exception:
        return "medium"



def main(argv=None):
    ap = argparse.ArgumentParser(prog="goldentoken", add_help=True,
                                 description="Gestiona todas las instalaciones goldentokens detectadas (Claude y Codex).")
    g = ap.add_mutually_exclusive_group(required=False)
    g.add_argument("-s", "--safe", action="store_const", dest="tier", const="safe",
                   help="low-risk hooks only")
    g.add_argument("-m", "--medium", action="store_const", dest="tier", const="medium",
                   help="up to MEDIUM risk (includes -s)")
    g.add_argument("-d", "--dangerous", action="store_const", dest="tier", const="dangerous",
                   help="everything, incl. HIGH risk (includes -m)")
    g.add_argument("--uninstall", action="store_true", help="desinstala todas las instalaciones detectadas")
    g.add_argument("--stats", "-sts", action="store_true", dest="stats",
                   help="estadísticas de todas las instalaciones, con desglose por agente")
    g.add_argument("--list", action="store_true", help="lista instalaciones y niveles")
    ap.add_argument("--agent", choices=["all", "claude", "codex"], default="all",
                    help="destino; por defecto todos los instalados")
    ap.add_argument("--hooks-only", action="store_true", help="actualiza solo hooks, conservando nivel, CLIs, skills, instrucciones y PATH")
    args = ap.parse_args(argv)
    if args.hooks_only and (args.stats or args.list or args.uninstall):
        ap.error("--hooks-only no se combina con --stats, --list ni --uninstall")
    from adapters.manager import manage
    try:
        return manage(args, sys.modules[__name__])
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"goldentoken: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
