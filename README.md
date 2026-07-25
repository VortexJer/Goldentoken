# goldentokens

**Herramientas y configuración para que un agente de IA (Claude Code) gaste muchos menos tokens — sin degradar la calidad de sus respuestas.**

Nacido de una auditoría multi-agente sobre uso real de Claude Code (50+ subagentes sobre 47 transcripts). El hallazgo que lo motiva todo:

> **~88% de los tokens de una sesión de modelado 3D se van en LEER IMÁGENES** (renders y fotos de referencia a resolución completa, ~110k tokens cada una). No es el texto, ni la configuración, ni la verbosidad — es la visión.

`goldentokens` ataca ese gasto y los patrones de improvisación recurrente que lo rodean, con un puñado de CLIs pequeños y deterministas que el agente llama en vez de reescribir código de usar-y-tirar.

---

## Las herramientas (`bin/`)

| Tool | Qué hace | Por qué ahorra |
|---|---|---|
| **`img`** 🔴 | Inspección barata de imágenes: `view` (downscale + dedup por **hash de contenido**), `crop`, `grid` (regla en coords originales), `montage`, `sheet`, `diff` (métricas). | Leer un derivado de ≤768px cuesta ~2-5k tok en vez de ~110k. **El mayor ahorro del proyecto.** |
| **`jsonq`** | Consultas JSON/JSONL por ruta (`parts[].name`), `--where`, `--pick`, `schema`. Reemplaza `jq` (no instalado). | Evita reescribir `json.load` a mano (medido: 240+ veces). |
| **`editpre`** | Preflight de un `Edit`: valida `old_string` y devuelve los **bytes exactos on-disk** (arregla comillas cp1252, guiones, CRLF). | Evita el ciclo Edit-falla → releer fichero entero → reintentar. |
| **`runq`** | Ejecuta un comando y poda su salida verbosa **conservando siempre los errores** + últimas N líneas. | Evita volcar cientos de líneas de `build`/`pytest`/`npm` al contexto. |
| **`sightreport`** | Lee el `report.json` de las herramientas *sight (autodescubre el más reciente); tabla compacta solo WARN/FAIL. | Evita reescribir `json.load` del report (medido: 83 veces en 19 sesiones). |
| **`skillreload`** | Recarga una skill *sight tras editarla: mata proceso + `pip --force-reinstall` + verifica import, en un comando. | Elimina un ritual de 3 comandos por reload. |

Diseño clave de `img view --hash`: deduplica por **hash del contenido, no por nombre de fichero**. Un render regenerado con el mismo nombre NO es un duplicado; solo salta las lecturas de contenido byte-idéntico.

### Uso

```bash
python bin/img.py view render.png --max 512          # miniatura barata
python bin/img.py view render.png --hash              # 'UNCHANGED' si no cambió
python bin/img.py crop render.png --box 300,300,300,350 --zoom 2
python bin/img.py grid render.png --step 100 --major 500 --label
python bin/img.py diff a.png b.png --align silhouette
python bin/jsonq.py report.json 'validation.errors' --len
python bin/editpre.py file.js --old 'const x = "hola"'
python bin/runq.py --last 8 -- pytest -q
```

Todas aceptan rutas estilo Windows y estilo Git-Bash (`/c/Users/...`).

---

## Configuración recomendada (`config/`)

Claves de `settings.json` **verificadas contra la documentación oficial** que reducen la huella de contexto. Ver `config/settings-recommended.jsonc` (con notas de qué es real, qué está refutado y el trade-off de cada una).

## Hooks (`hooks/`)

`shell-guard` (PreToolUse) intercepta los errores de shell más caros de Windows antes de ejecutarse. Opcional; ver `hooks/README.md`.

## Workflows (`workflows/`)

Los scripts de workflow multi-agente que generaron la auditoría. Reutilizables para re-auditar cualquier entorno.

---

## Instalación — por nivel de riesgo

```bash
pip install pillow numpy          # dependencias (solo las necesita `img`)
python goldentoken.py             # menú interactivo de nivel (ESC/ignorar -> safe)
python goldentoken.py --safe      # -s  solo hooks de riesgo BAJO
python goldentoken.py --medium    # -m  hasta riesgo MEDIO (incluye -s)
python goldentoken.py --dangerous # -d  TODO, incl. riesgo ALTO (incluye -m)
python goldentoken.py --stats     # -sts  ahorro estimado acumulado
python goldentoken.py --uninstall # quita todo
```

