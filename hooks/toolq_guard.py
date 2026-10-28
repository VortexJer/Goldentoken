#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""toolq-guard (PreToolUse sobre Bash/PowerShell) - el hermano de bigread-guard para el
SHELL. Deniega comandos que FUNCIONAN pero malgastan tokens cuando existe una CLI de
goldentokens que hace lo mismo mas barato, y redirige al camino correcto.

Nace de un caso real: teniendo peek/jsonq/grepq instalados, la IA resolvio 20 veces con
`grep -rn`, `sed -n '10,40p'` y `python -c "import json..."` porque el habito gana al
consejo. El consejo (SKILL.md/CLAUDE.md) no cambia la conducta en caliente; la denegacion
si (es justo por eso que bigread-guard es la unica pieza con ahorro real en `-sts`).

FILOSOFIA (igual que shell-guard/bigread-guard): morder SOLO patrones de alta confianza,
inequivocamente derrochadores. Todo lo barato/legitimo pasa sin tocar -> no degrada nada.
  - `grep foo file.py`  (un solo fichero, barato) -> PASA
  - `grep -rn foo src/` (vuelca el arbol entero)  -> DENY, usa grepq
  - `sed -n '5,9p' f`   (leer un rango de lineas) -> DENY, Read offset+limit lo hace a coste 0
  - `python -c "...json.load..."` (antipatron)    -> DENY duro, usa jsonq
  - `cat fichero_grande` a contexto (sin pipe)    -> DENY solo si mide > umbral (si no mide, PASA)

RIESGO (medium): deniega un comando que iba a funcionar. Mitigacion: precision alta (los
5 patrones son inequivocos), umbral de cat configurable (GT_TOOLQ_BYTES, def 50000), y el
mensaje da SIEMPRE el reemplazo exacto -> el reintento correcto cuesta menos que el volcado.

ECONOMIA (medida sobre el historial, ver _netcost.py y tests/history_report.json): cada
deny costo ~33k unidades de media (un viaje completo con todo el contexto), y la salida de
un comando Bash casi nunca pasa de ~3k tokens (p99 = 2.7k en el historial). Un deny de
`sed -n` o de un `python -c` pequeno evita ~0 tokens y paga un viaje entero: PIERDE. Por eso:
  - `cat` de fichero grande MEDIDO -> deny SOLO si lo evitado supera el punto de equilibrio.
  - el resto de patrones -> el comando se EJECUTA y se anade una pista (additionalContext,
    ~40 tokens, sin viaje perdido), con limite de 3 pistas por patron y agente. Se conserva
    el entrenamiento de habito sin pagar el viaje. GT_TOOLQ_MODE=deny restaura el deny.

