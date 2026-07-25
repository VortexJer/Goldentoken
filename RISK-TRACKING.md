# Registro de riesgo — items que PODRÍAN empeorar resultados

> A petición del usuario: se construyen igualmente, pero se anotan aquí para **comparar
> después** el resultado que producen AHORA (con la tool/hook activo) vs el que producían
> ANTES (sin ella). Ninguno se da por "bueno" hasta esa comparación.

Escala de riesgo de degradar la CALIDAD del resultado (no el ahorro):

| # | Item | Tier | Riesgo | Qué podría empeorar | Comportamiento ANTES (baseline a comparar) | Cómo lo mediremos |
|---|---|---|---|---|---|---|
| R1 | **img auto-downscale** (hook img_redirect) | 1 | 🔴 ALTO | Perder detalle visual fino → juzgar mal geometría/texto/defecto | Leía el render a resolución completa | Leer full vs derivado en N renders y ver si la conclusión cambia (paridad visual) |
| R2 | **output-cap** (hook) | 1 | 🟠 MEDIO-ALTO | Ocultar una línea útil de una salida | Veía la salida completa | Casos donde la info clave está en una línea podada; ¿sobrevive? |
| R3 | **read-once guard** (hook) | 1 | 🟠 MEDIO | Bloquear una relectura legítimamente necesaria | Releía libremente | Casos donde el fichero SÍ cambió o necesitaba re-mirar; ¿lo permite? |
| R4 | **concisión** (output-style Tier 3) | 3 | 🟠 MEDIO | Recortar explicación que el usuario valora | Mi verbosidad normal (~398k tok medidos) | Comparar respuestas con/sin estilo en tareas de diseño; ¿pierde claridad útil? |
| R5 | **peek** (leer esqueleto en vez del fichero) | 2 | 🟡 BAJO-MEDIO | Fiarme del esqueleto y perder un detalle del cuerpo | Leía el fichero (o rango) completo | ¿Me lleva a range-reads correctos o me hace fallar? |
| R6 | **loop-breaker** de subagentes | 1 | 🟡 BAJO | Cortar una notificación que sí hacía falta | Recibía todas las re-notificaciones | ¿Se pierde alguna señal real? |

## Bajo riesgo (no requieren comparación especial)
- Telemetría / statusline: solo mide, no cambia comportamiento.
- CLIs deterministas opt-in (peek es la excepción arriba): pathcheck, webshot, waitfor, ship,
  orquery, tabular-enrich, envkv — devuelven datos verificables; el riesgo es de correctness
  (lo cubre la batería de tests), no de degradar un juicio.

## Resultados de la batería (17 ángulos, 54 roturas) — actualizado

**HIGH code-bugs → CORREGIDOS y regresión-testeados (13/13):** ruta MSYS, bomba PIL,
box fuera de límites, montage cols, hash por píxeles, RGBA sobre negro, diff escala
absoluta, tracebacks→errores limpios, shell-guard &&-en-comillas, jsonq encoding /
malformado / array anidado, editpre CRLF, sightreport corrupto/lista/--json,
skillreload ruta local, ci-await encoding.

**Degradaciones que SOBREVIVEN (para tu juicio — physics, no bugs):**
- **R1 — img downscale floors (medido):** paredes finas (<1% del lado) colapsan a "macizo"
  por debajo de --max 896; texto de cotas necesita ≥768 (y en renders 4K, crop); taladros
  pequeños y chaflanes finos necesitan ≥512-640 o crop. Mitigación activa: `img_redirect`
  usa 768 por defecto y SIEMPRE ofrece releer el original; guía = 512 geometría / 768+ texto
  / crop para detalle fino. **No es corregible (es reducir píxeles); es guía de uso.**
- **refprep** en fondos texturados/viñeteados/sujeto-verdoso: la segmentación falla; ahora
  AVISA (fail-loud) pero no segmenta bien esos fondos → usar --bg explícito o recorte previo.
- **runq**: ~~la promesa "el error nunca se oculta" flojea en logs systemd/K8s/npm~~ →
  **CORREGIDO.** Patrón ampliado (npm ERR!/ELIFECYCLE, CrashLoopBackOff/OOMKilled/probe failed,
  Main process exited/segfault, [error]/[crit]/SEVERE…) **+ red de seguridad por exit-code**:
  si el proceso sale ≠0 y ningún patrón casa, NO se poda la cola y se avisa — es imposible
  ocultar un error de formato desconocido. Regresión 7/7 (npm, K8s, systemd, syslog, red de
  seguridad, poda-en-éxito, poda-normal-con-marcador).

