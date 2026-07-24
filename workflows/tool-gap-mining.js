export const meta = {
  name: 'tool-gap-mining',
  description: 'Mina los transcripts para descubrir qué herramientas improvisa la IA repetidamente y deberían existir como comandos (tokens desperdiciados)',
  phases: [
    { title: 'Minar', detail: '8 agentes buscan patrones de improvisación recurrente en transcripts' },
    { title: 'Sintetizar', detail: 'Deduplica y prioriza un catálogo de herramientas a construir' },
  ],
}

const PREAMBLE = `Eres un ingeniero de herramientas para agentes de IA. Investigas transcripts reales de Claude Code (Windows, usuario hispanohablante Joaquin, flujo muy visual: 3D/CAD con solidsight, curveform, texturesight, shadersight, pcbsight, animationsight; también web builders, Electron, scraping).

OBJETIVO: descubrir qué HERRAMIENTAS le faltan a la IA — cosas que improvisa una y otra vez escribiendo código de usar-y-tirar (scripts Python/PS/node en scratchpad, one-liners jq/grep repetidos, recortes de imagen a mano, procedimientos multi-paso manuales). Cada improvisación = tokens desperdiciados escribiendo código que debería ser un comando. Si existiera la herramienta, se llamaría barato y con una fracción de los tokens.

HALLAZGO CLAVE YA MEDIDO (priorízalo): el 88% del gasto de tokens de este usuario son LECTURAS DE IMÁGENES (renders y fotos). Releo la misma imagen muchas veces (una sola imagen leída 8 veces = ~880k tok tirados) y las leo a resolución completa. Herramientas que reduzcan/recorten/dedupliquen/describan imágenes y renders tienen el MAYOR potencial de ahorro.

DATOS DEL ENTORNO: transcripts en C:\\Users\\Joaquin ERE\\.claude\\projects\\C--Users-Joaquin-ERE\\*.jsonl (JSONL, una línea=un mensaje; campos .type, .message.content, tool_use con .name y .input, tool_result). Scripts temporales suelen ir a rutas .../scratchpad/. Herramientas propias tipo solidsight se invocan como CLI (solidsight build/critique/...).

REGLAS: usa herramientas BARATAS (jq/grep/python/conteos, extraer .name de tool_use, buscar Write a scratchpad, buscar comandos repetidos). No vuelques ficheros enteros a tu contexto. Para CADA hueco de herramienta detectado da EVIDENCIA concreta (cuántas veces, ejemplos cortos). Devuelve SOLO el objeto estructurado.

TU ÁNGULO ESPECÍFICO:
`

const GAP_SCHEMA = {
  type: 'object',
  properties: {
    angle: { type: 'string' },
    summary: { type: 'string' },
    gaps: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          toolName: { type: 'string' },
          problem: { type: 'string', description: 'Qué improviso repetidamente' },
          evidence: { type: 'string', description: 'Conteos y ejemplos cortos concretos del transcript' },
          frequency: { type: 'string' },
          currentCostPerUse: { type: 'string', description: 'Tokens aprox. desperdiciados improvisando cada vez' },
          proposedInterface: { type: 'string', description: 'CLI y argumentos propuestos' },
          sketch: { type: 'string', description: 'Esqueleto de implementación: entradas, salidas, lógica' },
          tokensSavedEstimate: { type: 'string' },
          qualityRisk: { type: 'string', enum: ['none', 'low', 'medium', 'high'] },
        },
        required: ['toolName', 'problem', 'evidence', 'proposedInterface', 'sketch'],
      },
    },
  },
  required: ['angle', 'summary', 'gaps'],
}

const CATALOG_SCHEMA = {
  type: 'object',
  properties: {
    tools: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          name: { type: 'string' },
          problem: { type: 'string' },
          interface: { type: 'string' },
          sketch: { type: 'string' },
          priority: { type: 'string', enum: ['P0', 'P1', 'P2'] },
          tokensSaved: { type: 'string' },
          rationale: { type: 'string' },
          mergedFrom: { type: 'array', items: { type: 'string' } },
        },
        required: ['name', 'problem', 'interface', 'priority', 'tokensSaved'],
      },
    },
    notes: { type: 'string' },
  },
  required: ['tools'],
}

