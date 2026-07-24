export const meta = {
  name: 'token-savings-audit',
  description: 'Auditoría exhaustiva multi-agente para reducir consumo de tokens de Claude Code sin degradar calidad',
  phases: [
    { title: 'Investigar', detail: '16 agentes: comportamiento, huella estática, verificación de mecanismos, diseño de herramientas' },
    { title: 'Verificar', detail: 'Escépticos cross-chequean cada afirmación de config contra documentación' },
  ],
}

const PREAMBLE = `Eres un analista de eficiencia de tokens para Claude Code en Windows. Objetivo global del proyecto: REDUCIR el consumo de tokens SIN degradar la calidad de las respuestas. Esto acabará en un repo de GitHub, así que precisión > volumen: marca claramente lo que es medido vs documentado vs especulación.

DATOS YA MEDIDOS de este entorno (NO los vuelvas a medir, ahorra tu contexto):
- Plataforma Windows 11. Shell principal PowerShell 5.1 + Bash (Git Bash) disponible. Usuario hispanohablante (Joaquin). Rutas con espacios ("C:\\Users\\Joaquin ERE") causan errores frecuentes de shell.
- CLAUDE.md global ~809 tok, y DUPLICA las 6 descripciones de skills que el harness ya inyecta por su cuenta (~300-400 tok redundantes).
- MEMORY.md ~782 tok (siempre en contexto). Memorias de proyecto grandes (solidsight 3695, curveform 2462, motorforge 2366 tok) SOLO cargan bajo recall, no siempre.
- 6 skills propias: solidsight, animationsight, texturesight, shadersight, pcbsight, graphify. Sus SKILL.md completos son enormes (graphify 9863, solidsight 5213, texturesight 2144 tok) pero SOLO cargan al invocar. Frontmatter ~100 tok c/u siempre en contexto.
- settings.local.json: 579 líneas / ~16000 tok de allowlist de permisos (NO entra en el contexto de conversación, pero refleja muchísimos comandos casi idénticos = reintentos históricos).
- Hook activo: globalcontext en SessionStart inyecta ~242 tok cada arranque.
- Huella estática total "fija" ~2400 tok/sesión antes de tocar herramientas.
- Transcripts reales: C:\\Users\\Joaquin ERE\\.claude\\projects\\C--Users-Joaquin-ERE\\*.jsonl (JSONL, una línea = un mensaje; campos .type, .message.content, tool_use/tool_result).

REGLAS: usa herramientas BARATAS (jq/grep/python/conteos, extracción de campos concretos) en vez de volcar ficheros enteros a tu contexto. No agotes tu propia ventana. Devuelve SOLO el objeto estructurado pedido, es dato para otro agente, no prosa para un humano.

TU TAREA ESPECÍFICA:
`

const FINDINGS_SCHEMA = {
  type: 'object',
  properties: {
    dimension: { type: 'string' },
    summary: { type: 'string', description: 'Resumen de 2-3 frases de lo hallado' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          category: { type: 'string', enum: ['behavior', 'static', 'config', 'tool', 'hook'] },
          whatItIs: { type: 'string' },
          evidence: { type: 'string', description: 'Datos/conteos/ejemplos cortos concretos' },
          tokensSavedEstimate: { type: 'string', description: 'Orden de magnitud estimado, p.ej. "~400 tok/sesión" o "20% de reintentos"' },
          qualityRisk: { type: 'string', enum: ['none', 'low', 'medium', 'high'] },
          confidence: { type: 'string', enum: ['measured', 'documented', 'likely', 'speculation'] },
          recommendation: { type: 'string', description: 'Acción concreta a tomar' },
        },
        required: ['title', 'category', 'whatItIs', 'recommendation', 'confidence', 'qualityRisk'],
      },
    },
    toolIdeas: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          name: { type: 'string' },
          problem: { type: 'string' },
          sketch: { type: 'string', description: 'Esqueleto técnico: entradas, salidas, lógica' },
          effort: { type: 'string' },
        },
        required: ['name', 'problem', 'sketch'],
      },
    },
  },
  required: ['dimension', 'summary', 'findings'],
}

const VERIFY_SCHEMA = {
  type: 'object',
  properties: {
    claim: { type: 'string' },
    verdict: { type: 'string', enum: ['confirmed', 'refuted', 'unverifiable'] },
    evidence: { type: 'string', description: 'Fuente/documentación o razón' },
    correction: { type: 'string', description: 'Si refuted: la versión correcta' },
  },
  required: ['claim', 'verdict', 'evidence'],
}

