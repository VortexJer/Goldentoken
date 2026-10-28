# Goldentokens para Codex

La misma colección de CLIs y reglas, con instalación y eventos propios de Codex.
La política actual incorpora [claude-tuning](CLAUDE-TUNING.md): pistas limitadas, denegaciones condicionadas al coste del contexto y ctxwatch dirigido al usuario. Las pruebas históricas de BEHAVIOR.md con dos bloqueos reflejan la política anterior.
El proyecto permanece en el Desktop; no se modifica la instalación activa de Claude.

El comando principal `goldentoken` ya gestiona conjuntamente las instalaciones detectadas de Claude y Codex. `goldentoken --medium` afecta a ambas; `--agent codex` permite seleccionar solo Codex. El instalador directo descrito aquí sigue sirviendo para preparar una instancia Codex concreta y registra sus rutas para el gestor global.

Desde el repositorio, PowerShell o Git Bash:

```powershell
python "adapters/codex/install.py" --tier medium
```

Valores por defecto:

- `GOLDENTOKENS_HOME`, o `~/.goldentokens`: CLIs en bin/, estado global, manifiesto y runtime de hooks independiente del checkout.
- `CODEX_HOME`, o `~/.codex`: bloque administrado en AGENTS.md y hooks.json, preservando instrucciones y hooks ajenos.
- `~/.agents/skills/goldentokens`: skill descubrible por Codex actual; configurable con --skills-root.

Se puede usar `--home`, `--codex-home`, `--skills-root`, `--tier safe|medium|dangerous` y `--no-hooks`.
La reinstalación reemplaza solo el bloque administrado y los handlers identificados goldentokens:codex; guarda una copia .gt-backup antes de cambiar configuración existente.
No modifica PATH global ni configura credenciales ni descarga modelos o navegadores.

Invocación sin depender del PATH:

```powershell
python "~/.goldentokens/bin/jsonq.py" schema "datos.json"
& "~/.goldentokens/bin/jsonq.cmd" "datos.json" summary
```

```bash
"~/.goldentokens/bin/jsonq" "datos.json" summary
```

En Windows, los .cmd sirven para PowerShell/cmd y los shims sin extensión para Git Bash; Python directo sirve en ambos. En POSIX usa Python o el shim sh. PowerShell/Git Bash con espacios se verifican ejecutando tests/test_codex.py; POSIX no se ha ejecutado en esta máquina.

## Hooks y activación

Se verificó Codex CLI 0.164.0, con feature hooks estable y activa.
PreToolUse/PostToolUse/UserPromptSubmit se configuran en hooks.json. No se usa notify como sustituto de un guard. `systemMessage` de ctxwatch se muestra como warning al usuario; no se añade mediante additionalContext.
El nivel medium replica capability, shell, toolq, bigread, read y output-cap; dangerous añade redirección de imágenes. El código de los guards existentes se copia y reutiliza, con traducción de eventos.

Codex exige confianza de la definición exacta del hook: abre `/hooks` para revisarla y confiarla. Instalar archivos no equivale a que una sesión ya abierta los haya cargado o confiado. No se modifica la base interna de confianza.
En esta máquina se revisaron y confiaron las dos definiciones desde la interfaz oficial de hooks; el app-server confirmó `trusted` para ambas. En una instalación nueva hay que repetir la revisión.
La documentación permite un bypass de confianza por ejecución para automatización previamente revisada; no se configura como predeterminado.
Vuelve a abrir Codex si no aparece el skill o el AGENTS global. El skill se invoca como `$goldentokens`.

Los límites por herramienta, y los casos sin equivalente universal, están en [INVENTORY.md](INVENTORY.md).
El guard de lectura reconoce llamadas Read/read_file y lecturas completas simples de shell; las instrucciones cubren otros patrones. No se interpreta código shell arbitrario como si fuera un parser completo.

## Verificación y medidas

```powershell
python "tests/test_codex.py"
python "tests/bench_codex.py"
```

El benchmark ejecuta las herramientas sobre un JSON grande, un log largo y una imagen generados reproduciblemente; verifica la respuesta JSON, el error del log y la salida completa guardada. Guarda fixtures y salidas completas en .goldentokens/codex-bench/ (ignorado) y un reporte pequeño en [measurements.json](measurements.json).
Mide bytes/caracteres exactos de la salida y dimensiones/peso de PNG, no tokens facturados ni calidad visual general. El usage de esta sesión no permite aislar cada alternativa; no se inventan cifras de consumo. No incluye coste de instrucciones, razonamiento, comandos ni transporte.

El instalador toma hashes de los archivos de la instalación Claude antes/después y exige igualdad. No se han hecho commits ni push.

`python "adapters/codex/probe.py"` consulta el app-server real, sin llamar a un modelo, y guarda `runtime-verification.json` con descubrimiento del skill y estado de confianza de hooks.
La inspección visual manual del original y derivado del benchmark conservó el texto GOLDENTOKENS 42, el rectángulo azul y el círculo naranja. Es una comprobación de esta imagen simple; no demuestra paridad en detalles finos ni ahorro de tokens de visión.
Las regresiones generales usan `--with-model` para optar por inferencia Laya; por defecto verifican CLI/errores sin descargar checkpoints.

`goldentoken --hooks-only` actualiza los hooks de todos los agentes detectados a sus niveles actuales; `--agent codex` limita el refresco a Codex. No reinstala los CLIs públicos, skill, AGENTS ni PATH. Para actualizar también instrucciones/CLIs usa el instalador completo al nivel deseado.
`eval_live.py` ahora verifica la política económica: tres comandos permitidos, pista toolq y warning ctxwatch sin denegaciones innecesarias. Su umbral diagnóstico de1 token existe solo en el proceso de prueba, no en producción. El ahorro monetario no se deduce de este ensayo.

## Pruebas con agentes reales

Se lanzaron seis subagentes nativos gpt-6-luna con contextos limpios y turnos de modelo en runtimes locales nuevos. Los informes privados están en .goldentokens/behavior; el resumen verificable está en [BEHAVIOR.md](BEHAVIOR.md) y [behavior-results.json](behavior-results.json).
La prueba reveló un error del launcher Windows: una ruta de ejecutable entrecomillada no se invocaba correctamente. El instalador ahora registra una llamada PowerShell explícita, probada también desde cmd. Tras corregirlo, callbacks nativos bloquearon dos antipatrones y permitieron la consulta jsonq. Los subagentes de la sesión original siguieron sin callbacks; trusted no basta para afirmar enforcement y una sesión ya abierta no queda retroactivamente validada.

```powershell
python "tests/test_codex_usage.py"
python "adapters/codex/eval_live.py"
python "~/.goldentokens/bin/toktrack.py" "rollout.jsonl" --format codex
```

eval_live.py ejecuta un modelo real gpt-6-luna y consume tokens. Requiere login Codex existente, fixtures preparados con tests/behavioral_codex.py prepare y confianza de hooks; conserva eventos y falla si no observa los bloqueos reales. probe.py sigue siendo descubrimiento sin modelo.
toktrack Codex suma usage por respuesta una vez y usa el último snapshot acumulado solo como fallback. No suma caché ni reasoning como consumo adicional, no aplica precios y no atribuye tokens de visión por archivo.

El A/B inicial dio 83.733 tokens input+output con PowerShell y 163.146 con el adaptador; tras mejorar filtros/agregaciones de jsonq, el agente nuevo usó 122.637. Ambas variantes dieron respuestas correctas. El resultado corregido sigue usando más tokens totales en este único ejemplo; tiene menor input sin caché, pero eso no prueba menor coste monetario. No se promete ahorro universal.
