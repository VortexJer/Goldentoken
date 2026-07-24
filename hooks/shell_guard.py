#!/usr/bin/env python3
"""shell-guard - hook PreToolUse que intercepta footguns de shell de Windows.

Los errores de shell mas caros en Windows son detectables por texto ANTES de
ejecutar. PreToolUse no puede reescribir el comando (solo allow/deny/ask), asi
que DENIEGA con el fix exacto: un deny de ~40 tok en vez de un stderr ruidoso
(~300-800 tok) + turno de diagnostico + reintento.

FILOSOFIA: solo bloquea patrones de ALTA confianza (fallo ~100% seguro). Todo
lo demas pasa sin tocar -> no degrada la capacidad del agente.

Contrato: lee JSON del hook por stdin {tool_name, tool_input:{command}}.
Emite decision solo si detecta un footgun; si no, sale 0 sin output (flujo normal).

Wiring en settings.json (PreToolUse, matcher Bash|PowerShell): ver hooks/README.md
"""
import json
import re
import sys


def _strip_quoted(s):
    """Quita el contenido entre comillas para analizar solo lo 'desnudo'."""
    s = re.sub(r'"[^"]*"', '', s)
    s = re.sub(r"'[^']*'", '', s)
    return s


def check_bash(cmd):
    bare = _strip_quoted(cmd)
    # (1) ruta Windows con backslash SIN comillar -> Git Bash se come los '\' -> command not found
    if re.search(r'[A-Za-z]:\\', bare):
        fix = re.sub(r'([A-Za-z]):\\', lambda m: f'/{m.group(1).lower()}/', cmd).replace('\\', '/')
        return ("Ruta Windows con backslash sin comillar: Git Bash colapsa los '\\'. "
                "Usa comillas o barras normales. Sugerencia: " + fix)
    return None


def check_powershell(cmd):
    bare = _strip_quoted(cmd)  # no confundir && dentro de un string (git commit -m "a && b")
    # (2) && / || en PowerShell 5.1 -> ParserError
    if re.search(r'(?<![&|])&&|\|\|', bare):
        return ("PowerShell 5.1 no soporta && ni ||. Usa ';' para encadenar, "
                "o 'A; if ($?) { B }' para condicional.")
    # (3) comandos unix inexistentes como primer token de CADA segmento (| o ;)
    unix = {"head": "Get-Content X -TotalCount N", "tail": "Get-Content X -Tail N",
            "touch": "New-Item -ItemType File X", "which": "(Get-Command X).Source",
            "sed": "usa -replace o Bash", "awk": "usa Select-Object/ForEach o Bash"}
    for seg in re.split(r'[|;]', bare):
        toks = seg.strip().split()
        if toks and toks[0].lower() in unix:
            tok = toks[0].lower()
            return (f"'{tok}' no existe en PowerShell. Equivalente: {unix[tok]}. "
                    "O usa la herramienta Bash para sintaxis Unix.")
    return None


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0  # sin input valido: no interferir
    if not isinstance(data, dict):
        return 0
    tool = data.get("tool_name", "")
    ti = data.get("tool_input")
    cmd = ti.get("command", "") if isinstance(ti, dict) else ""
    if not isinstance(cmd, str) or not cmd:
        return 0

    reason = None
    if tool == "Bash":
        reason = check_bash(cmd)
    elif tool == "PowerShell":
        reason = check_powershell(cmd)

    if reason:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": "[shell-guard] " + reason,
            }
        }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