(Si el repo está en el `PATH`, puedes teclear `goldentoken -d` gracias a `goldentoken.cmd`.)

Ejecutar **sin flag** abre un **menú** (flechas + Enter) para elegir nivel; si se ignora o
se pulsa ESC, instala **safe** de serie. Cada instalación además:
- instala un **candado real** (`capability-guard`): la IA NO puede ejecutar operaciones por
  encima del nivel (p.ej. `ship push` en safe/medium queda **denegado**, no solo desaconsejado);
- instala la **skill `goldentokens`** que enseña a la IA el catálogo, marcada con el nivel activo;
- registra el ahorro estimado (lo ves con `--stats`).

Cada componente se activa solo si su riesgo ≤ el nivel elegido. Reejecutar con otro nivel
**reconfigura** (quita lo que sobra, añade lo que falta) sin acumular:

| componente | tier | qué hace | riesgo |
|---|---|---|---|
| **output-cap** | 🟢 safe | avisa de salidas enormes (no corta nada) | 0 degradación |
| **shell-guard** | 🟢 safe | deniega footguns de shell Windows (alta confianza, con el fix) | bajo |
| **read-guard** | 🟠 medium | bloquea releer un fichero de contenido idéntico (R3) | medio |
| **conciso** (output-style) | 🟠 medium | recorta prosa; opt-in vía `/output-style conciso` (R4) | medio |
| **img-redirect** | 🔴 dangerous | auto-downscale de imágenes: **el mayor ahorro** pero puede perder detalle fino (R1) | alto |

**Nota honesta:** el gran ahorro de tokens (imágenes, ~88% del gasto real) vive en el hook
`img-redirect`, que es el único **dangerous**. En `--safe`/`--medium` los hooks apenas
comprimen imágenes automáticamente — pero el CLI `img` sigue disponible para llamarlo a mano
en cualquier nivel. El instalador usa **rutas cortas 8.3 sin comillas** (inmunes a espacios),
hace backup de tu `settings.json`, escribe un manifiesto y **no pisa tus otros hooks**
(p.ej. globalcontext). Reinicia Claude Code tras instalar.

`install.py` / `uninstall.py` se conservan como alias (`install.py` = nivel medio).

## Ahorro medido

`tests/bench_savings.py` mide el ahorro de tokens **localmente, sin gastar tokens de IA**
(fórmula oficial `w·h/750` para imágenes; ratio de bytes para texto). Resumen:

| herramienta | ahorro medio |
|---|---:|
| read-guard / jsonq / sightreport / editpre | **99–100%** (slice/dedup de algo grande) |
| runq | **95%** (poda logs verbosos, conserva errores) |
| img view 768px | **90%** (77% render pequeño → 96% foto de móvil) |
| peek | **59%** (esqueleto; conserva todas las firmas) |

Detalle y método honesto en `tests/SAVINGS.md`. La calidad (misma conclusión que sin la
tool) se cubre aparte en `RISK-TRACKING.md` (paridad determinista + stress con subagentes).

## Estado

- [x] 16 CLIs: `img`, `jsonq`, `editpre`, `runq`, `sightreport`, `skillreload`, `peek`,
      `pathcheck`, `envkv`, `toktrack`, `refprep`, `waitfor`, `ci-await`, **`ship`**,
      **`aiapi`**, **`webshot`** — funcionando y probados (**145/145**)
- [x] hooks `shell-guard`, `img-redirect`, `read-guard`, `output-cap` — funcionando y cableados
- [x] instalador / desinstalador por nivel de riesgo (`goldentoken.py`) — probados
- [x] ahorro medido (`tests/SAVINGS.md`) y paridad de calidad (`RISK-TRACKING.md`)

**Nuevos (del catálogo del audit):**
- **`ship`** — `commit`/`push` + sus contrarios `uncommit`/`unpush`, todo **dry-run por
  defecto** (exige `--yes`), se niega en `main`/`master`, guard de `.env`/binarios, pie de
  co-autoría. Respeta la regla "commit solo cuando se pida".
- **`aiapi`** — catálogo de modelos/precios de cualquier proveedor de IA (openrouter/openai/
  anthropic/groq/together) por su **API oficial**, no rascando HTML. Solo stdlib.
- **`webshot`** — captura de web con playwright, lista para leer barata con `img`.

Descartados del catálogo (decisión del usuario): `refspec`, `tabular-enrich`,
`solidsight validate` (esta última por la regla "solidsight no se toca").

## Licencia

MIT (pendiente de añadir).
