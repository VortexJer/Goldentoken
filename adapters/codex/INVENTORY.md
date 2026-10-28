# Inventario y clasificación

Inspección del árbol fuente; se excluyen scratch, fixtures y archivos sueltos de pruebas.
N = neutral al agente; C = contrato de Claude; T = contabilidad histórica que no demuestra ahorro en Codex.

| Pieza | Clase | Observación / adaptación |
|---|---|---|
| `bin/jsonq.py` | N | Consulta JSON/JSONL, esquema anidado acotado, índices, filtros AND y --stats. Mejoras surgidas de agentes reales. |
| `bin/csvq.py` | N | Consulta tabular. |
| `bin/grepq.py` | N | Búsqueda con salida resumida. |
| `bin/peek.py` | N | Estructura de texto/código; estimaciones por caracteres no son usage. |
| `bin/runq.py` | N + T | Captura comandos, errores y exit code. Ahorro histórico estimado, no facturación. |
| `bin/repomap.py` | N + T | Índice local del proyecto; bytes/4 es heurística. |
| `bin/pdftext.py` | N + T | Extracción PDF con PyMuPDF/pypdf opcionales; coste por página no portable. |
| `bin/nbstrip.py` | N | Extrae notebook evitando outputs embebidos. |
| `bin/editpre.py` | N | Prevalidación de edición literal. |
| `bin/img.py` | N + T | Transformación real; caché global pasa a GOLDENTOKENS_HOME; fórmula histórica no aplicable a Codex. |
| `bin/refprep.py` | N | Preparación y medición de referencias visuales; Pillow/numpy. |
| `bin/sightreport.py` | N | Consulta report.json de herramientas *sight. |
| `bin/pathcheck.py` | N | Comprueba rutas. |
| `bin/envkv.py` | N | Lee/edita variables en archivos; puede escribir. |
| `bin/handoff.py` | N (antes C en --global) | Estado del proyecto; global ahora en GOLDENTOKENS_HOME. |
| `bin/waitfor.py` | N | Espera condiciones de proceso/archivo. |
| `bin/ci-await.py` | N | Wrapper de CI; depende de servicios/CLI externos. |
| `bin/webshot.py` | N | Captura navegador; necesita Playwright y Chromium. |
| `bin/aiapi.py` | N | APIs externas; credenciales según proveedor. |
| `bin/skillreload.py` | N | Reinstala paquetes Python *sight, NO es recarga de skills Codex ni Claude. |
| `bin/ship.py` | N (antes atribución C) | Git con acciones; se elimina pie de coautoría automático conforme a la petición. |
| `bin/toktrack.py` | Adaptado N + C | Autodetecta Claude/Codex; --format codex suma usage por respuesta y deduplica; fallback a snapshot final antiguo. Caché/reasoning son subconjuntos, sin descuento ni precios. |
| `bin/decide.py` (ya sin seguimiento al empezar) | N + T | Clasificación Laya opcional, no se instala modelo. Estado respeta GOLDENTOKENS_HOME; ayuda corregida. |
| `bin/_gtpaths.py`, `bin/_savings.py` | N | Resolver de estado y logger neutral; defecto ~/.goldentokens; contadores marcados como heurística. |
| `hooks/capability_guard.py` | C en entrada; lógica reutilizada | Manifiesto Codex independiente mediante GOLDENTOKENS_MANIFEST; niveles safe/medium/dangerous. |
| `hooks/shell_guard.py` | C en entrada; lógica reutilizada | Adaptación de shell real (PowerShell por defecto Windows), no confundir alias Bash del evento con shell real. |
| `hooks/toolq_guard.py` | C en entrada; lógica reutilizada | Mismos patrones y umbrales para evitar inspección costosa. |
| `hooks/read_guard.py` | C en entrada; lógica reutilizada | Se traduce Read y lecturas completas simples de shell; caché Codex aislada por identidad de sesión/contexto/turno, evitando compartir lecturas entre subagentes. |
| `hooks/bigread_guard.py` | C en entrada; lógica reutilizada | Ficheros enormes/generados; permite lectura por rango. |
| `hooks/output_cap.py` | C en entrada; lógica reutilizada + T | Aviso posterior, no se promete ahorro retroactivo. |
| `hooks/img_redirect.py` | C + T | Idea portada en guard Codex dangerous; derivado <=768px sin fórmula de tokens Claude. |
| `hooks/_savings.py` | C + T | Logger de compatibilidad Claude conservado. Codex copia la versión neutral bin/_savings.py sobre el logger de su runtime. |
| `goldentoken.py`, `.cmd`, `install.py`, `uninstall.py` raíz | C | Instalador y compatibilidad Claude preservados; no ejecutados contra instalación activa. |
| `skills/goldentokens/SKILL.md` | Mezcla N + C | Reglas/ideas reutilizadas; archivo previo del usuario conservado. |
| `config/settings-recommended.jsonc`, `output-style-concise.md` | C | Ajustes/estilo de Claude; alternativa Codex en AGENTS. |
| `tests/test_all.py`, `test_runq.py`, `test_diff.py`, `parity.py` | N + casos C | Regresiones de CLIs y contratos de hooks; no equivalen a pruebas de consumo de un modelo. |
| `tests/bench.py`, `bench_savings.py`, `SAVINGS.md`, `RISK-TRACKING.md` | T + N | Mediciones históricas y riesgos; no se extrapolan cifras a Codex. |
| `workflows/` | Local | Ignorado por git; fuera de la distribución y no alterado. |
| `adapters/codex/` | Adaptador nuevo | Instalación, instrucciones, skill, eventos, evidencias y límites propios. |