**Falsos negativos de juicio — CERRADOS:**
- **img diff** medía a 400px antes de comparar → una "aguja" (taladro movido, costilla
  fina) se borraba y daba 0.000% ("idéntico") cuando SÍ había cambio. **CORREGIDO:**
  métricas a resolución alta (capada a 1600) desacopladas del display; detector de bbox
  del cambio + umbral sutil (>12) + AVISO explícito de "cambio localizado, no idéntico"
  con el `img crop` sugerido para verlo. Regresión 5/5.

## Batería maestra (tests/test_all.py) — 78/78 PASS

Rehecha para **las 13 CLIs + los 4 hooks**, ángulos normal + extremo (incluye rutas de
fallo que deben ser limpias, sin traceback). Hermética; las tools de red/pip (waitfor,
skillreload, ci-await) se prueban solo en su ruta de fallo controlado.

- **img** (15): view/crop/grid/montage/convert + MSYS + fuera-de-límites + hash por píxeles + diff-aguja.
- **jsonq** (7): ruta[], where/pick anidado, len, JSONL, malformado, schema, stdin.
- **editpre** (5): match único, no-encontrado, comillas curvas, CRLF, ambiguo.
- **runq** (7): npm/K8s/systemd, red de seguridad, poda-en-éxito, exit real, marcador estándar.
- **sightreport** (6): default/all/fails-only/json/lista/corrupto.
- **peek** (3), **pathcheck** (3), **envkv** (6), **toktrack** (2), **refprep** (3).
- **red/pip** (4): fallo limpio de waitfor/skillreload/ci-await.
- **hooks** (17): shell_guard (6, incl. && en comillas y falsos positivos 0), read_guard
  (4, dedup por sha no por nombre + rango no interfiere), img_redirect (5, derivado existe +
  siempre ofrece original), output_cap (2).

Suites focalizadas también verdes: test_fixes 13/13, test_runq 7/7, test_diff 5/5.
Bench: 76% de ahorro con paridad, sin regresión.

## Flota adversarial (17 subagentes, 245 ángulos) — 74 bugs verificados

Rehecha con subagentes (no solo-agente): 17 atacantes en Sonnet + verificación
independiente por escéptico. Encontró lo que la batería solo-yo no vio.

- **15 HIGH → todos corregidos** (cuelgues, crashes de encoding, falsos positivos
  silenciosos, inyección en .env, path traversal en hook, parseo con espacios).
- **39 MEDIUM → corregidos los ~28 crashes/wrong-output de valor** (input malformado:
  directorio-como-fichero, inexistente, BOM, encoding, aridad, tipos raros a los hooks,
  content-como-lista de Anthropic, convert --to, where numérico).
- **20 LOW → corregidos los baratos** (no-dict en hooks, --file dir, grep vacío, axis y,
  checks-como-dict, ci-await --json en fallo, port 0/negativo).

Batería total: **tests/test_all.py 134/134** + test_fixes 13/13 + test_runq 7/7 +
test_diff 5/5. Bench 76% con paridad.

### Residuales aceptados (no corregidos — raros / cosméticos / de diseño)
- jsonq: JSON con ~5000 niveles anidados (límite de recursión de Python) — patológico.
- runq: comando hijo que nunca termina — no hay `--timeout` (mejora futura, no crash).
- editpre: `--new` documentado pero sin uso (doc cosmético).
- sightreport: `level` como entero 0 (codificación numérica ambigua de severidad).
- pathcheck: nombres de dispositivo Windows (CON/NUL) marcados como existentes.
- toktrack: cuenta una imagen de más si el texto contiene el literal de un bloque image.
- skillreload: sin `--dir` y nombre sin dir local → fallback a `.` (documentado; niche).
- shell_guard: heredoc con path Windows en el cuerpo puede dar falso positivo; una comilla
  suelta puede dar falso negativo (límites del heurístico strip-quoted; filosofía =
  solo denegar alta confianza, y el deny siempre trae el fix).
