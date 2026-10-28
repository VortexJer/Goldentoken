# Qué ocurrió al usarlo con agentes reales

Se usaron seis subagentes nativos con gpt-6-luna y razonamiento medium, sin heredar la conversación del controlador. Ninguno recibió la respuesta esperada. Había tareas de consulta, inspección visual, intentos adversariales y comparación con herramientas PowerShell. Se contrastaron respuestas con fixtures y llamadas/usage publicados en sus transcripts. También se ejecutaron turnos gpt-6-luna en un app-server local nuevo para observar callbacks nativos y repetir su verificación.

| Prueba | Observación directa |
|---|---|
| JSON y log | 98 jobs fallidos EU, máximo4978, 98 IDs correctos y causas2/1. El agente usó jsonq/grepq; encontró limitaciones del esquema y los índices. |
| Imagen | Usó img view, abrió el derivado, recortó y contó correctamente 11 puntos de detalle fino. El padre abrió y contrastó el recorte. |
| Hooks en subagente de la sesión original | python-c y lectura completa ejecutados; repetir después de instalar no cambió esa sesión. Cero callbacks locales observados para esas llamadas. |
| Primer runtime local nuevo | Seis callbacks fallidos con exit1; los comandos no quedaron bloqueados. Causa: comando Windows registrado incorrectamente para rutas con espacios. |
| Runtime local nuevo corregido | toolq-guard bloqueó python-c y bigread-guard bloqueó lectura completa. Solo jsonq llegó a ejecutarse y devolvió29. Cuatro callbacks, cero failures. |

Correcciones: launcher Windows invocable desde PowerShell y cmd; ruta relativa resuelta con workdir cuando está disponible; jsonq acepta índices, muestra esquema anidado acotado, combina --where y agrega --stats; ayuda de crop explicita x,y,ancho,alto; toktrack entiende usage Codex sin duplicar acumulados.

## Comparación de tokens publicados

Una muestra por variante, mismo modelo y tarea. Se incluyen las instrucciones y los pasos del agente, pero no el trabajo del controlador ni el coste de desarrollar/evaluar la adaptación. Son contadores de usage, no importes facturados. El input con caché es un subconjunto del input total.

| Variante | Input | Input con caché | Output | Total input+output |
|---|---:|---:|---:|---:|
| PowerShell eficiente | 81.627 | 60.928 | 2.106 | 83.733 |
| Adaptador inicial | 160.750 | 145.280 | 2.396 | 163.146 |
| Adaptador tras corregir consultas | 121.154 | 111.360 | 1.483 | 122.637 |

La corrección redujo el total frente al adaptador inicial, pero sigue un 46,46% por encima del baseline en este caso. El input sin caché pasó de 20.699 a 9.794; no se convierte eso en ahorro monetario sin precios ni un experimento de caché controlado. Las consultas directas reducen volumen, pero el descubrimiento de CLIs, llamadas adicionales y reenvío del contexto también consumen tokens.

Esto demuestra comportamiento y defectos concretos, no ahorro estadístico ni equivalencia de hooks en todas las superficies. La documentación oficial distingue hooks locales de orquestación cloud: [límites de hooks](https://learn.chatgpt.com/docs/hooks). Aquí solo se atribuye enforcement al runtime donde se observaron callbacks y bloqueos reales; no se presupone la causa de la falta de callbacks de la sesión original.

Evidencia resumida en behavior-results.json; informes, comandos, eventos y rollouts usados para verificar permanecen locales. No se publicaron sesiones ni se hicieron commits/push.
