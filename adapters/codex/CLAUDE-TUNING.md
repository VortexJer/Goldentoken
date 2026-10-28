# Adaptación del ajuste claude-tuning

Origen: worktree `goldentokens-claude`, rama `claude-tuning`, cambios sin commits. Se revisaron CHANGES-claude-tuning.md, RISK-TRACKING.md, código y pruebas. El worktree de origen no se modificó. Sus 182 transcripts y 11.145 turnos son datos de Claude, no una medición de Codex. Se incorporaron las instantáneas agregadas sin contenido ni rutas; no se copió su corpus.

| Cambio de Claude | Integración aquí |
|---|---|
| _netcost compartido | Se conserva para Claude. Codex usa economics.py, con último input_tokens por respuesta y caché como subconjunto. No usa precios ni factores de Claude. |
| bigread con balance de costes | Texto solo se bloquea si supera el coste modelado de otro viaje y alternativa. Sin contexto conocido se permite. Las imágenes no se valoran en bytes/4 ni se bloquean por tamaño o repetición. |
| toolq sin deny por hábito | python-c JSON/CSV, grep y sed siguen ejecutándose con pistas limitadas. GT_TOOLQ_MODE=deny mantiene la opción explícita anterior. Las denegaciones de capability/shell siguen teniendo su propósito de nivel/corrección. |
| deduplicación | Clave por contexto, ventana de 30 min y detección de compactación Codex. Si no se puede comprobar la continuidad del contexto, permite releer. |
| output-cap | Solo shell y máximo 3 avisos por contexto; no reescribe resultados ni avisa de apply_patch/Read. |
| ctxwatch | UserPromptSubmit y systemMessage: aviso al usuario, sin additionalContext ni compactación automática. Por defecto 50/75/90% de la ventana observada; si no hay ventana, 300/500/700/900k. GT_CTXWATCH_STEPS permite umbrales explícitos. |
| ahorro neto | log(net_units=...) acepta negativos. stats distingue legacy y modelos de neto; nunca suma unidades de Claude y Codex como si fueran iguales ni las llama facturación. |
| copia estable y hooks-only | Claude usa goldentokens/hooks; Codex conserva codex-runtime. El comando global --hooks-only respeta el nivel de cada instalación y no cambia CLIs públicos, skill, instrucciones ni PATH. También se copian dependencias privadas de imagen para que la ruta estable no rompa img-redirect. |

## Modelo de coste Codex y límites

Las unidades son equivalentes de tokens de entrada; no dinero. Por defecto, factor de arrastre=1 (no se supone reutilización futura), viaje extra=último input_tokens observado+512 tokens de salida presupuestados, margen=1,5 y techo conservador de 10.000 tokens evitables. Ese techo es una hipótesis de estimación, no un límite universal del arnés. Un max_output_tokens explícito menor lo reduce. La alternativa se descuenta antes de decidir. Esto permite menos denegaciones cuando el contexto es grande o faltan datos.

Opciones explícitas: GT_CODEX_REUSE_TURNS, GT_CODEX_DENY_OUTPUT_TOKENS, GT_CODEX_NET_MARGIN, GT_CODEX_READ_CAP_TOKENS. No se adoptan GT_NET_K/GT_NET_CTX ni el 0,10/1,25 de Claude. GT_NET_OFF=1 es una salida explícita al comportamiento por economía, no el defecto. Tampoco se traslada a Codex el límite de 1.600 tokens por imagen de Claude.

Si el runtime no proporciona identidad de agente/thread, se usa un aislamiento conservador por turno para no atribuir al hijo lecturas del padre. En ese caso los contadores de pistas también se limitan por ese contexto conocido, sin prometer una identidad de agente que el arnés no suministre. Los transcripts son una interfaz de conveniencia que puede cambiar: formatos desconocidos no justifican un deny ni un cálculo de ahorro.

## Evidencia

- tests/test_claude_netcost.py:59/59 comprobaciones originales de economía Claude.
- tests/test_all.py:215/215, conservando pruebas locales, no-coautoría y fallo de webshot sin red externa.
- tests/test_codex_economics.py: uso actual frente a acumulados, caché, filtros por contexto, compactación, plazo, pistas, límites de salida, imágenes, ctxwatch y netos negativos.
- tests/test_manager.py y test_claude_installer.py: actualizaciones solo hooks y copias estables sin tocar archivos protegidos ni hooks ajenos.
- eval_live.py: modelo gpt-6-luna real y callbacks nativos. Tres comandos ejecutados, cero deny y pista toolq. Segundo prompt produce systemMessage de ctxwatch registrado como warning, no como context. Se usa un umbral diagnóstico de1 token solo en el proceso de prueba; no se cambia el umbral de producción.

El resultado agregado y sin identidades de sesión está en tuning-live-verification.json. No se afirma un nuevo ahorro monetario ni se sustituyen los resultados negativos del A/B histórico de BEHAVIOR.md. Las pruebas de comportamiento anteriores con dos deny corresponden a la política antigua; el evaluador actual exige que esos comandos se permitan.

analyze_history.py y las instantáneas siguen siendo específicos de Claude. Sus replay_hooks.py/check_changes.py/check_live.py verifican ese historial o esa instalación; no se anuncian como un replay de Codex. Aquí se usan pruebas propias de economía, gestión global y callbacks nativos, además de las baterías compartidas de Claude.
