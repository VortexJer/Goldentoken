---
name: goldentokens
description: Consulta JSON, logs, código, CSV, PDF e imágenes con las CLIs locales goldentokens para reducir el contenido enviado al contexto. Úsalo al inspeccionar entradas grandes o salidas verbosas.
---

Consulta primero con una herramienta específica y amplía solo si falta información.
Si las reglas goldentokens ya están en el contexto, úsalas sin releerlas; si faltan, consulta [las reglas y ejemplos](references/AGENTS.md).
Ejecuta `python "<bin>/jsonq.py" schema "archivo.json"` para descubrir JSON y luego consulta campos; no escribas `python -c` desechable para inspeccionarlo.
Usa `runq` para comandos verbosos, `peek` para estructura de archivos y `img view` seguido de una apertura visual del derivado para imágenes grandes. Recorta cuando necesites detalle.
Conserva originales y salidas completas; informa si la reducción pierde información relevante.
No conviertas los píxeles ni los contadores históricos de Claude en consumo real de Codex.
Evita rodeos: un bloqueo o una consulta adicional también cuesta contexto. Los avisos de contexto dejan la compactación o el cambio de sesión a decisión del usuario.