Contrato: lee JSON del hook por stdin {tool_name, tool_input:{command}}.
"""
import json
import os
import re
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _netcost  # noqa: E402

HINT_CAP = 3                       # pistas por patron y agente
HINT_DIR = os.path.join(tempfile.gettempdir(), "goldentokens-toolq")
REPLACEMENT_TOKENS = 3000          # coste tipico de peek / Read por rango

CAT_BYTES = int(os.environ.get("GT_TOOLQ_BYTES", "50000"))  # ~12k tokens volcados a contexto

# inicio de comando: principio, o tras un operador de shell (| ; & && || o parentesis/nueva
# linea), tolerando sudo/env VAR=x delante. Anclar aqui evita el falso positivo de un patron
# que solo aparece como TEXTO (argumento de otro comando, p.ej. `git commit -m "grep -r"`).
_CMD_START = r"(?:^|[\n;|&(])\s*(?:sudo\s+)?(?:[A-Za-z_]\w*=\S+\s+)*"


def _strip_heredocs(cmd):
    """Elimina el CUERPO de los here-docs (`<<'EOF' ... EOF`): son datos, no comandos.
    Sin esto, el mensaje de un `git commit -F - <<EOF ... EOF` se analizaria como shell."""
    return re.sub(r"<<-?\s*(['\"]?)(\w+)\1\n.*?\n\2\b", " ", cmd, flags=re.DOTALL)


def _seg_at_cmdpos(cmd, tool_pat):
    """Si `tool_pat` aparece en posicion de COMANDO, devuelve sus argumentos hasta el
    siguiente | ; & o salto; si no (solo aparece como texto/argumento), None."""
    m = re.search(_CMD_START + r"(?:" + tool_pat + r")\b([^|;&\n]*)", cmd)
    return m.group(1) if m else None


def check_python_c(cmd):
    """`python -c` que inspecciona JSON/CSV -> el antipatron que este paquete existe para matar."""
    seg = _seg_at_cmdpos(cmd, r"python3?")
    if seg is None or not re.search(r"(?:^|\s)-c\b", seg):
        return None
    # el codigo va entre comillas tras -c; miramos DENTRO a proposito (dentro de ESTE segmento)
    if re.search(r"\bimport\s+json\b|\bjson\.loads?\b", seg):
        return ("un `python -c \"import json...\"` de un solo uso ES el antipatron que "
                "goldentokens existe para eliminar. Usa `jsonq <archivo> <ruta.puntos[]>` "
                "(con --keys/--len/--where/--pick/--group) — cubre inspeccion y agregacion "
                "(Counter) sin escribir el script y gastando muchos menos tokens.")
    if re.search(r"\bimport\s+csv\b|\bcsv\.(?:reader|DictReader)\b", seg):
        return ("un `python -c \"import csv...\"` de un solo uso es el antipatron. Usa "
                "`csvq <archivo>` / `--stats` / `--where 'c==x' --select a,b` en su lugar.")
    return None


def check_grep(cmd):
    """grep RECURSIVO (vuelca el arbol). Un grep de un solo fichero es barato -> no se toca."""
    if re.search(r"\bgit\s+grep\b", cmd):
        return None  # git grep respeta .gitignore y es rapido; grepq no cubre ese caso
    seg = _seg_at_cmdpos(cmd, r"(?:e|f)?grep")
    if seg is None:
        return None
    # flag recursivo: -r, -R, o combinado (-rn, -Rn, -nr...), o --recursive
    if re.search(r"(?:^|\s)-[A-Za-z]*[rR][A-Za-z]*(?=\s|$)", seg) or \
       re.search(r"--recursive\b", seg):
        return ("un `grep` recursivo vuelca cada linea coincidente de todo el arbol al "
                "contexto. Usa `grepq PATRON [ruta] --glob '*.ext'`: da conteo por fichero "
                "+ una muestra (una fraccion de los tokens). Para 'donde vive X' en el repo, "
                "`repomap query X` es aun mas barato.")
    return None


def check_sed_range(cmd):
    """`sed -n 'N,Mp'` = leer un rango de lineas. Read con offset+limit lo hace a coste 0."""
    seg = _seg_at_cmdpos(cmd, r"sed")
    if seg is None or "-n" not in seg:
        return None
    if re.search(r"\b\d+(?:,\d+)?\s*p\b", seg):
        return ("`sed -n 'N,Mp'` solo lee un rango de lineas — la herramienta Read ya hace "
                "eso con offset+limit sin coste extra y con numeros de linea. Usa "
                "Read(file, offset=N, limit=M-N), o `peek <archivo>` para mapear el fichero "
                "antes de leer el trozo util.")
    return None


def check_cat(cmd):
    """`cat FICHERO_GRANDE` cuya salida va al CONTEXTO (ultimo tramo, sin pipe/redireccion).
    Solo muerde si puede MEDIR el fichero y supera el umbral -> cero falsos positivos."""
    stages = cmd.split("|")
    last = stages[-1].strip()
    if not re.match(r"^cat\b", last):
        return None
    if ">" in last or "<<" in last:  # redirige a fichero / heredoc: no va a contexto
        return None
    for tok in last.split()[1:]:
        if tok.startswith("-") or tok == "-":
            continue
        fp = tok.strip("'\"")
        try:
            if os.path.isfile(fp) and os.path.getsize(fp) > CAT_BYTES:
                size = os.path.getsize(fp)
                return ("_MEASURED_%d_" % size,
                        f"`cat {os.path.basename(fp)}` vuelca {size:,} bytes "
                        f"(~{size // 4:,} tokens) enteros al contexto. Usa `peek {fp}` para "
                        f"mapearlo, o Read con offset+limit sobre la parte util; si es JSON, "
                        f"`jsonq`; si es CSV, `csvq`.")
        except OSError:
            continue
    return None


CHECKS = (check_python_c, check_grep, check_sed_range, check_cat)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict) or data.get("tool_name") not in ("Bash", "PowerShell"):
        return 0
    ti = data.get("tool_input")
    cmd = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(cmd, str) or not cmd.strip():
        return 0
    cmd = _strip_heredocs(cmd)  # el cuerpo de un heredoc son datos, no comandos (evita FP)

    measured = 0
    reason = None
    which = None
    for chk in CHECKS:
        r = chk(cmd)
        if r:
            which = chk.__name__
            if isinstance(r, tuple):  # (marca_medida, texto)  -> tamano medido (cat)
                m = re.match(r"_MEASURED_(\d+)_", r[0])
                measured = int(m.group(1)) // 4 if m else 0
                reason = r[1]
            else:
                reason = r
            break
    if not reason:
        return 0

    ctx = _netcost.context_tokens(data) or _netcost.DEFAULT_CTX
    mode = os.environ.get("GT_TOOLQ_MODE", "net")

    # 1) tamano MEDIDO: deny solo si lo evitado compensa el viaje perdido
    if measured:
        if mode == "net" and not _netcost.worth(measured, ctx, REPLACEMENT_TOKENS):
            return 0
        try:
            import _savings
            _savings.log("toolq-guard", measured - REPLACEMENT_TOKENS,
                         "cat de fichero grande redirigido",
                         net_units=_netcost.net_units(measured, ctx, REPLACEMENT_TOKENS))
        except Exception:
            pass
        _emit_deny(reason)
        return 0

    # 2) patrones sin tamano medible: lo evitado es ~0 -> NO se paga un viaje; pista y adelante
    if mode == "deny":
        _emit_deny(reason)
        return 0
    if _hint_allowed(data, which):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "additionalContext": "[toolq-guard] (pista, el comando se ejecuta) " + reason,
        }}))
    return 0


def _emit_deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "[toolq-guard] " + reason,
    }}))


def _hint_allowed(data, which):
    """Limita las pistas: HINT_CAP por patron y agente. Una pista repetida es ruido que se
    arrastra en contexto sin cambiar la conducta."""
    try:
        os.makedirs(HINT_DIR, exist_ok=True)
        f = os.path.join(HINT_DIR, _netcost.agent_key(data) + ".json")
        try:
            st = json.load(open(f, encoding="utf-8"))
        except Exception:
            st = {}
        if st.get(which, 0) >= HINT_CAP:
            return False
        st[which] = st.get(which, 0) + 1
        json.dump(st, open(f, "w", encoding="utf-8"))
        return True
    except Exception:
        return True


if __name__ == "__main__":
    sys.exit(main())