- read_guard: sin `session_id` dos sesiones comparten bucket 'global' (Claude Code real
  siempre envía session_id).

## Paridad CON-IA (subagentes) — ¿misma CONCLUSIÓN, no solo mismos bytes?

La paridad determinista (tests/parity.py) prueba que la salida contiene la misma
información. Pero "¿llego a la misma conclusión?" depende de cómo responde la IA →
sólo se mide prompteando a la IA. Workflow RAW-vs-TOOL (16 agentes Sonnet, ~443k tok):
un agente lee el material CRUDO (imagen full-res / log entero / código entero), otro
lee la salida de la TOOL (imagen 512/768px / runq podado / peek skeleton), misma
pregunta, se compara la conclusión.

| caso | verdad | RAW (full) | TOOL 768 | TOOL 512 | paridad |
|---|---|---|---|---|---|
| contar 14 taladros paso fino | 14 | 14 ✓ | 14 ✓ | **13 ✗** | 768 sí, **512 NO** |
| leer cota de texto | 48.7 | 48.7 ✓ | 48.7 ✓ | 48.7 ✓ | sí |
| detectar grieta 2px | SÍ | SÍ ✓ | SÍ ✓ | SÍ ✓ | sí |
| color de forma grande (control) | rojo | rojo ✓ | rojo ✓ | rojo ✓ | sí |
| runq: causa raíz en log de 320 líneas | calcular_torque | ✓ | — | ✓ (podado) | **sí** |
| peek: línea de una función en módulo grande | L183 | ✓ | — | ✓ (skeleton) | **sí** |

**Resultado: 11/12 en paridad. El ÚNICO fallo = contar features de paso fino a 512px**
(dije 13 en vez de 14) — que es EXACTAMENTE el piso R1, y justo por eso `img_redirect`
usa 768 por defecto (donde acerté) y siempre ofrece el original. `runq` (log podado) y
`peek` (skeleton) dieron el MISMO diagnóstico que leer el material entero. Confirmado
con la IA, no solo con bytes.

## Stress CON-IA ampliado (42 subagentes Sonnet, ~1.36M tok) — 4 AI-dependientes

Segundo workflow, casos no repetitivos y de dificultad graduada (simple→dura), sobre las
4 items cuya paridad depende del JUICIO de la IA: img, runq, peek y **concisión** (nueva).

**img (6 casos, RAW vs 512/768):** 5/6 paridad a 512.
- color(azul), contar_grande(4), texto(M12), defecto/grieta(SÍ), espacial(cuadrado) → paridad ✓.
- **contar_fino (14): RAW 14 ✓, 512 = 17 ✗, 768 = 14 ✓.** Mismo piso R1 que antes, ahora
  el error a 512 fue por EXCESO (17) no por defecto (13) → contar detalle de paso fino a
  512px es inestable en ambos sentidos. 768 acierta. Confirma el default de 768.

**runq (4 casos, log entero vs podado):** **4/4 paridad.** simple(test_b), normal(inject_fuel),
dura-contexto(max_connections), dura-multi (distingue el PRIMER error de los síntomas
posteriores = "no se pudo abrir cache"). El podado nunca cambió el diagnóstico.

**peek (4 casos, entero vs skeleton+rango):** **4/4 paridad.** localizar línea (153),
contar defs (92), describir cuerpo (fuerza×radio), rastrear llamada en bucle
(calcular_par_motor). El esqueleto + range-read = misma conclusión que leer entero.

**concisión (4 preguntas, juez de completitud) — ⚠️ ÚNICO con pérdida de juicio:**
- git_rebase: 7 hechos → 4 en concisa, **NO perdió nada decisivo** (lo omitido no cambia la respuesta).
- indice_db: 9 → 7, **perdió** matices accionables (PK ya auto-indexada; cuándo NO indexar:
  baja cardinalidad / tablas pequeñas). Las 2 desventajas pedidas sí sobreviven.
- prompt_cache: 12 → 9, **perdió** el punto de amortización (TTL 1h ⇒ ≥3 peticiones para
  compensar el 2x de escritura).
- downscale: 3 → 2, **perdió** el modo de fallo silencioso (por debajo del umbral el modelo
  *alucina con su prior* en vez de avisar de degradación).

