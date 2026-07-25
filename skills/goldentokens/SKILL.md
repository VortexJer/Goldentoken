---
name: goldentokens
description: Tools to spend fewer tokens (images, JSON, logs, code, git). Use them INSTEAD of writing throwaway scripts or dumping whole files/images into context.
---

# goldentokens — when to use each tool

CLI tools in `~/.claude/bin` (or `<repo>/bin`). Call them with `python <path>/bin/<tool>.py …`.
They exist to **save tokens without losing quality**: use the tool instead of improvising.

> **INSTALLED LEVEL: {{TIER}}.** Do not use operations marked with a tier higher than the
> installed one — the `capability-guard` hook DENIES them anyway. Reinstall with
> `goldentoken --medium`/`--dangerous` if you need to raise the ceiling.

## If you're about to… → use

| situation | tool | instead of | tier |
|---|---|---|---|
| read a large render/photo | `img view photo.png --max 768` (full-res crop to count fine detail) | Read of the image at full resolution | 🟢 safe |
| crop/annotate/compare images | `img crop/grid/diff/montage` | writing a PIL script | 🟢 safe |
| query a JSON/JSONL | `jsonq f.json path.dots[] --where --pick` | writing `json.load` by hand | 🟢 safe |
| read a *sight report.json | `sightreport` | `json.load` of the report | 🟢 safe |
| run build/pytest/npm with huge output | `runq -- <cmd>` | dumping hundreds of lines into context | 🟢 safe |
| understand a large code file | `peek f.py` then Read by range | Read of the whole file | 🟢 safe |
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
- **`ship` respects the user's rule**: commit/push **only when asked**. Everything is dry-run
  until `--yes`; it refuses on `main`/`master` (branch first); it warns about `.env`/binaries.
- **Chain, don't duplicate**: anything that produces a PNG (`webshot`) is read with `img view`.
- Details and flags for each tool: `python bin/<tool>.py --help`.
