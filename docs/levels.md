# Levels, hooks and agents

## Install — by risk level

```bash
pip install pillow numpy          # dependencies (only `img` needs them)
python goldentoken.py             # interactive level menu (ESC/ignore -> safe)
python goldentoken.py --safe      # -s  low-risk hooks only
python goldentoken.py --medium    # -m  up to MEDIUM risk (includes -s)
python goldentoken.py --dangerous # -d  everything, incl. HIGH risk (includes -m)
python goldentoken.py --stats     # -sts  estimated cumulative savings
python goldentoken.py --uninstall # remove everything
```

(If the repo is on your `PATH`, you can type `goldentoken -d` thanks to `goldentoken.cmd`.)

Running **with no flag** opens a **menu** (arrows + Enter) to pick a level; if ignored or you
press ESC, it installs **safe** by default. Each install also:
- installs a **real lock** (`capability-guard`): the AI CANNOT run operations above the level
  (e.g. `ship push` on safe/medium is **denied**, not just discouraged);
- installs the **`goldentokens` skill** that teaches the AI the catalog, stamped with the active level;
- records estimated savings (see `--stats`).

Each component activates only if its risk ≤ the chosen level. Re-running with a different level
**reconfigures** (removes what's above, adds what's below) without stacking:

| component | tier | what it does | risk |
|---|---|---|---|
| **capability-guard** | 🟢 safe | the real lock: denies operations above the installed level | none |
| **output-cap** | 🟢 safe | shell-only warning, maximum3 per context; cuts nothing | 0 degradation |
| **shell-guard** | 🟢 safe | denies high-confidence Windows shell footguns (with the fix) | low |
| **read-guard** | 🟠 medium | recent same-context duplicate only if no compaction and modeled benefit exceeds another trip | medium |
| **bigread-guard** | 🟠 medium | worthwhile large text reads; images exempt | medium |
| **toolq-guard** | 🟠 medium | bounded hints for inspection patterns; only worthwhile measured large reads denied | low |
| **ctxwatch** | 🟢 safe | warning to the user about growing context; no prompt modification | informational |
| **concise** (output-style) | 🟠 medium | trims prose; opt-in via `/output-style concise` (R4) | medium |
| **img-redirect** | 🔴 dangerous | opt-in downscale; can lose fine detail; current Codex savings unproven (R1) | high |

The old image-byte estimates are not a current savings claim. Claude and Codex have separate
context/economic models; unknown Codex context does not justify a token-saving denial.
Live hooks run from stable installed copies, not this checkout. `goldentoken --hooks-only`
updates hooks at each installed level without replacing public CLIs, skills, instructions or PATH.
Restart affected agents to load new hooks. Details: [Codex tuning](../adapters/codex/CLAUDE-TUNING.md).

`install.py` / `uninstall.py` are kept as aliases (`install.py` = medium level).

## Codex

Adaptador independiente: [adapters/codex/README.md](../adapters/codex/README.md).
Instala las mismas CLIs y guards para Codex con `python "adapters/codex/install.py" --tier medium`, sin modificar la instalación activa de Claude.
El estado neutral usa `GOLDENTOKENS_HOME` (por defecto `~/.goldentokens`); el skill y los hooks tienen configuración propia de Codex.
Consulta el [inventario](../adapters/codex/INVENTORY.md); no son consumo facturado del modelo.

## Comando global: Claude y Codex

`goldentoken` gestiona por defecto **todas las instalaciones detectadas**. Si tienes Claude y Codex, las opciones de nivel afectan a ambos:

```powershell
goldentoken --list
goldentoken --safe
goldentoken --medium
goldentoken --dangerous
goldentoken --stats
goldentoken --hooks-only
goldentoken --uninstall
```

`--stats` muestra desglose por agente/herramienta y un total de estimaciones, sin llamarlo consumo facturado. `--uninstall` elimina la integración de todos los agentes detectados, conservando configuración ajena, registros y backups.
Para elegir solo uno: `goldentoken --medium --agent codex` o `goldentoken --medium --agent claude`.
Sin opciones, el menú de nivel también aplica a todos. Se detectan los manifiestos existentes de Claude/Codex; las instalaciones en rutas personalizadas se registran en `~/.goldentokens/installations.json`. Se respetan `CLAUDE_CONFIG_DIR`, `GOLDENTOKENS_HOME` y `CODEX_HOME`. Si no hay ninguna instalación y se pide un nivel global, se crean ambas integraciones.
Los errores por instalación se muestran y devuelven exit1; no se informa éxito global si falla alguna. Los cambios de hooks requieren recarga/reinicio del agente correspondiente. `install.py` y `uninstall.py` también delegan al gestor global.