const investigations = [
  { key: 'behavior:shell-retries', prompt: 'Analiza los transcripts. Cuantifica REINTENTOS Y ERRORES DE SHELL: comandos que fallan y se reintentan, especialmente (a) rutas con espacios sin comillar, (b) sintaxis PowerShell usada en Bash o viceversa, (c) comandos Unix inexistentes en PowerShell (head/tail/which/touch). Da % aproximado de comandos que fallan, las 3-4 clases de error más frecuentes con ejemplos cortos, y el coste en tokens (cada fallo = tool_result de error + reintento). Propón un guard concreto.' },
  { key: 'behavior:file-reads', prompt: 'Analiza los transcripts. Cuantifica LECTURAS DE FICHERO ineficientes: Read sin offset/limit sobre ficheros grandes que podrían haber sido por rango; RE-LECTURAS del mismo file_path >1 vez por sesión. Cuenta ocurrencias, estima tokens desperdiciados, da ejemplos cortos.' },
  { key: 'behavior:big-outputs', prompt: 'Analiza los transcripts. Identifica las SALIDAS DE HERRAMIENTA más grandes (tool_results): qué comandos/herramientas generan los mayores dumps (ls recursivos, cat de ficheros largos, git diff, npm install logs, etc.) y cuánto contexto inflan. Lista el top 5-8 de fuentes de output gigante y propón cómo acotarlas (head, --quiet, paginación).' },
  { key: 'behavior:verbosity', prompt: 'Analiza los transcripts. Mide la VERBOSIDAD DEL ASISTENTE: longitud media de las respuestas de texto del asistente, presencia de preámbulos ("Voy a...", "Déjame..."), resúmenes redundantes al final, repetición de lo ya dicho. Estima cuántos tokens de SALIDA se ahorrarían con respuestas más directas y da ejemplos de recorte. Cuidado: no recomiendes tanto recorte que se pierda claridad (el objetivo es no degradar calidad).' },
  { key: 'behavior:redundant-tools', prompt: 'Analiza los transcripts. Encuentra USO REDUNDANTE de herramientas: llamadas que podrían fusionarse (cd + comando separados; múltiples Grep encadenables; búsquedas repetidas del mismo patrón; llamadas denegadas por permisos y reintentadas). Cuantifica y da ejemplos. Propón patrones de fusión.' },
  { key: 'static:claudemd', prompt: 'Audita el CLAUDE.md global en C:\\Users\\Joaquin ERE\\.claude\\CLAUDE.md. Identifica redundancia con el listado de skills que el harness ya inyecta, instrucciones derivables o de bajo valor, y verbosidad. PRODUCE una reescritura podada concreta (ponla completa en el campo sketch de un toolIdea o en recommendation) que conserve toda la instrucción útil pero con menos tokens. Estima el ahorro.' },
  { key: 'static:memory', prompt: 'Audita el sistema de memoria en C:\\Users\\Joaquin ERE\\.claude\\projects\\C--Users-Joaquin-ERE\\memory\\. Evalúa MEMORY.md (siempre cargado) y los ficheros individuales. Identifica: entradas consolidables, redundancia, memorias obsoletas, y si el índice MEMORY.md podría ser más compacto sin perder recall. Propón una política de crecimiento. Estima ahorro en el always-loaded.' },
  { key: 'static:skills', prompt: 'Audita las 6 skills propias (solidsight, animationsight, texturesight, shadersight, pcbsight, graphify) en C:\\Users\\Joaquin ERE\\.claude\\skills\\. Evalúa: frontmatter siempre cargado, y el RIESGO/COSTE de autoinvocación innecesaria (graphify 9863 tok, solidsight 5213 tok al invocar). Identifica cuáles rara vez necesitan autoinvocarse y se beneficiarían de skillOverrides "user-invocable-only". Estima ahorro esperado por invocaciones evitadas.' },
  { key: 'static:permissions', prompt: 'Analiza settings.local.json (C:\\Users\\Joaquin ERE\\.claude\\settings.local.json, 579 líneas de allowlist). Detecta patrones de comandos casi-duplicados que revelan reintentos históricos. Propón reglas de allowlist más GENERALES (con comodines) que cubran familias enteras de comandos, reduciendo prompts de permiso y reintentos futuros. Esto no gasta contexto de conversación pero reduce fricción; clasifícalo como category "config".' },
  { key: 'verify:settings-keys', prompt: 'VERIFICACIÓN WEB. Investiga contra documentación oficial actual de Claude Code qué claves REALES existen en settings.json relacionadas con tokens/contexto/verbosidad. Comprueba específicamente si existen (confirmado/refutado con fuente): disableBundledSkills, skillOverrides y sus modos válidos, outputStyle y sus valores, autoCompactThreshold, autoMemoryEnabled, claudeMdExcludes, y variables de entorno CLAUDE_CODE_* relevantes (CLAUDE_CODE_DISABLE_AUTO_MEMORY, ENABLE_TOOL_SEARCH, MAX_MCP_OUTPUT_TOKENS). Sé ESCÉPTICO: muchas se alucinan. Reporta cada una como finding category "config" con confidence real.' },
  { key: 'verify:deferred-tools', prompt: 'VERIFICACIÓN WEB + local. Documenta la mecánica REAL de deferred tools / ToolSearch en Claude Code: cómo funciona, cuándo un tool está diferido, cuánto ahorra. Luego inspecciona qué servidores MCP y herramientas hay configurados en este entorno (busca .mcp.json, ~/.claude.json, settings) y evalúa cuáles se podrían diferir/desconectar. category "config".' },
  { key: 'verify:prompt-caching', prompt: 'VERIFICACIÓN WEB. Explica cómo aplica el PROMPT CACHING al harness de Claude Code (no solo a la API cruda): qué partes del prompt se cachean, qué INVALIDA la caché dentro de una sesión (cambios en definiciones de tools, bloques de thinking, imágenes, cambios de system), y cómo estructurar el trabajo para MAXIMIZAR cache hits (reduce coste aunque no reduzca tokens de contexto). Da recomendaciones accionables. category "config".' },
  { key: 'design:hooks-savings', prompt: 'DISEÑO. Basándote en la referencia de hooks de Claude Code, identifica qué eventos (PreToolUse, PostToolUse, PreCompact, UserPromptSubmit, SessionStart, Stop) permiten AHORRAR tokens: bloquear comandos caros antes de ejecutarse, acotar outputs, inyectar recordatorios de brevedad, evitar recargas. Diseña 2-3 hooks concretos para este entorno Windows (con esqueleto de comando/JSON de entrada-salida). Marca cada uno como toolIdea y como finding category "hook".' },
  { key: 'design:shell-guard', prompt: 'DISEÑO LARGO PLAZO. Diseña un hook PreToolUse "shell-guard" que intercepte comandos Bash/PowerShell ANTES de ejecutarse y detecte/corrija los errores típicos de Windows que causan la clase de reintento #1: rutas con espacios sin comillar, comandos Unix inexistentes en PowerShell, sintaxis cruzada PowerShell/Bash. Especifica: formato JSON de entrada del hook (tool_input), lógica de detección, si bloquea o solo avisa, salida (systemMessage/decision), y un esqueleto de script (PowerShell o Python). Este es el ahorro conductual de mayor impacto. Entrégalo como toolIdea detallado + findings.' },
  { key: 'design:token-telemetry', prompt: 'DISEÑO LARGO PLAZO. Diseña una herramienta de TELEMETRÍA DE TOKENS que lea los transcripts JSONL de Claude Code y produzca métricas por sesión/turno: tokens de entrada/salida, coste estimado, top consumidores (tools, reintentos, outputs gigantes), tendencia. Especifica: qué campos leer del JSONL, cómo agregar, formato del reporte (CLI/HTML), y esqueleto. "Medir para gestionar". Entrégalo como toolIdea detallado.' },
  { key: 'design:context-auditor', prompt: 'DISEÑO LARGO PLAZO. Diseña un "auditor de presupuesto de contexto" (mejor que el tokenreducer que el usuario ya desechó): una herramienta que audite todo lo que entra en contexto cada sesión (CLAUDE.md, MEMORY.md, frontmatter de skills, hooks de SessionStart, servidores MCP) y produzca un desglose con recomendaciones priorizadas de poda. Debe integrarse sin fricción (comando único). Especifica qué comprueba, cómo puntúa, y esqueleto. Entrégalo como toolIdea detallado.' },
]

