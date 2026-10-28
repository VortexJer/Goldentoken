#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regresion del instalador, en un HOME de pruebas (nunca toca el ~/.claude real).

Cubre el fallo que ya ocurrio una vez: `--hooks-only` ejecutaba la limpieza COMPLETA y
borraba CLIs, skill y bloque de CLAUDE.md de la instalacion viva. Aqui se exige que
`--hooks-only` toque SOLO los hooks y deje todo lo demas byte a byte igual."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SB = tempfile.mkdtemp(prefix="gt_inst_")
CL = os.path.join(SB, ".claude")
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond)))
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else "   -> " + str(detail)[:300]))


def sha(p):
    return hashlib.sha1(open(p, "rb").read()).hexdigest()


def w(rel, text):
    p = os.path.join(CL, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8", newline="").write(text)
    return p


md = ("# mi CLAUDE.md\n<!-- goldentokens:begin (managed by the goldentokens installer) -->\n"
      "bloque gt\n<!-- goldentokens:end -->\n# otro\n")
claude_md = w("CLAUDE.md", md)
skill = w("skills/goldentokens/SKILL.md", "skill viva\n")
style = w("output-styles/concise.md", "estilo\n")
clis = {n: w("bin/" + n, "cli " + n + "\n") for n in ("jsonq.py", "jsonq.cmd", "runq.py", "_savings.py", "decide.py")}
foreign = "python -m pc_control.hook"
old_hook = "C:/Python/python.exe C:/Users/x/Desktop/goldentokens/hooks/shell_guard.py"
w("settings.json", json.dumps({"hooks": {
    "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": old_hook},
                                                {"type": "command", "command": foreign}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "node stop.mjs"}]}]}}))
w("goldentokens-install.json", json.dumps({"version": 3, "tier": "medium", "hooks_added": []}))

before = {p: sha(p) for p in [claude_md, skill, style] + list(clis.values())}
env = dict(os.environ, USERPROFILE=SB, HOME=SB, HOMEDRIVE=os.path.splitdrive(SB)[0], HOMEPATH=SB[2:])
env.update(CLAUDE_CONFIG_DIR=CL, CODEX_HOME=os.path.join(SB, ".codex"),
           GOLDENTOKENS_HOME=os.path.join(SB, ".goldentokens"),
           GOLDENTOKENS_REGISTRY=os.path.join(SB, "registry.json"), GOLDENTOKENS_NO_PATH="1")
r = subprocess.run([sys.executable, os.path.join(ROOT, "goldentoken.py"), "--hooks-only"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
check("--hooks-only termina bien", r.returncode == 0, r.stdout[-300:] + r.stderr[-300:])
after = {p: (sha(p) if os.path.isfile(p) else None) for p in before}
check("--hooks-only NO toca CLAUDE.md, skill, output-style ni ninguna CLI",
      after == before, [os.path.basename(p) for p in before if before[p] != after[p]])
check("el bloque goldentokens sigue en CLAUDE.md", "goldentokens:begin" in open(claude_md, encoding="utf-8").read())

s = json.load(open(os.path.join(CL, "settings.json"), encoding="utf-8"))
cmds = [h["command"] for ev in s["hooks"].values() for g in ev for h in g["hooks"]]
check("hooks ajenos intactos (PC-Control y Stop)", foreign in cmds and "node stop.mjs" in cmds, cmds)
check("la entrada vieja de goldentokens (otra copia del repo) se sustituyo", old_hook not in cmds, cmds)
ours = [c for c in cmds if c not in (foreign, "node stop.mjs")]
check("7 hooks de nivel medium cableados a la copia estable (ruta corta 8.3 de .claude/goldentokens/hooks)",
      len(ours) == 7 and all("/hooks/" in c.replace("\\", "/").lower() and c.lower().endswith(".py") for c in ours), ours)
check("la copia estable existe", os.path.isfile(os.path.join(CL, "goldentokens", "hooks", "toolq_guard.py")))
check("dependencias privadas de imagen disponibles sin tocar los CLIs públicos",
      all(os.path.isfile(os.path.join(CL, "goldentokens", "bin", name)) for name in ("img.py", "_gtpaths.py")))
from PIL import Image
image = os.path.join(SB, "private-image.png")
Image.new("RGB", (1600, 1200), "orange").save(image)
private = subprocess.run([sys.executable, os.path.join(CL, "goldentokens", "hooks", "img_redirect.py")],
                         input=json.dumps({"tool_name": "Read", "tool_input": {"file_path": image}}),
                         capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
check("img-redirect funciona desde la copia estable sin depender del checkout",
      private.returncode == 0 and '"deny"' in private.stdout and "img-redirect" in private.stdout,
      private.stdout + private.stderr)
check("hay copia de seguridad fechada de settings.json",
      any(n.startswith("settings.json.pre-hooks-update-") for n in os.listdir(CL)))
check("el manifiesto conserva el nivel", json.load(open(os.path.join(CL, "goldentokens-install.json")))["tier"] == "medium")

r2 = subprocess.run([sys.executable, os.path.join(ROOT, "goldentoken.py"), "--hooks-only"],
                    capture_output=True, text=True, env=env)
s2 = json.load(open(os.path.join(CL, "settings.json"), encoding="utf-8"))
cmds2 = [h["command"] for ev in s2["hooks"].values() for g in ev for h in g["hooks"]]
check("repetir --hooks-only no duplica hooks", sorted(cmds2) == sorted(cmds), (len(cmds), len(cmds2)))

ok = sum(1 for _, c in RESULTS if c)
print("=" * 60)
print("%d/%d PASS" % (ok, len(RESULTS)))
if ok == len(RESULTS):
    print("INSTALLER CHECKS PASSED")
    sys.exit(0)
print("FALLOS:")
for n, c in RESULTS:
    if not c:
        print("  -", n)
sys.exit(1)
