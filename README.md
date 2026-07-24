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

## Requisitos

Python 3.10+ con `Pillow` y `numpy` (para `img`). El resto solo usa la librería estándar.

```bash
pip install pillow numpy
```

## Estado

- [x] `img`, `jsonq`, `editpre`, `runq`, `sightreport`, `skillreload` — funcionando y probados
- [x] `shell-guard` hook — funcionando (ver `hooks/`)
- [ ] `refprep`, `ci-await` (P1 pendientes)

## Licencia

MIT (pendiente de añadir).
