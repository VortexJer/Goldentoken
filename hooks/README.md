# Hooks

## shell-guard (PreToolUse)

Intercepta footguns de shell de Windows de **alta confianza** antes de ejecutarse y
deniega con el fix exacto, evitando el ciclo error-ruidoso → diagnóstico → reintento.

Bloquea solo lo que falla ~100% seguro:
- **Bash:** ruta Windows con backslash sin comillar (`C:\Users\...` → Git Bash colapsa los `\`).
- **PowerShell 5.1:** uso de `&&` / `||` (no soportados) → sugiere `;` o `if ($?) {}`.
- **PowerShell:** comandos Unix inexistentes (`head`, `tail`, `touch`, `which`, `sed`, `awk`).

Todo lo demás **pasa sin tocar** — no degrada la capacidad del agente. PreToolUse no
puede reescribir el comando (solo allow/deny/ask), así que deniega con la corrección en texto.

### Wiring en `~/.claude/settings.json`

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|PowerShell",
        "hooks": [
          {
            "type": "command",
            "command": "python C:\\Users\\JOAQUI~1\\Desktop\\goldentokens\\hooks\\shell_guard.py"
          }
        ]
      }
    ]
  }
}
```

> ⚠️ **Windows + rutas con espacios:** el usuario tiene un espacio en `Joaquin ERE`. En hooks,
> `cmd /c` quita las comillas exteriores y parte la ruta. Usa la **ruta corta 8.3 sin comillas**
> (`JOAQUI~1` en vez de `Joaquin ERE`), como arriba. Obtén tu ruta corta con:
> `cmd /c for %I in ("C:\Users\Joaquin ERE\Desktop\goldentokens") do @echo %~sI`

### Probar sin instalar

```bash
echo '{"tool_name":"PowerShell","tool_input":{"command":"cd x && ls"}}' | python hooks/shell_guard.py
# -> deny con la sugerencia de usar ';'
```
