# -*- coding: utf-8 -*-
"""_netcost - economia compartida de los guards: cuando compensa BLOQUEAR una llamada.

POR QUE EXISTE (medido sobre el historial real, ver tests/history_report.json):
  Un deny no es gratis. El agente ya habia emitido la llamada, asi que bloquearla cuesta
  un viaje completo: se relee TODO el contexto de la sesion (lectura de cache) y se paga
  la salida. Con el contexto medio del historial (~250k tokens) eso son ~25-45k unidades.
  Un resultado de T tokens que se queda en contexto cuesta ~T*(1.25 + 0.10*k) unidades
  (1 escritura de cache + una lectura por cada turno hasta la proxima compactacion; k
  mediana del historial = 139 turnos). Bloquear solo compensa si lo que se evita pesa
  mas que el viaje perdido. Por debajo de ese umbral (el "punto de equilibrio") el deny
  EMPEORA el coste, aunque el tamano en bytes parezca grande.

  Hallazgo que lo motiva: 39 de los 44 deniegos de bigread-guard fueron IMAGENES, que el
  propio arnes limita a <=1600 tokens: bloquearlas costaba ~25k unidades cada una para
  "ahorrar" ~1k.

CONSTANTES (todas sobreescribibles por entorno; el defecto es deliberadamente prudente:
  K=60 en vez de la mediana medida 139 -> umbral mas alto -> se interviene MENOS):
  GT_NET_K       turnos esperados que el resultado seguira en contexto   (def 60)
  GT_NET_MARGIN  el beneficio debe superar al coste este multiplo         (def 1.5)
  GT_NET_CTX     contexto a asumir si no se puede medir                    (def 250000)
  GT_NET_OFF=1   desactiva la economia (vuelve a decidir solo por umbral fijo)
"""
import datetime
import json
import os
import re

K = float(os.environ.get("GT_NET_K", "60"))
MARGIN = float(os.environ.get("GT_NET_MARGIN", "1.5"))
DEFAULT_CTX = int(os.environ.get("GT_NET_CTX", "250000"))
OUT_UNITS = 1500          # ~300 tokens de salida del viaje perdido, a x5
HARNESS_READ_CAP = 28000  # la herramienta Read ya recorta ~25-28k tokens por si sola
IMAGE_TOKEN_CAP = 1600    # el arnes reescala toda imagen: nunca cuesta mas


def disabled():
    return os.environ.get("GT_NET_OFF") == "1"


def _usage_ctx(u):
    try:
        return (int(u.get("cache_read_input_tokens") or 0)
                + int(u.get("cache_creation_input_tokens") or 0)
                + int(u.get("input_tokens") or 0))
    except Exception:
        return 0


def _tail_lines(path, nbytes):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        f.seek(max(0, size - nbytes))
        chunk = f.read()
    lines = chunk.split(b"\n")
    if size > nbytes:
        lines = lines[1:]          # la primera linea puede estar cortada
    return lines


def context_tokens(data):
    """Tamano actual del contexto (tokens) leyendo el ultimo `usage` del transcript.
    None si no se puede medir (sin transcript_path, fichero ilegible, sin turnos)."""
    p = data.get("transcript_path") if isinstance(data, dict) else None
    if not isinstance(p, str) or not os.path.isfile(p):
        return None
    try:
        n = 1 << 19
        while n <= (1 << 24):
            for ln in reversed(_tail_lines(p, n)):
                if b'"cache_read_input_tokens"' not in ln:
                    continue
                try:
                    d = json.loads(ln)
                except Exception:
                    continue
                m = d.get("message") if isinstance(d, dict) else None
                u = m.get("usage") if isinstance(m, dict) else None
                if isinstance(u, dict):
                    c = _usage_ctx(u)
                    if c > 0:
                        return c
            if n >= os.path.getsize(p):
                break
            n <<= 2
    except Exception:
        return None
    return None


def turn_cost(ctx):
    """Coste de un viaje perdido (unidades): relectura del contexto + salida."""
    return 0.10 * (ctx if ctx else DEFAULT_CTX) + OUT_UNITS


def factor():
    """Unidades que cuesta cada token que entra en contexto y permanece K turnos."""
    return 1.25 + 0.10 * K


def breakeven_tokens(ctx):
    """Tokens que hay que evitar para que un deny compense (incluye el margen)."""
    return MARGIN * turn_cost(ctx) / factor()


def worth(avoided_tokens, ctx, replacement_tokens=0):
    """True si evitar `avoided_tokens` (neto de lo que costara la alternativa) compensa
    el viaje perdido de un deny. Con GT_NET_OFF=1 siempre True (comportamiento previo)."""
    if disabled():
        return True
    net = float(avoided_tokens) - float(replacement_tokens)
    return net >= breakeven_tokens(ctx)


def net_units(avoided_tokens, ctx, replacement_tokens=0):
    """Ahorro NETO estimado de un deny, en unidades (puede ser negativo)."""
    return (float(avoided_tokens) - float(replacement_tokens)) * factor() - turn_cost(ctx)


def agent_key(data):
    """Clave de contexto: sesion + subagente. Un subagente NO comparte contexto con su padre,
    asi que 'ya lo lei' dicho por el padre no es cierto para el."""
    if not isinstance(data, dict):
        return "global"
    sess = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "global")))[:60] or "global"
    ag = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("agent_id") or "main"))[:40] or "main"
    return sess + "__" + ag


def compacted_since(data, t_epoch):
    """True si el transcript registra una compactacion posterior a `t_epoch` (segundos).
    Tras compactar, lo leido antes YA NO esta en contexto: un 'ya lo tienes' seria falso.
    Si no se puede comprobar, devuelve True (la opcion segura: no denegar)."""
    p = data.get("transcript_path") if isinstance(data, dict) else None
    if not isinstance(p, str) or not os.path.isfile(p):
        return True
    try:
        for ln in _tail_lines(p, 1 << 23):
            if b"compact_boundary" not in ln and b'"isCompactSummary"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            ts = d.get("timestamp") if isinstance(d, dict) else None
            if not ts:
                return True
            t = datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
            if t >= t_epoch:
                return True
        return False
    except Exception:
        return True
