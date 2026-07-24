# Registro de riesgo — items que PODRÍAN empeorar resultados

> A petición del usuario: se construyen igualmente, pero se anotan aquí para **comparar
> después** el resultado que producen AHORA (con la tool/hook activo) vs el que producían
> ANTES (sin ella). Ninguno se da por "bueno" hasta esa comparación.

Escala de riesgo de degradar la CALIDAD del resultado (no el ahorro):

| # | Item | Tier | Riesgo | Qué podría empeorar | Comportamiento ANTES (baseline a comparar) | Cómo lo mediremos |
|---|---|---|---|---|---|---|
| R1 | **img auto-downscale** (hook img_redirect) | 1 | 🔴 ALTO | Perder detalle visual fino → juzgar mal geometría/texto/defecto | Leía el render a resolución completa | Leer full vs derivado en N renders y ver si la conclusión cambia (paridad visual) |
| R2 | **output-cap** (hook) | 1 | 🟠 MEDIO-ALTO | Ocultar una línea útil de una salida | Veía la salida completa | Casos donde la info clave está en una línea podada; ¿sobrevive? |
| R3 | **read-once guard** (hook) | 1 | 🟠 MEDIO | Bloquear una relectura legítimamente necesaria | Releía libremente | Casos donde el fichero SÍ cambió o necesitaba re-mirar; ¿lo permite? |
| R4 | **concisión** (output-style Tier 3) | 3 | 🟠 MEDIO | Recortar explicación que el usuario valora | Mi verbosidad normal (~398k tok medidos) | Comparar respuestas con/sin estilo en tareas de diseño; ¿pierde claridad útil? |
| R5 | **peek** (leer esqueleto en vez del fichero) | 2 | 🟡 BAJO-MEDIO | Fiarme del esqueleto y perder un detalle del cuerpo | Leía el fichero (o rango) completo | ¿Me lleva a range-reads correctos o me hace fallar? |
| R6 | **loop-breaker** de subagentes | 1 | 🟡 BAJO | Cortar una notificación que sí hacía falta | Recibía todas las re-notificaciones | ¿Se pierde alguna señal real? |

## Bajo riesgo (no requieren comparación especial)
- Telemetría / statusline: solo mide, no cambia comportamiento.
- CLIs deterministas opt-in (peek es la excepción arriba): pathcheck, webshot, waitfor, ship,
  orquery, tabular-enrich, envkv — devuelven datos verificables; el riesgo es de correctness
  (lo cubre la batería de tests), no de degradar un juicio.

## Protocolo de decisión
1. Construir el item.
2. Batería de tests (ahorro + paridad + velocidad).
3. Para R1-R6: comparación explícita "con vs sin" en casos representativos.
4. Si tras mejorar al límite el resultado sigue siendo **mucho peor** → se reporta al usuario
   con los dos resultados lado a lado; **él decide** si se queda, se ajusta o se retira.
