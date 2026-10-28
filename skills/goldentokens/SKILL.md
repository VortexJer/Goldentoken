---
name: goldentokens
description: Tools to spend fewer tokens (images, JSON, logs, code, git). Use them INSTEAD of writing throwaway scripts or dumping whole files/images into context.
---

# goldentokens — when to use each tool

The CLI tools live in `{{BIN}}` (copied there at install time). Canonical call (works in the
Bash tool, PowerShell and cmd — quote the path, it may contain spaces):

```
python "{{BIN}}/<tool>.py" …
```

That path is stable on any machine — don't go hunting for the tools elsewhere. (In cmd or
PowerShell you can also just type `<tool> …` by name, since `{{BIN}}` is on PATH with `.cmd`
shims; but the `python "…"` form above is the safe default in any shell.) They exist to
**save tokens without losing quality**: use the tool instead of improvising.

> **INSTALLED LEVEL: {{TIER}}.** Do not use operations marked with a tier higher than the
> installed one — the `capability-guard` hook DENIES them anyway. Reinstall with
> `goldentoken --medium`/`--dangerous` if you need to raise the ceiling.

## If you're about to… → use

| situation | tool | instead of | tier |
|---|---|---|---|
| read a large render/photo | `img view photo.png --max 768` (full-res crop to count fine detail) | Read of the image at full resolution | 🟢 safe |
| crop/annotate/compare images | `img crop/grid/diff/montage` | writing a PIL script | 🟢 safe |
| query/inspect/aggregate a JSON/JSONL | `jsonq f.json path.dots[] --where --pick --group action.type` | writing a `python -c "import json…"` (that counts as a throwaway script) | 🟢 safe |
| read a *sight report.json | `sightreport` | `json.load` of the report | 🟢 safe |
| run build/pytest/npm with huge output | `runq -- <cmd>` (prunes to errors+tail; full output saved to `.goldentokens/runq-last.txt`) | dumping hundreds of lines into context | 🟢 safe |
| understand a large code file | `peek f.py` then Read by range | Read of the whole file | 🟢 safe |
| find where something lives in the repo | `repomap build` once, then `repomap query <term>` / `repomap show` | re-grepping/globbing/reading the tree every session | 🟢 safe |
| search a pattern across files | `grepq PATRON [path] --glob '*.py'` (counts per file + a sample) | grep that dumps every matching line | 🟢 safe |
| read a PDF (report, paper, invoice) | `pdftext text f.pdf --pages 1-5` (or `render` + `img view` if scanned) | reading the PDF as full-res images | 🟢 safe |
| inspect/query a CSV or table | `csvq f.csv` / `--stats` / `--where 'c==x' --select a,b` | reading the whole CSV to eyeball columns | 🟢 safe |
| triage hundreds of issues/tickets/emails/log lines and only one class matters | `decide items.jsonl --field body --choice 'bug=…\|feature=…\|spam=…' --keep bug` (local ~400M classifier, no LLM; `--noul`/`--score` too) | reading all of them to pick the relevant ones | 🟢 safe |
| read a Jupyter notebook | `nbstrip f.ipynb` (strips base64 image outputs) | Read of the .ipynb (base64 blobs blow up context) | 🟢 safe |
| checkpoint work before /clear | `handoff save --text '...'`; after /clear, `handoff show` | keeping the whole transcript alive to not lose state | 🟢 safe |
| validate an Edit before emitting it | `editpre f.py --old '...'` | blind Edit → fails → re-read | 🟢 safe |
| verify paths before cd/ls/cat | `pathcheck path…` | failing with 'No such file' | 🟢 safe |
| read/add .env keys | `envkv get/set/list` | improvised grep/append | 🟢 safe |
| price/context/model-id of an AI provider | `aiapi list openrouter` (or openai/anthropic…) | scraping docs HTML | 🟢 safe |
| screenshot a web page | `webshot url --max 768` | a screenshot script | 🟢 safe |
| wait for a port / a CI run | `waitfor --port` / `ci-await` | urlopen loops / manual `gh run` | 🟢 safe |
| reload a *sight skill | `skillreload name` | kill+reinstall+verify by hand | 🟢 safe |
| **save a local commit** | `ship commit -m '…' --new-branch x` (dry-run; `--yes` to run) | git add+commit by hand | 🟠 medium |
| **undo the last local commit** | `ship uncommit` | `git reset --soft` by hand | 🟠 medium |
| **publish (push)** | `ship push -m '…' --yes` | git add+commit+push by hand | 🔴 dangerous |
| **undo something already pushed** | `ship unpush` (revert + push, no history rewrite) | reset+force-push | 🔴 dangerous |

## Rules
- **Inspecting a file with a `python -c "import json…"` / one-off script IS the anti-pattern** this
  package exists to kill. For JSON use `jsonq` (`--keys`/`--len`/`--where`/`--pick`/`--group`); for
  CSV `csvq`; for logs/commands `runq`. Only script when no tool covers the operation.
- **`ship` respects the user's rule**: commit/push **only when asked**. Everything is dry-run
  until `--yes`; it refuses on `main`/`master` (branch first); it warns about `.env`/binaries.
- **`decide` is a pre-filter, not an oracle**: use it on a batch you have NOT read, keep one class, read only
  that. Few items → just read them. Literal text → `grepq`. Abstract `--noul` questions ("needs a code change?")
  are unreliable; concrete ones (spam/urgent/angry) work. First call starts a local server (~1-3 min once).
- **Chain, don't duplicate**: anything that produces a PNG (`webshot`, `pdftext render`) is read with `img view`.
- **A denial costs another round-trip with the context.** The default toolq policy allows small
  inspection commands with bounded hints; only measured worthwhile large reads are denied.
  If denied, use the suggested focused query rather than rephrasing to bypass it. Cost is modeled,
  not guaranteed savings. GT_TOOLQ_MODE=deny restores strict pattern denials explicitly.
- **Context dominates long sessions.** ctxwatch warns the user without editing the prompt.
  Save a handoff and consider a new session or compaction when changing tasks; preserve needed detail.
- Details and flags for each tool: `python bin/<tool>.py --help`.
