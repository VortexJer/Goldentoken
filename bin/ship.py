#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ship - git add/commit/push (y sus contrarios) en un comando, con salvaguardas.

Sustituye el ritual git repetido, PERO respeta la regla "commit/push solo cuando
se pida": TODO es dry-run por defecto; sin --yes no toca nada. Diseñado para NO
poder filtrar basura ni empujar a la rama equivocada por accidente.

Subcomandos y sus contrarios:
  commit    add (tracked + rutas dadas) + commit LOCAL   <->  uncommit  (reset --soft HEAD~1)
  push      add + commit + push                          <->  unpush    (git revert + push, sin reescribir)
  status    enseña qué haría commit/push (nunca actúa)

Salvaguardas:
  - dry-run por defecto; hace falta --yes para ejecutar de verdad.
  - se NIEGA en la rama por defecto (main/master); usa --new-branch NOMBRE para crear una.
  - nunca `git add -A` ciego: por defecto solo modificados YA rastreados (add -u) + rutas dadas.
    Los ficheros no rastreados (untracked) se avisan, NO se añaden salvo que los listes.
  - aborta si algo staged parece secreto/binario grande (.env, *.key, id_rsa, >5MB) salvo --allow-risky.
  - el mensaje de commit lleva el pie de co-autoría.
