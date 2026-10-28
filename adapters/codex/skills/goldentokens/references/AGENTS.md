# goldentokens para Codex

Usa las CLIs instaladas antes de volcar archivos completos al contexto.
Si estas reglas ya están en el contexto, no las releas ni cargues su copia del skill.
El instalador añade debajo la ruta absoluta real. Entrecomilla siempre las rutas.
La forma portable en PowerShell y Git Bash es `python "<bin>/jsonq.py" ...`.
Los shims `jsonq.cmd` (PowerShell/cmd) y `jsonq` (Git Bash/POSIX) funcionan si su bin está en PATH.

| Entrada o tarea | Herramienta y criterio |
|---|---|
| JSON/JSONL | `jsonq schema "archivo.json"` muestra campos anidados. Consulta `items[0]`, `--keys`, `--len`, `--pick`, `--group`; repite `--where` para AND y usa `--stats campo` para count/min/max/sum/mean. No uses scripts desechables `python -c` para inspeccionar JSON. |
| CSV | `csvq --help`, luego esquema, filtro o agregación en lugar de leer todo. |
| Código o texto largo | `peek "archivo"` para estructura; lee después un rango acotado si hace falta. |
| Buscar texto | `grepq --help` para búsquedas resumidas; `rg` con límites cuando sea suficiente. |
| Localizar símbolos | `repomap build "raíz"`, luego consulta el índice con sus subcomandos. |
| Comando con mucho output/log | `runq --last 8 -- <programa> <argumentos>`; conserva errores y el código de salida, guarda la salida completa. Para un log ya existente usa `peek`/`grepq`. |
| Imagen grande | `img view "original.png" --max 768 --out "vista.png"`, luego abre el derivado con la herramienta visual. Usa `img crop --box x,y,ancho,alto` para detalles. El original se conserva. No deduzcas ahorro de tokens a partir de píxeles. |
| PDF | `pdftext --help` y extracción de texto/páginas antes de renderizar todo. |
| Notebook | `nbstrip --help` antes de leer el JSON con outputs embebidos. |
| Edición literal | `editpre "archivo" --old "texto"` comprueba coincidencias antes de aplicar una edición. |
| Reanudar trabajo | `handoff save --text "estado y siguiente paso"`; `handoff show` al reanudar. |
| Navegador | `webshot --help`; necesita Playwright y navegador instalado. |
| Clasificación local | `decide --help`; requiere Laya y checkpoints. No descarga ni ejecuta inferencia sin necesidad. |

Comprueba `--help` para opciones no conocidas. No invoques `ship`, `skillreload`, `aiapi` ni otras operaciones externas o de instalación solo para ahorrar tokens.
Los resúmenes pueden omitir información: vuelve al original con una consulta acotada cuando la decisión dependa del detalle.
`GOLDENTOKENS_HOME` controla estado global; por defecto `~/.goldentokens`.
Los artefactos del proyecto siguen en `.goldentokens/`, y los derivados visuales en `.imgout/`.

El guard de shell es una ayuda por patrones, no una frontera de seguridad. No cubre herramientas alojadas. La documentación de Codex contempla llamadas anidadas de code mode; verifica su cobertura en la superficie concreta antes de depender de ella.
Evita relecturas de contenido idéntico y acota la salida en origen incluso cuando el guard no intervenga.
Para transcripts de Codex usa `toktrack "rollout.jsonl" --format codex`: suma usage por respuesta sin duplicar snapshots acumulados ni sumar caché como tokens adicionales. No aplica precios ni el descuento de Claude. Estos totales no atribuyen por sí solos ahorro a un archivo o herramienta.
Un deny añade otro viaje con el contexto: python-c/grep/sed se permiten con pistas limitadas, no se bloquean por hábito. Solo un ahorro estimado suficiente justifica bloquear texto; sin contexto medible se permite. `GT_TOOLQ_MODE=deny` restaura el modo estricto si se solicita.
`ctxwatch` avisa al usuario al crecer el contexto, sin inyectar el aviso al modelo ni compactar automáticamente. Considera un handoff y sesión nueva al cambiar de tarea; conserva detalles necesarios antes de compactar.
Los hooks locales requieren un runtime que los cargue y ejecute: trusted no prueba el comportamiento. Tras instalar, inicia una sesión local nueva y valida con `adapters/codex/eval_live.py`; donde no haya callbacks usa las CLIs sin afirmar intervención automática.
Reporta bytes, caracteres o tokens de un tokenizer identificado como medidas locales; solo llama consumo real a usage publicado por el proveedor.