## Equivalencias de hooks

| Idea original | Codex medium | Diferencia práctica |
|---|---|---|
| capability-guard | PreToolUse | Mismo mapa de operaciones/niveles, manifiesto separado; reconocimiento adicional de shims/paths entrecomillados. |
| shell-guard | PreToolUse shell | Misma lógica, shell instalado o indicado en tool_input.shell. |
| toolq-guard | PreToolUse shell | Mismos patrones, sin inventar un mecanismo notify de bloqueo. |
| bigread-guard | Read/read_file y cat/type/Get-Content simples | No hay un único evento Read universal en Codex. Lecturas complejas o herramientas alojadas requieren instrucciones. |
| read-guard | Igual que bigread | No hay equivalencia universal para cualquier lectura; rangos deliberados pasan. |
| output-cap | PostToolUse | Mismo aviso; usar runq antes de ejecutar para reducir salida con seguridad. |
| img-redirect | dangerous, view_image/Read | Derivado explícito y bloqueo; medium lo deja manual, igual que el nivel original. No extrapola tokens. |
| concise | AGENTS/skill | No se instala un output-style de Claude en Codex. |

No soportado: aplicar directamente settings.json/CLAUDE.md de Claude ni contabilizar visión con la fórmula de Claude. toktrack ya tiene parser Codex independiente, verificado con transcripts reales.
La existencia o confianza de un hook no demuestra ejecución: el primer launcher Windows fallaba por quoting. Se corrigió el comando registrado y se verificó con callbacks reales de un modelo en app-server local nuevo. Los subagentes de la sesión original, ya abierta antes de instalar, continuaron sin callbacks; no se afirma enforcement en esa superficie.
Los hooks son guardrails por patrones: no constituyen un límite de seguridad completo. Code mode puede propagar decisiones a llamadas anidadas en runtimes compatibles, pero debe verificarse en la superficie concreta.

Documentación oficial consultada: [hooks](https://learn.chatgpt.com/docs/hooks), [skills](https://learn.chatgpt.com/docs/build-skills), [configuración](https://learn.chatgpt.com/docs/config-file/config-reference).
