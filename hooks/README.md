# Hooks

## shell-guard (PreToolUse)

Intercepts **high-confidence** Windows shell footguns before they execute and
denies with the exact fix, avoiding the noisy-error → diagnosis → retry cycle.

Blocks only what fails ~100% reliably:
- **Bash:** unquoted Windows path with backslash (`C:\Users\...` → Git Bash collapses the `\`).
- **PowerShell 5.1:** use of `&&` / `||` (unsupported) → suggests `;` or `if ($?) {}`.
- **PowerShell:** nonexistent Unix commands (`head`, `tail`, `touch`, `which`, `sed`, `awk`).

Everything else **passes through untouched** — it doesn't degrade the agent's capability. PreToolUse
cannot rewrite the command (only allow/deny/ask), so it denies with the correction in the text.

### Wiring in `~/.claude/settings.json`

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|PowerShell",
        "hooks": [
          {
            "type": "command",
            "command": "python C:\\Users\\JANEDO~1\\Desktop\\goldentokens\\hooks\\shell_guard.py"
          }
        ]
      }
    ]
  }
}
```

> ⚠️ **Windows + paths with spaces:** if your user name has a space, such as `Jane Doe`, watch out. In hooks,
> `cmd /c` strips the outer quotes and splits the path. Use the **short 8.3 path without quotes**
> (`JANEDO~1` instead of `Jane Doe`), as shown above. Get your short path with:
> `cmd /c for %I in ("C:\Users\Jane Doe\Desktop\goldentokens") do @echo %~sI`

### Testing without installing

```bash
echo '{"tool_name":"PowerShell","tool_input":{"command":"cd x && ls"}}' | python hooks/shell_guard.py
# -> deny with the suggestion to use ';'
```