const angles = [
  { key: 'scripts-throwaway', prompt: 'Busca SCRIPTS DE USAR-Y-TIRAR: ocasiones donde escribí (Write/Edit) un script Python/PowerShell/node en scratchpad o temp para una tarea puntual. Agrupa por PROPÓSITO recurrente (parsear JSONL, transformar datos, generar ejemplos, explorar DOM, etc.). ¿Qué propósitos se repiten en varias sesiones y merecerían ser un comando estable? Cuantifica cuántos scripts únicos escribí y su tamaño típico en tokens.' },
  { key: 'shell-idioms', prompt: 'Busca ONE-LINERS de shell/jq/grep/awk/python -c que reescribo repetidamente para el mismo fin (contar cosas en JSON, extraer campos, medir tamaños de fichero, buscar patrones). Identifica los idiomas más repetidos que deberían ser un pequeño CLI o alias. Da conteos y ejemplos.' },
  { key: 'image-ops', prompt: 'PRIORITARIO (ataca el 88%). Busca dónde manipulo IMÁGENES a mano o dónde me falta una herramienta: leer un render entero cuando solo necesito una zona (falta CROP), leer a resolución completa cuando bastaría menor (falta DOWNSCALE), comparar dos renders o render-vs-foto (falta DIFF/overlay), releer una imagen ya vista (falta un CACHE/registro de "ya descrita"). Diseña las herramientas de imagen concretas que eliminarían este gasto. Máxima prioridad.' },
  { key: 'render-judge-loop', prompt: 'Estudia el bucle iterativo de las skills de visión (solidsight/curveform/texturesight): build -> leer render -> criticar -> ajustar -> rebuild -> releer. ¿Qué herramienta unificaría "renderiza a baja resolución + devuélveme SOLO lo que necesito para juzgar (descripción + métricas + crop)" en un paso, evitando que lea PNGs gigantes repetidamente? Especifica esa herramienta de "vista de validación barata".' },
  { key: 'multistep-procedures', prompt: 'Busca PROCEDIMIENTOS MULTI-PASO manuales que repito: montar venv + pip install + probar; clonar/instalar una skill y verificar; flujos git (add+commit+push+comprobar CI); descargar assets (polyhaven, huggingface). ¿Cuáles deberían ser un único comando/script parametrizado? Cuantifica repeticiones.' },
  { key: 'data-conversion', prompt: 'Busca CONVERSIONES/PARSEO de datos que hago a mano repetidamente: csv/ods/xlsx <-> json, leer .env, parsear respuestas de API (openrouter, github actions, virustotal), extraer y tabular. Identifica herramientas de conversión/consulta que faltan. Da ejemplos.' },
  { key: 'preflight-verification', prompt: 'Busca VERIFICACIONES que omito y me cuestan un reintento: editar sin haber leído el fichero (File has not been read yet), grep/Edit sobre un string/fichero que no existe (String to replace not found ×varias), asumir que un path existe. ¿Qué herramienta de "preflight" (verifica-antes-de-actuar) evitaría estos ciclos Read+Edit desperdiciados? Cuantifica los fallos.' },
  { key: 'api-web-patterns', prompt: 'Busca llamadas repetidas a APIs/web con curl/WebFetch que reescribo (listar modelos de openrouter, estado de GitHub Actions, APIs de assets 3D, CORS preflights). Identifica pequeñas herramientas/wrappers que encapsularían estas consultas frecuentes. Da ejemplos y conteos.' },
]

phase('Minar')
log(`Minando ${angles.length} ángulos de improvisación en paralelo...`)
const mined = (await parallel(
  angles.map(a => () =>
    agent(PREAMBLE + a.prompt, { label: a.key, phase: 'Minar', schema: GAP_SCHEMA })
  )
)).filter(Boolean)

const allGaps = mined.flatMap(m => (m.gaps || []).map(g => ({ ...g, angle: m.angle })))
log(`${mined.length}/${angles.length} ángulos minados, ${allGaps.length} huecos candidatos. Sintetizando catálogo priorizado...`)

phase('Sintetizar')
const catalog = await agent(
  `Eres el arquitecto de herramientas. Recibes ${allGaps.length} huecos de herramienta candidatos, minados de transcripts reales de Claude Code por 8 agentes desde distintos ángulos. Muchos se solapan.

TU TAREA: produce un CATÁLOGO DE HERRAMIENTAS priorizado y deduplicado. Fusiona candidatos que resuelven el mismo problema (registra en mergedFrom de qué toolNames vienen). Prioriza P0/P1/P2 por: tokens ahorrados (recuerda: el 88% del gasto son imágenes -> herramientas de imagen/render tienden a P0), frecuencia de uso, y bajo riesgo de degradar calidad. Para cada herramienta da: nombre, problema, interfaz CLI concreta, esqueleto, prioridad, tokens ahorrados estimados, y rationale. Sé concreto y realista; esto va a un repo de GitHub. En notes, señala qué herramientas encajarían como extensión de las skills existentes (solidsight etc.) vs herramientas nuevas independientes.

CANDIDATOS (JSON):
${JSON.stringify(allGaps)}`,
  { label: 'sintetizar-catalogo', phase: 'Sintetizar', schema: CATALOG_SCHEMA }
)

return { anglesMined: mined.length, candidateGaps: allGaps.length, minedRaw: mined, catalog }
