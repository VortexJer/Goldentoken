#!/usr/bin/env python3
"""ci-await - espera un run de GitHub Actions y (opcional) publica en PyPI, en un comando.

Sustituye el baile manual: gh run list -> gh run view --log-failed -> gh run watch,
mas el bucle curl a pypi.org/pypi/<pkg>/json por cada paquete de la familia.
Al terminar imprime SOLO la conclusion y las lineas del step fallido (no el log entero).

Uso:
  ci-await [--repo owner/name] [--workflow release.yml] [--branch main]
           [--pkgs a,b,c] [--expect-version X.Y.Z] [--timeout 600] [--json]
"""
import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def gh(args):
    try:
        r = subprocess.run(["gh"] + args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return 127, "", "no encontrado: gh"
    return r.returncode, r.stdout, r.stderr


def latest_run(repo, workflow, branch):
    args = ["run", "list", "--limit", "1", "--json", "databaseId,status,conclusion,headBranch,workflowName"]
    if repo:
        args += ["--repo", repo]
    if workflow:
        args += ["--workflow", workflow]
    if branch:
        args += ["--branch", branch]
    code, out, err = gh(args)
    if code != 0:
        return None, err
    runs = json.loads(out or "[]")
    return (runs[0] if runs else None), None


def pypi_version(pkg):
    try:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/json", timeout=10) as r:
            return json.load(r)["info"]["version"]
    except Exception:
        return None


def main():
    p = argparse.ArgumentParser(prog="ci-await")
    p.add_argument("--repo")
    p.add_argument("--workflow")
    p.add_argument("--branch")
    p.add_argument("--pkgs")
    p.add_argument("--expect-version", dest="expect_version")
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--interval", type=int, default=10)
    p.add_argument("--json", action="store_true")
    a = p.parse_args()

    def _fail(msg, code):
        if a.json:
            print(json.dumps({"error": msg, "conclusion": None}, ensure_ascii=False, indent=2))
        else:
            print(f"ci-await: {msg}", file=sys.stderr)
        return code

    try:
        if subprocess.run(["gh", "--version"], capture_output=True).returncode != 0:
            raise FileNotFoundError
    except FileNotFoundError:
        return _fail("falta la CLI 'gh' (github.com/cli/cli)", 3)

    deadline = time.monotonic() + a.timeout
    run, err = latest_run(a.repo, a.workflow, a.branch)
    if run is None:
        return _fail(f"no encuentro runs ({err or ''})", 2)
    rid = run["databaseId"]

    # esperar a que termine
    while run.get("status") != "completed":
        if time.monotonic() > deadline:
            print("ci-await: timeout esperando al run", file=sys.stderr)
            return 4
        time.sleep(a.interval)
        run, _ = latest_run(a.repo, a.workflow, a.branch)
        if run is None:
            break

    concl = run.get("conclusion")
    result = {"run_id": rid, "conclusion": concl, "workflow": run.get("workflowName")}

    if concl != "success":
        # SOLO las lineas del step fallido
        args = ["run", "view", str(rid), "--log-failed"]
        if a.repo:
            args += ["--repo", a.repo]
        _, out, _ = gh(args)
        fail_re = re.compile(r"\b(error|fail(ed|ure)?|traceback|exception|assert)\b", re.IGNORECASE)
        fail_lines = [ln[:200] for ln in out.splitlines() if fail_re.search(ln)]
        result["failed_lines"] = fail_lines[:40]
        if not a.json:
            print(f"[ci-await] {run.get('workflowName')} -> {concl}")
            for ln in result["failed_lines"]:
                print("  " + ln)
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1

    # exito: opcionalmente esperar a PyPI
    if a.pkgs and a.expect_version:
        pkgs = [x.strip() for x in a.pkgs.split(",") if x.strip()]
        pending = set(pkgs)
        result["pypi"] = {}
        while pending and time.monotonic() < deadline:
            for pk in list(pending):
                v = pypi_version(pk)
                if v == a.expect_version:
                    result["pypi"][pk] = v
                    pending.discard(pk)
            if pending:
                time.sleep(a.interval)
        result["pypi_pending"] = sorted(pending)

    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"[ci-await] {run.get('workflowName')} -> SUCCESS")
        for pk, v in result.get("pypi", {}).items():
            print(f"  PyPI {pk} == {v} OK")
        if result.get("pypi_pending"):
            print(f"  PyPI pendientes: {', '.join(result['pypi_pending'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
