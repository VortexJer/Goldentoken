# Evidencia de esta adaptación

- Proyecto: Desktop/goldentokens; rama codex-adapter; sin commits ni push en el repositorio.
- Codex CLI real: 0.164.0; `codex features list` muestra hooks stable true.
- `tests/test_codex.py`: instalación temporal con espacios, reinstalación sin duplicar bloques/hooks, preservación de configuración ajena, JSON correcto, handoff global aislado, shims PowerShell y Git Bash reales, ayuda de las CLIs, niveles y handlers de todos los guards, salida/exit code de runq, telemetría neutral y hashes Claude intactos.
- `tests/test_all.py`: 213/213 PASS. Inferencia Laya se excluye salvo --with-model; Playwright se verifica en fallo local controlado para evitar depender de red.
- `tests/test_runq.py`: 7/7 PASS; `tests/test_diff.py`: 5/5 PASS.
- Skill: quick_validate.py de skill-creator devuelve Skill is valid.
- `probe.py`: app-server real descubre skill/eventos y verifica hashes. La confianza se registró con la interfaz oficial de hooks. Es solo descubrimiento: la primera definición trusted fallaba al ejecutarse en Windows, defecto hallado y corregido con eval_live.py.
- `tests/bench_codex.py`: subprocesses reales y fixtures reproducibles; salidas completas guardadas en .goldentokens/codex-bench. Cifras en measurements.json. No hay A/B de facturación de modelo ni contador aislado de visión.
- Imagen original y derivada abiertas con view_image; la vista estándar puede redimensionar además la imagen original. Se conserva el texto y ambas figuras de este caso simple; no se extrapola a detalles finos.
- `git diff --check`: correcto. Los cambios previos del usuario y los archivos scratch se conservaron.

Los checks automáticos del contrato y sus fingerprints se registran en GATES.md. El estado de descubrimiento/trust se guarda en runtime-verification.json. El instalador mantiene las copias previas .gt-backup de configuración existente.

La segunda fase usa seis subagentes gpt-6-luna reales, turnos de modelo en app-server local y contadores usage reales de los transcripts. Ver BEHAVIOR.md para resultados positivos y negativos. eval_live.py falla si no observa dos bloqueos, consulta permitida y ausencia de callbacks fallidos. tests/test_codex_usage.py comprueba deduplicación, snapshots, subconjuntos caché/reasoning, índices JSON y filtros/agregación. Los resultados no demuestran ahorro universal ni enforcement en la sesión nativa original.

La comparación de hashes cubre configuración, CLIs y skill de Claude. Su goldentokens-savings.jsonl es telemetría mutable de sesiones Claude que estaban activas durante las pruebas, y se excluye de la inmutabilidad de instalación. Las pruebas verifican por separado que los guards y CLIs Codex registran su telemetría en su home aislado.

La política posterior de claude-tuning sustituye los deny por patrón por pistas limitadas. Ver CLAUDE-TUNING.md y tuning-live-verification.json:8 callbacks nativos sin fallos,3 comandos permitidos,0 deny y1 aviso de ctxwatch con kind=warning. El evaluador actual comprueba esa política; el ensayo histórico de dos bloqueos se conserva solo como evidencia de la fase anterior. Batería general actual:215/215; economía original Claude:59/59. Las pruebas hooks-only también protegen CLIs, skills y guías en ambos agentes.
