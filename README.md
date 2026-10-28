# goldentokens

**Small CLIs and integrations for Claude Code and Codex to query large inputs and keep tool output compact.**

Born from a multi-agent audit of real Claude Code usage (50+ subagents over 47 transcripts). The finding that drives everything:

> The newer Claude-history analysis (182 transcripts, 11,145 turns) estimates that large contexts dominate cost: turns with at least 400k context account for 59% of its modeled cost. These are Claude estimates, not Codex measurements. A denial also adds a full context round-trip, so small-pattern guards now prefer bounded hints.

`goldentokens` attacks that spend and the recurring improvisation patterns around it, with a handful of small, deterministic CLIs the agent calls instead of rewriting throwaway code.

---

## Quick install (one command)

```bash
git clone https://github.com/VortexJer/Goldentoken.git && cd Goldentoken && pip install -r requirements.txt && python goldentoken.py
```

That clones the repo, installs the dependencies, and launches the installer, which opens an
interactive menu to pick a risk level (`safe` / `medium` / `dangerous`). Press ESC to accept the
`safe` default. The command manages all detected installations; restart the affected agents afterwards. To pick the level non-interactively, append a flag:
`python goldentoken.py --safe|--medium|--dangerous`. Uninstall anytime with `python goldentoken.py --uninstall`.

---

## The tools (`bin/`) — 16 CLIs

| Tool | What it does | Why it saves |
|---|---|---|
| **`img`** 🔴 | Cheap image inspection: `view` (downscale + dedup by **content hash**), `crop`, `grid` (ruler in original coords), `montage`, `sheet`, `diff` (metrics), `convert`. | Reading a ≤768px derivative costs ~2-5k tok instead of ~110k. **The project's biggest saving.** |
| **`decide`** | Batch classification with a local ~400M model (Laya, `pip install laya`): `--choice`/`--noul`/`--score`, `--keep` one class, `--out` for `jsonq`. Resident server, ~0.1 s/item CPU. | Triage 300 issues/logs/emails and read only the 12 that matter. |
| **`jsonq`** | JSON/JSONL queries by path (`parts[].name`), `--where`, `--pick`, `schema`. Replaces `jq` (not installed). | Avoids rewriting `json.load` by hand (measured: 240+ times). |
| **`editpre`** | Preflight for an `Edit`: validates `old_string` and returns the **exact on-disk bytes** (fixes cp1252 quotes, dashes, CRLF). | Avoids the Edit-fails → re-read whole file → retry cycle. |
| **`runq`** | Runs a command and prunes its verbose output **always keeping the errors** + last N lines. | Avoids dumping hundreds of `build`/`pytest`/`npm` lines into context. |
| **`sightreport`** | Reads the `report.json` of the *sight tools (auto-discovers the latest); compact WARN/FAIL-only table. | Avoids rewriting `json.load` of the report (measured: 83 times in 19 sessions). |
| **`peek`** | Skeleton of a large file (~5% of tokens) so you range-read only what you need. | Avoids `Read` of the whole file (62% of reads were full-file). |
| **`pathcheck`** | Verifies paths before a cd/ls/cat that assumes they exist. | Avoids the 'No such file or directory' failure. |
| **`envkv`** | Read/check/add keys in `.env` without duplicating or corrupting (idempotent). | Replaces improvised grep/append hacks. |
| **`toktrack`** | Token telemetry from Claude Code or Codex transcripts (measures, changes nothing). | — |
| **`refprep`** | Prepares a reference photo (silhouette/mask/measure) for modeling. | Replaces ~24 throwaway PIL scripts. |
| **`waitfor`** | Waits for a local port/server to be ready. | Replaces improvised urlopen loops. |
| **`skillreload`** | Reloads a *sight skill after editing: kill + `pip --force-reinstall` + verify import, in one command. | Removes a 3-command ritual per reload. |
| **`ci-await`** | Waits for a GitHub Actions run (optional publish) in one command. | Replaces the manual `gh run` dance. |
| **`ship`** | `commit`/`push` + their opposites `uncommit`/`unpush`, **dry-run by default**. | Replaces the repetitive git ritual, safely. |
| **`aiapi`** | Model/pricing catalog of any AI provider via its **official API**, not HTML scraping. | Replaces scraping thousands of tokens of docs HTML. |
| **`webshot`** | Web screenshot (playwright) in one command, ready to read cheaply with `img`. | Replaces throwaway screenshot scripts. |

Key design of `img view --hash`: it dedups by **content hash, not by filename**. A render regenerated with the same name is NOT a duplicate; it only skips byte-identical content reads.

### Usage

```bash
python bin/img.py view render.png --max 512          # cheap thumbnail
python bin/img.py view render.png --hash              # 'UNCHANGED' if it didn't change
python bin/img.py crop render.png --box 300,300,300,350 --zoom 2
python bin/img.py grid render.png --step 100 --major 500 --label
python bin/img.py diff a.png b.png --align silhouette
python bin/jsonq.py report.json 'validation.errors' --len
python bin/editpre.py file.js --old 'const x = "hello"'
python bin/runq.py --last 8 -- pytest -q
python bin/aiapi.py list openrouter --grep claude
python bin/ship.py commit -m "msg" --new-branch feature/x   # dry-run; add --yes to run
```

All accept both Windows-style and Git-Bash-style paths (`/c/Users/...`).

---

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
Restart affected agents to load new hooks. Details: [Codex tuning](adapters/codex/CLAUDE-TUNING.md).

`install.py` / `uninstall.py` are kept as aliases (`install.py` = medium level).

## Measured savings

`tests/bench_savings.py` measures token savings **locally, without spending AI tokens** (official
`w·h/750` formula for images; byte ratio for text). Summary:

| tool | avg saving |
|---|---:|
| read-guard / jsonq / sightreport / editpre | **99–100%** (slice/dedup of something large) |
| runq | **95%** (prunes verbose logs, keeps errors) |
| img view 768px | **90%** (77% small render → 96% phone photo) |
| peek | **59%** (skeleton; keeps all signatures) |

Detail and honest method in `tests/SAVINGS.md`. Quality (same conclusion as without the tool) is
covered separately in `RISK-TRACKING.md` (deterministic parity + subagent stress tests).

## Status

- [x] 16 CLIs — working and tested (**151/151** in `tests/test_all.py`)
- [x] 5 hooks: `capability-guard`, `shell-guard`, `img-redirect`, `read-guard`, `output-cap` — wired
- [x] risk-level installer/uninstaller (`goldentoken.py`) with interactive menu + `--stats` — tested
- [x] measured savings (`tests/SAVINGS.md`) and quality parity (`RISK-TRACKING.md`)

Dropped from the audit catalog (user's decision): `refspec`, `tabular-enrich`,
`solidsight validate` (the last one under the "solidsight is off-limits" rule).

## License

MIT (to be added).

## Codex

Adaptador independiente: [adapters/codex/README.md](adapters/codex/README.md).
Instala las mismas CLIs y guards para Codex con `python "adapters/codex/install.py" --tier medium`, sin modificar la instalación activa de Claude.
El estado neutral usa `GOLDENTOKENS_HOME` (por defecto `~/.goldentokens`); el skill y los hooks tienen configuración propia de Codex.
Consulta el [inventario](adapters/codex/INVENTORY.md) y las [mediciones reales de salida](adapters/codex/measurements.json); no son consumo facturado del modelo.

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