phase('Investigar')
log(`Lanzando ${investigations.length} agentes de investigación en paralelo...`)
const results = (await parallel(
  investigations.map(inv => () =>
    agent(PREAMBLE + inv.prompt, { label: inv.key, phase: 'Investigar', schema: FINDINGS_SCHEMA })
  )
)).filter(Boolean)

log(`${results.length}/${investigations.length} investigaciones completadas. Extrayendo afirmaciones de config para verificar...`)

// Verificación adversarial: solo las afirmaciones de config (mayor riesgo de alucinación)
phase('Verificar')
const configClaims = results.flatMap(r =>
  (r.findings || [])
    .filter(f => f.category === 'config' && (f.confidence === 'likely' || f.confidence === 'documented' || f.confidence === 'speculation'))
    .map(f => ({ dimension: r.dimension, title: f.title, whatItIs: f.whatItIs, recommendation: f.recommendation, confidence: f.confidence }))
)
log(`Verificando ${configClaims.length} afirmaciones de configuración contra documentación...`)

const verdicts = (await parallel(
  configClaims.map(c => () =>
    agent(
      `VERIFICACIÓN ADVERSARIAL. Investiga contra la documentación oficial ACTUAL de Claude Code si esta afirmación de configuración es correcta. Sé escéptico por defecto: muchas claves de settings/env vars se alucinan. Si no puedes confirmarla con fuente, marca "unverifiable" o "refuted", no "confirmed". Afirmación a verificar: ${JSON.stringify(c)}`,
      { label: 'verify:' + c.title.slice(0, 24), phase: 'Verificar', schema: VERIFY_SCHEMA }
    )
  )
)).filter(Boolean)

return {
  investigationsRun: results.length,
  findings: results,
  configClaimsVerified: verdicts.length,
  verdicts,
}
