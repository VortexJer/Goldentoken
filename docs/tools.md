# The tools

The full catalogue, with what each one replaces. Run any of them with `--help`.

| Tool | What it does | Why it saves |
|---|---|---|
| **`img`** | Cheap image inspection: `view` (downscale + dedup by **content hash**), `crop`, `grid` (ruler in original coords), `montage`, `sheet`, `diff` (metrics), `convert`. | Reading a ≤768px derivative costs ~2-5k tok instead of ~110k. **The project's biggest saving.** |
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

### Added later

| Tool | What it does |
|---|---|
| **`csvq`** | Columns, types, row count and a sample of a CSV without reading it whole. |
| **`grepq`** | Search that answers with totals, a count per file and a few sample lines. |
| **`pdftext`** | Text of a PDF, page by page, instead of reading it as images. |
| **`nbstrip`** | A Jupyter notebook without its embedded images. |
| **`repomap`** | A compact map of a repository, built once and queried cheaply. |
| **`handoff`** | Saves the state of a session to disk so the next one can pick it up. |