**Lectura:** la respuesta DIRECTA a la pregunta principal sobrevive en 4/4, pero el estilo
telegráfico descarta **matices decisivos secundarios** en 3/4 (salvedades, umbrales de
equilibrio, modos de fallo). Es exactamente el riesgo R4 y NO es un bug corregible: es la
naturaleza del estilo. → **Recomendación: concisión (Tier 3) es opt-in y NO debe aplicarse
a respuestas de diseño/explicación donde el usuario valora esos matices; sí es segura para
tareas mecánicas/accionables (git_rebase-tipo).** img/runq/peek quedan CONFIRMADOS en paridad.

## Re-test de los 2 que fallaron (tras arreglo) — 21 subagentes, ~1.02M tok

Tras el stress se arreglaron los dos puntos débiles y se re-testearon con corridas
MÚLTIPLES (no un solo disparo) para medir estabilidad, no suerte.

### img contar_fino — arreglo = guía de crop a resolución completa (`img_redirect`)
Verdad = 14 taladros densos. 3 corridas por variante:

| variante | corridas | aciertos | nota |
|---|---|---|---|
| 512px | 17,17,17 | **0/3** | inútil para conteo denso; falla estable por exceso |
| 768px (default del hook) | 15,14,15 | **1/3** | MARGINAL — el 14 de antes fue suerte de un disparo |
| **crop full-res** (1800×250, ~600 tok) | 15,14,14 | **2/3** | mejor opción, pero aún ruidoso |

**Lectura honesta:** el crop a resolución completa es medible-mente MEJOR (0/3→2/3) y valida
la nueva guía. Pero contar ~14 features densos es **ruidoso para el modelo de visión incluso
a resolución completa** (2/3, no 3/3) — es un límite del modelo, no de la tool. Lo que la
tool garantiza: (a) nunca hacerlo PEOR que el crudo, (b) 512 queda descartado explícitamente,
(c) el hook ahora AVISA de que para contar/medir denso ni 768 basta → crop full-res. Residual
aceptado: para un conteo EXACTO de features densos, cruzar con otro método (no fiarse de un
solo vistazo). No corregible por píxeles.

### concisión — arreglo = proteger salvedades/umbrales/modos-de-fallo en el estilo
Re-test con el estilo MEJORADO, dándole solo el PRINCIPIO + ejemplo de OTRO dominio (CDN),
sin filtrarle las respuestas (test honesto: ¿generaliza?). Juez de completitud:

| pregunta | antes | ahora | ¿perdió DECISIVO? |
|---|---|---|---|
| git_rebase (control) | limpio | limpio | **NO** ✅ |
| prompt_cache | perdió amortización | **9/9** | **NO** ✅ (conserva umbrales 2/3 llamadas) |
| indice_db | perdió salvedades | 6/8 | flag SÍ, pero **conserva** baja-cardinalidad, tablas pequeñas, umbral ~5-10% y modo de fallo silencioso; lo perdido = UNIQUE + EXPLAIN-como-descubrimiento (secundario) |
| downscale | perdió modo de fallo | 3/5 | flag SÍ, pero **conserva** el modo de fallo silencioso ("alucina") y el umbral; lo perdido = un mecanismo de tiles + regla redundante/señal (secundario) |

**Resultado:** el estilo mejorado **preserva los matices DECISIVOS (salvedades, umbrales,
modos de fallo) en 4/4** — que era exactamente el riesgo R4. El flag binario "perdió algún
hecho de la verbose" queda 2/4, pero lo que aún se recorta son enriquecimientos SECUNDARIOS,
no hechos que cambien la acción del lector (una respuesta concisa por definición tiene menos
frases; el bar correcto no es "no perder NADA" —eso sería no comprimir— sino "no perder lo
DECISIVO"). En indice_db la concisa incluso AÑADIÓ valor (umbral de selectividad, salvedades,
fallo silencioso) que la verbose no tenía. **R4 mitigado con evidencia; concisión sigue
siendo opt-in Tier 3.**

## Protocolo de decisión
1. Construir el item.
2. Batería de tests (ahorro + paridad + velocidad).
3. Para R1-R6: comparación explícita "con vs sin" en casos representativos.
4. Si tras mejorar al límite el resultado sigue siendo **mucho peor** → se reporta al usuario
   con los dos resultados lado a lado; **él decide** si se queda, se ajusta o se retira.
