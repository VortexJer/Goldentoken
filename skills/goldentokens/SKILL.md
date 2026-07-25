---
name: goldentokens
description: Herramientas para gastar menos tokens (imágenes, JSON, logs, código, git). Úsalas EN VEZ de escribir scripts de usar-y-tirar o volcar ficheros/imágenes enteros al contexto.
---

# goldentokens — cuándo usar cada herramienta

Herramientas CLI en `~/.claude/bin` (o `<repo>/bin`). Llámalas con `python <ruta>/bin/<tool>.py …`.
Están para **ahorrar tokens sin perder calidad**: usa la tool en vez de improvisar.

> **NIVEL INSTALADO: {{TIER}}.** No uses operaciones marcadas con un tier superior al
> instalado — el hook `capability-guard` las DENIEGA de todas formas. Reinstala con
> `goldentoken --medium`/`--dangerous` si necesitas subir el techo.

## Si vas a… → usa

| situación | herramienta | en vez de | tier |
|---|---|---|---|
| leer un render/foto grande | `img view foto.png --max 768` (crop full-res para contar detalle fino) | Read de la imagen a resolución completa | 🟢 safe |
| recortar/anotar/comparar imágenes | `img crop/grid/diff/montage` | escribir un script PIL | 🟢 safe |
| consultar un JSON/JSONL | `jsonq f.json ruta.puntos[] --where --pick` | escribir `json.load` a mano | 🟢 safe |
| leer el report.json de *sight | `sightreport` | `json.load` del report | 🟢 safe |
| ejecutar build/pytest/npm con salida enorme | `runq -- <cmd>` | volcar cientos de líneas al contexto | 🟢 safe |
| entender un fichero grande de código | `peek f.py` y luego Read por rango | Read del fichero entero | 🟢 safe |
| validar un Edit antes de emitirlo | `editpre f.py --old '...'` | Edit a ciegas → falla → releer | 🟢 safe |
| verificar rutas antes de cd/ls/cat | `pathcheck ruta…` | fallar con 'No such file' | 🟢 safe |
| leer/añadir claves .env | `envkv get/set/list` | grep/append improvisado | 🟢 safe |
| precio/context/model-id de un proveedor IA | `aiapi list openrouter` (o openai/anthropic…) | rascar HTML de docs | 🟢 safe |
| captura de una web | `webshot url --max 768` | script de screenshot | 🟢 safe |
| esperar un puerto / un run de CI | `waitfor --port` / `ci-await` | bucles urlopen / `gh run` a mano | 🟢 safe |
| recargar una skill *sight | `skillreload nombre` | matar+reinstalar+verificar a mano | 🟢 safe |
| **guardar un commit local** | `ship commit -m '…' --new-branch x` (dry-run; `--yes` para ejecutar) | git add+commit a mano | 🟠 medium |
| **deshacer el último commit local** | `ship uncommit` | `git reset --soft` a mano | 🟠 medium |
| **publicar (push)** | `ship push -m '…' --yes` | git add+commit+push a mano | 🔴 dangerous |
| **anular algo ya empujado** | `ship unpush` (revert + push, sin reescribir) | reset+force-push | 🔴 dangerous |

## Reglas
- **`ship` respeta la regla del usuario**: commit/push **solo cuando lo pida**. Todo es
  dry-run hasta `--yes`; se niega en `main`/`master` (rama primero); avisa de `.env`/binarios.
- **Encadena, no dupliques**: todo lo que produzca un PNG (`webshot`) se lee con `img view`.
- Los detalles y flags de cada tool: `python bin/<tool>.py --help`.