"""
import argparse
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

FOOTER = "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
RISKY_NAME = re.compile(r"(^|/)(\.env(\.|$)|.*\.(key|pem)$|id_rsa|id_ed25519|.*\.p12$|.*\.pfx$)", re.I)
BIN_EXT = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".zip", ".exe", ".dll", ".so", ".mp4", ".mov"}
MAX_BYTES = 5 * 1024 * 1024
DEFAULT_BRANCHES = {"main", "master"}


def git(args, cwd=None, check=False):
    r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "git error").strip())
    return r


def in_repo(cwd):
    return git(["rev-parse", "--is-inside-work-tree"], cwd).returncode == 0


def current_branch(cwd):
    return git(["rev-parse", "--abbrev-ref", "HEAD"], cwd).stdout.strip()


def has_upstream(cwd):
    return git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], cwd).returncode == 0


def staged_files(cwd):
    r = git(["diff", "--cached", "--name-only"], cwd)
    return [l for l in r.stdout.splitlines() if l.strip()]


def modified_tracked(cwd):
    r = git(["diff", "--name-only"], cwd)
    return [l for l in r.stdout.splitlines() if l.strip()]


def untracked(cwd):
    r = git(["ls-files", "--others", "--exclude-standard"], cwd)
    return [l for l in r.stdout.splitlines() if l.strip()]


def risky(cwd, files):
    out = []
    for f in files:
        if RISKY_NAME.search(f) or os.path.splitext(f)[1].lower() in BIN_EXT:
            out.append(f)
            continue
        p = os.path.join(cwd or ".", f)
        try:
            if os.path.isfile(p) and os.path.getsize(p) > MAX_BYTES:
                out.append(f)
        except OSError:
            pass
    return out


def say(dry, msg):
    print(("[dry-run] " if dry else "") + msg)


# ----------------------------------------------------------------- commit / push
def do_commit(a, cwd, push=False):
    dry = not a.yes
    if not in_repo(cwd):
        print("ship: no estás dentro de un repo git.", file=sys.stderr); return 2
    if not a.message:
        print("ship: falta -m MENSAJE para el commit.", file=sys.stderr); return 2

    # validar destino de rama SIN crearla todavía (para no dejar rama si luego abortamos)
    branch = current_branch(cwd)
    if a.new_branch:
        if git(["rev-parse", "--verify", a.new_branch], cwd).returncode == 0:
            print(f"ship: la rama '{a.new_branch}' ya existe.", file=sys.stderr); return 2
        branch = a.new_branch
    elif branch in DEFAULT_BRANCHES:
        print(f"ship: estás en '{branch}' (rama por defecto). Crea una rama primero: "
              f"--new-branch NOMBRE. (No commiteo directo a {branch}.)", file=sys.stderr)
        return 2

    # decidir qué añadir
    to_add = list(a.paths)
    plan = "add rutas dadas: " + (", ".join(to_add) if to_add else "(ninguna)")
    if not to_add:
        plan = f"add -u (modificados rastreados: {len(modified_tracked(cwd))})"
    ut = untracked(cwd)
    if ut and not a.paths:
        print(f"  aviso: {len(ut)} fichero(s) sin rastrear NO se añadirán "
              f"(lístalos explícitamente si los quieres): {', '.join(ut[:5])}"
              + (" …" if len(ut) > 5 else ""))

    # comprobar candidatos y ABORTAR por sospechosos ANTES de crear rama / tocar el índice
    cand = to_add if to_add else modified_tracked(cwd)
    if not cand:
        print("ship: no hay nada que commitear.", file=sys.stderr); return 1
    bad = risky(cwd, cand)
    if bad and not a.allow_risky:
        print(f"ship: ABORTO — ficheros sospechosos (secreto/binario/grande): {', '.join(bad)}\n"
              f"       revisa; si de verdad quieres incluirlos usa --allow-risky.", file=sys.stderr)
        return 3

    # ya es seguro: crear rama si toca, luego add
    if a.new_branch:
        say(dry, f"crear y cambiar a rama '{a.new_branch}'")
        if not dry:
            git(["checkout", "-b", a.new_branch], cwd, check=True)
    say(dry, plan)
    if not dry:
        git(["add", "--"] + to_add if to_add else ["add", "-u"], cwd, check=True)
        cand = staged_files(cwd) or cand

    msg = a.message if FOOTER in a.message else f"{a.message}\n\n{FOOTER}"
    say(dry, f"commit en '{branch}' con {len(cand)} fichero(s): \"{a.message}\"")
    if not dry:
        r = git(["commit", "-m", msg], cwd)
        if r.returncode != 0:
            print("ship: commit falló:\n" + (r.stderr or r.stdout), file=sys.stderr); return 1
        print("  " + git(["rev-parse", "--short", "HEAD"], cwd).stdout.strip() + " commiteado.")

    if push:
        up = has_upstream(cwd)
        say(dry, f"push a origin/{branch}" + ("" if up else " (--set-upstream, primera vez)"))
        if not dry:
            args = ["push"] + ([] if up else ["--set-upstream", "origin", branch])
            r = git(args, cwd)
            if r.returncode != 0:
                print("ship: push falló:\n" + (r.stderr or r.stdout), file=sys.stderr); return 1
            print("  push OK.")
    if dry:
        print("\n(esto es un dry-run; añade --yes para ejecutar de verdad.)")
    return 0


# ----------------------------------------------------------------- uncommit / unpush
def do_uncommit(a, cwd):
    dry = not a.yes
    if not in_repo(cwd):
        print("ship: no estás dentro de un repo git.", file=sys.stderr); return 2
    if git(["rev-parse", "HEAD~1"], cwd).returncode != 0:
        print("ship: no hay commit anterior al que volver.", file=sys.stderr); return 2
    head = git(["log", "-1", "--pretty=%h %s"], cwd).stdout.strip()
    if has_upstream(cwd):
        ahead = git(["rev-list", "--count", "@{u}..HEAD"], cwd).stdout.strip()
        if ahead == "0":
            print("  aviso: el último commit YA está empujado. `uncommit` lo quita solo en LOCAL; "
                  "para deshacer lo empujado usa `unpush`.")
    say(dry, f"deshacer último commit conservando cambios (reset --soft HEAD~1): {head}")
    if not dry:
        git(["reset", "--soft", "HEAD~1"], cwd, check=True)
        print("  hecho: el commit se deshizo; tus cambios siguen staged.")
    else:
        print("\n(dry-run; añade --yes para ejecutar.)")
    return 0


def do_unpush(a, cwd):
    dry = not a.yes
    if not in_repo(cwd):
        print("ship: no estás dentro de un repo git.", file=sys.stderr); return 2
    head = git(["log", "-1", "--pretty=%h %s"], cwd).stdout.strip()
    say(dry, f"revertir el último commit con un commit nuevo (git revert, SIN reescribir historial): {head}")
    if not dry:
        r = git(["revert", "--no-edit", "HEAD"], cwd)
        if r.returncode != 0:
            print("ship: revert falló (¿conflictos?):\n" + (r.stderr or r.stdout), file=sys.stderr); return 1
        print("  revert commit creado.")
        if has_upstream(cwd):
            say(False, "push del revert")
            r = git(["push"], cwd)
            if r.returncode != 0:
                print("ship: push del revert falló:\n" + (r.stderr or r.stdout), file=sys.stderr); return 1
            print("  push OK — el commit queda anulado en remoto sin borrar historial.")
    else:
        print("\n(dry-run; añade --yes para ejecutar. Nota: NO hace force-push ni reset destructivo.)")
    return 0


def do_status(a, cwd):
    if not in_repo(cwd):
        print("ship: no estás dentro de un repo git.", file=sys.stderr); return 2
    print(f"rama: {current_branch(cwd)}  upstream: {'sí' if has_upstream(cwd) else 'no'}")
    print(f"modificados rastreados: {len(modified_tracked(cwd))}")
    print(f"sin rastrear: {len(untracked(cwd))}")
    print(f"staged: {len(staged_files(cwd))}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ship", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("commit", "push"):
        p = sub.add_parser(name)
        p.add_argument("paths", nargs="*", help="rutas concretas a añadir (por defecto: modificados rastreados)")
        p.add_argument("-m", "--message", help="mensaje de commit")
        p.add_argument("--new-branch", help="crea y cambia a esta rama antes de commitear")
        p.add_argument("--allow-risky", action="store_true", help="permite staged sospechosos (.env/binarios/grandes)")
        p.add_argument("--yes", action="store_true", help="ejecuta de verdad (sin esto es dry-run)")
    for name in ("uncommit", "unpush", "status"):
        p = sub.add_parser(name)
        p.add_argument("--yes", action="store_true", help="ejecuta de verdad (sin esto es dry-run)")
    a = ap.parse_args(argv)
    cwd = os.getcwd()
    if a.cmd == "commit":
        return do_commit(a, cwd, push=False)
    if a.cmd == "push":
        return do_commit(a, cwd, push=True)
    if a.cmd == "uncommit":
        return do_uncommit(a, cwd)
    if a.cmd == "unpush":
        return do_unpush(a, cwd)
    if a.cmd == "status":
        return do_status(a, cwd)
    return 2


if __name__ == "__main__":
    sys.exit(main())
