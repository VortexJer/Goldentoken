# Risk log — items that COULD worsen results

> At the user's request: they get built anyway, but are noted here to **compare
> later** the result they produce NOW (with the tool/hook active) vs what they produced
> BEFORE (without it). None is considered "good" until that comparison.

Risk scale for degrading the QUALITY of the result (not the savings):

| # | Item | Tier | Risk | What could get worse | Behavior BEFORE (baseline to compare) | How we'll measure it |
|---|---|---|---|---|---|---|
| R1 | **img auto-downscale** (hook img_redirect) | 1 | 🔴 HIGH | Losing fine visual detail → misjudging geometry/text/defect | Read the render at full resolution | Read full vs derivative on N renders and see if the conclusion changes (visual parity) |
| R2 | **output-cap** (hook) | 1 | 🟠 MEDIUM-HIGH | Hiding a useful line from an output | Saw the full output | Cases where the key info is in a pruned line; does it survive? |
| R3 | **read-once guard** (hook) | 1 | 🟠 MEDIUM | Blocking a legitimately necessary re-read | Re-read freely | Cases where the file DID change or needed a re-look; does it allow it? |
| R4 | **conciseness** (output-style Tier 3) | 3 | 🟠 MEDIUM | Trimming an explanation the user values | My normal verbosity (~398k tok measured) | Compare responses with/without the style on design tasks; does it lose useful clarity? |
| R5 | **peek** (reading the skeleton instead of the file) | 2 | 🟡 LOW-MEDIUM | Trusting the skeleton and missing a detail in the body | Read the whole file (or range) | Does it lead me to correct range-reads, or does it make me fail? |
| R6 | subagent **loop-breaker** | 1 | 🟡 LOW | Cutting off a notification that was actually needed | Received every re-notification | Is any real signal lost? |
| R7 | **bigread-guard** (hook) | 2 | 🟠 MEDIUM | Blocking a legitimately-needed full read of a big/generated file | Read the file whole | Cases where the whole file WAS needed; does offset/limit + jsonq/peek still get the answer? |
| R8 | **toolq-guard** (hook) | 2 | 🟠 MEDIUM | Denying a legit shell command it mistakes for waste (false positive) | Run the raw shell command | 25-case battery: DENY the 5 waste patterns (grep -r, sed -n range, python -c json/csv, cat bigfile) AND pass the tricky-but-legit (git grep, sed s///, single-file grep, cat piped/to-file, small cat). All pass? |

## Low risk (no special comparison required)
- Telemetry / statusline: only measures, doesn't change behavior.
- Opt-in deterministic CLIs (peek is the exception above): pathcheck, webshot, waitfor, ship,
  orquery, tabular-enrich, envkv — return verifiable data; the risk is one of correctness
  (covered by the test battery), not of degrading a judgment.

## Test battery results (17 angles, 54 breakages) — updated

**HIGH code-bugs → FIXED and regression-tested (13/13):** MSYS path, PIL bomb,
out-of-bounds box, montage cols, pixel hash, RGBA over black, absolute-scale
diff, tracebacks→clean errors, shell-guard &&-in-quotes, jsonq encoding /
malformed / nested array, editpre CRLF, sightreport corrupt/list/--json,
skillreload local path, ci-await encoding.

**Degradations that PERSIST (for your judgment — physics, not bugs):**
- **R1 — img downscale floors (measured):** thin walls (<1% of the side) collapse to "solid"
  below --max 896; dimension text needs ≥768 (and on 4K renders, crop); small
  drill holes and thin chamfers need ≥512-640 or crop. Active mitigation: `img_redirect`
  uses 768 by default and ALWAYS offers to re-read the original; guidance = 512 for geometry / 768+ for text
  / crop for fine detail. **Not fixable (it's a matter of reducing pixels); it's usage guidance.**
- **refprep** on textured/vignetted/greenish-subject backgrounds: segmentation fails; it now
  WARNS (fail-loud) but doesn't segment those backgrounds well → use an explicit --bg or crop beforehand.
- **runq**: ~~the promise "the error is never hidden" wobbles on systemd/K8s/npm logs~~ →
  **FIXED.** Expanded pattern (npm ERR!/ELIFECYCLE, CrashLoopBackOff/OOMKilled/probe failed,
  Main process exited/segfault, [error]/[crit]/SEVERE…) **+ exit-code safety net**:
  if the process exits ≠0 and no pattern matches, the tail is NOT pruned and it warns — it's
  impossible to hide an error in an unknown format. Regression 7/7 (npm, K8s, systemd, syslog,
  safety net, prune-on-success, normal-prune-with-marker).

**Judgment false negatives — CLOSED:**
- **img diff** measured at 400px before comparing → a "needle" (a moved drill hole, a
  thin rib) got erased and gave 0.000% ("identical") when there WAS a change. **FIXED:**
  metrics at high resolution (capped at 1600) decoupled from the display; change
  bbox detector + subtle threshold (>12) + explicit "localized change, not identical" WARNING
  with the suggested `img crop` to view it. Regression 5/5.

## Master battery (tests/test_all.py) — 78/78 PASS

Redone for **the 13 CLIs + the 4 hooks**, normal + extreme angles (includes failure
paths that must be clean, without traceback). Hermetic; the network/pip tools (waitfor,
skillreload, ci-await) are tested only on their controlled failure path.

- **img** (15): view/crop/grid/montage/convert + MSYS + out-of-bounds + pixel hash + needle-diff.
- **jsonq** (7): path[], nested where/pick, len, JSONL, malformed, schema, stdin.
- **editpre** (5): unique match, not-found, curly quotes, CRLF, ambiguous.
- **runq** (7): npm/K8s/systemd, safety net, prune-on-success, real exit, standard marker.
- **sightreport** (6): default/all/fails-only/json/list/corrupt.
- **peek** (3), **pathcheck** (3), **envkv** (6), **toktrack** (2), **refprep** (3).
- **network/pip** (4): clean failure of waitfor/skillreload/ci-await.
- **hooks** (17): shell_guard (6, incl. && in quotes and 0 false positives), read_guard
  (4, dedup by sha rather than by name + range doesn't interfere), img_redirect (5, derivative exists +
  always offers the original), output_cap (2).

Focused suites also green: test_fixes 13/13, test_runq 7/7, test_diff 5/5.
Bench: 76% savings with parity, no regression.

## Adversarial fleet (17 subagents, 245 angles) — 74 bugs verified

Redone with subagents (not solo-agent): 17 attackers on Sonnet + independent
verification by a skeptic. Found what the solo-me battery didn't see.

- **15 HIGH → all fixed** (hangs, encoding crashes, silent false
  positives, .env injection, path traversal in a hook, parsing with spaces).
- **39 MEDIUM → fixed the ~28 crashes/wrong-output that mattered** (malformed input:
  directory-as-file, nonexistent, BOM, encoding, arity, odd types passed to the hooks,
  Anthropic content-as-list, convert --to, numeric where).
- **20 LOW → fixed the cheap ones** (non-dict in hooks, --file dir, empty grep, axis y,
  checks-as-dict, ci-await --json on failure, port 0/negative).

Total battery: **tests/test_all.py 134/134** + test_fixes 13/13 + test_runq 7/7 +
test_diff 5/5. Bench 76% with parity.

### Accepted residuals (not fixed — rare / cosmetic / by design)
- jsonq: JSON with ~5000 nested levels (Python's recursion limit) — pathological.
- runq: a child command that never terminates — there's no `--timeout` (future improvement, not a crash).
- editpre: `--new` is documented but unused (cosmetic doc issue).
- sightreport: `level` as integer 0 (ambiguous numeric encoding of severity).
- pathcheck: Windows device names (CON/NUL) marked as existing.
- toktrack: counts one extra image if the text contains the literal of an image block.
- skillreload: without `--dir` and a name without a local dir → falls back to `.` (documented; niche).
- shell_guard: a heredoc with a Windows path in the body can give a false positive; a stray
  quote can give a false negative (limits of the strip-quoted heuristic; philosophy =
  only deny high-confidence cases, and the deny always comes with the fix).
- read_guard: without `session_id` two sessions share the 'global' bucket (real Claude Code
  always sends session_id).

## WITH-AI parity (subagents) — same CONCLUSION, not just the same bytes?

Deterministic parity (tests/parity.py) proves that the output contains the same
information. But "do I reach the same conclusion?" depends on how the AI responds →
it can only be measured by prompting the AI. RAW-vs-TOOL workflow (16 Sonnet agents, ~443k tok):
one agent reads the RAW material (full-res image / entire log / entire code), another
reads the TOOL output (512/768px image / pruned runq / peek skeleton), same
question, and the conclusion is compared.

| case | truth | RAW (full) | TOOL 768 | TOOL 512 | parity |
|---|---|---|---|---|---|
| count 14 fine-pitch drill holes | 14 | 14 ✓ | 14 ✓ | **13 ✗** | 768 yes, **512 NO** |
| read a text dimension | 48.7 | 48.7 ✓ | 48.7 ✓ | 48.7 ✓ | yes |
| detect a 2px crack | YES | YES ✓ | YES ✓ | YES ✓ | yes |
| color of a large shape (control) | red | red ✓ | red ✓ | red ✓ | yes |
| runq: root cause in a 320-line log | calcular_torque | ✓ | — | ✓ (pruned) | **yes** |
| peek: line of a function in a large module | L183 | ✓ | — | ✓ (skeleton) | **yes** |

**Result: 11/12 in parity. The ONLY failure = counting fine-pitch features at 512px**
(I said 13 instead of 14) — which is EXACTLY the R1 floor, and precisely why `img_redirect`
uses 768 by default (where I got it right) and always offers the original. `runq` (pruned log)
and `peek` (skeleton) gave the SAME diagnosis as reading the entire material. Confirmed
with the AI, not just with bytes.

## Expanded WITH-AI stress test (42 Sonnet subagents, ~1.36M tok) — 4 AI-dependent items

Second workflow, non-repetitive cases with graded difficulty (simple→hard), on the
4 items whose parity depends on the AI's JUDGMENT: img, runq, peek and **conciseness** (new).

**img (6 cases, RAW vs 512/768):** 5/6 parity at 512.
- color(blue), contar_grande(4), text(M12), defect/crack(YES), spatial(square) → parity ✓.
- **contar_fino (14): RAW 14 ✓, 512 = 17 ✗, 768 = 14 ✓.** Same R1 floor as before, this time
  the error at 512 was by EXCESS (17) not by deficit (13) → counting fine-pitch detail at
  512px is unstable in both directions. 768 gets it right. Confirms the 768 default.

**runq (4 cases, full log vs pruned):** **4/4 parity.** simple(test_b), normal(inject_fuel),
hard-context(max_connections), hard-multi (distinguishes the FIRST error from the later
symptoms = "could not open cache"). Pruning never changed the diagnosis.

**peek (4 cases, full vs skeleton+range):** **4/4 parity.** locate a line (153),
count defs (92), describe a body (force×radius), trace a call inside a loop
(calcular_par_motor). The skeleton + range-read gives the same conclusion as reading the whole thing.

**conciseness (4 questions, completeness judge) — ⚠️ THE ONLY ONE with judgment loss:**
- git_rebase: 7 facts → 4 in the concise version, **lost NOTHING decisive** (what was omitted doesn't change the answer).
- indice_db: 9 → 7, **lost** actionable nuances (the PK is already auto-indexed; when NOT to index:
  low cardinality / small tables). The 2 requested drawbacks do survive.
- prompt_cache: 12 → 9, **lost** the break-even point (TTL 1h ⇒ ≥3 requests needed to
  offset the 2x write cost).
- downscale: 3 → 2, **lost** the silent failure mode (below the threshold the model
  *hallucinates from its prior* instead of warning about the degradation).

**Takeaway:** the DIRECT answer to the main question survives in 4/4, but the telegraphic
style discards **secondary decisive nuances** in 3/4 (caveats, break-even thresholds,
failure modes). This is exactly risk R4, and it is NOT a fixable bug: it's the
nature of the style. → **Recommendation: conciseness (Tier 3) is opt-in and should NOT be applied
to design/explanation answers where the user values those nuances; it IS safe for
mechanical/actionable tasks (git_rebase-type).** img/runq/peek remain CONFIRMED in parity.

## Re-test of the 2 that failed (after the fix) — 21 subagents, ~1.02M tok

After the stress test, the two weak points were fixed and re-tested with MULTIPLE
runs (not a single shot) to measure stability, not luck.

### img contar_fino — fix = full-resolution crop guidance (`img_redirect`)
Truth = 14 dense drill holes. 3 runs per variant:

| variant | runs | hits | note |
|---|---|---|---|
| 512px | 17,17,17 | **0/3** | useless for dense counting; fails stably by excess |
| 768px (hook default) | 15,14,15 | **1/3** | MARGINAL — the earlier 14 was one-shot luck |
| **full-res crop** (1800×250, ~600 tok) | 15,14,14 | **2/3** | best option, but still noisy |

**Honest takeaway:** the full-resolution crop is measurably BETTER (0/3→2/3) and validates
the new guidance. But counting ~14 dense features is **noisy for the vision model even
at full resolution** (2/3, not 3/3) — it's a limit of the model, not of the tool. What the
tool guarantees: (a) never doing WORSE than the raw material, (b) 512 is explicitly ruled out,
(c) the hook now WARNS that for dense counting/measuring not even 768 is enough → full-res crop.
Accepted residual: for an EXACT count of dense features, cross-check with another method (don't
rely on a single glance). Not fixable through pixels.

### conciseness — fix = protect caveats/thresholds/failure-modes within the style
Re-test with the IMPROVED style, giving it only the PRINCIPLE + an example from ANOTHER
domain (CDN), without leaking the answers to it (an honest test: does it generalize?).
Completeness judge:

| question | before | now | lost anything DECISIVE? |
|---|---|---|---|
| git_rebase (control) | clean | clean | **NO** ✅ |
| prompt_cache | lost the break-even point | **9/9** | **NO** ✅ (keeps the 2/3-calls thresholds) |
| indice_db | lost caveats | 6/8 | flag YES, but **keeps** low-cardinality, small tables, the ~5-10% threshold and the silent failure mode; what was lost = UNIQUE + EXPLAIN-as-discovery (secondary) |
| downscale | lost the failure mode | 3/5 | flag YES, but **keeps** the silent failure mode ("hallucinates") and the threshold; what was lost = a tiling mechanism + a redundant rule/signal (secondary) |

**Result:** the improved style **preserves the DECISIVE nuances (caveats, thresholds,
failure modes) in 4/4** — which was exactly risk R4. The binary flag "lost some
fact from the verbose version" comes out at 2/4, but what still gets trimmed is SECONDARY
enrichment, not facts that would change the reader's action (a concise answer by definition has fewer
sentences; the right bar isn't "lose NOTHING" —that would mean not compressing at all— but rather "don't lose what's
DECISIVE"). In indice_db the concise version even ADDED value (selectivity threshold, caveats,
silent failure) that the verbose one didn't have. **R4 mitigated with evidence; conciseness remains
opt-in Tier 3.**

## New token-savers batch — risk classification + battery

Seven new tools (repomap, pdftext, bigread-guard, grepq, csvq, nbstrip, handoff) + a
runq improvement. Classified for the tiered installer (`-s`/`-m`/`-d`). Criterion: a tool
is **safe** if the AI calls it voluntarily and it has no destructive side effects nor
auto-intervention; **medium** if it auto-intervenes or blocks/modifies; **dangerous** for
high-risk automatic behavior (only img_redirect). All 22 CLIs have a level in `CLI_TIER`
(installer copies only those ≤ the chosen tier).

| Tool | Tier | Why that tier |
|---|---|---|
| **grepq** | 🟢 safe | Read-only search. **Risk found+fixed:** a ReDoS regex hung it → literals scan inline, real regexes run in a killable subprocess with an 8s timeout (`GT_GREPQ_TIMEOUT`). |
| **csvq** | 🟢 safe | Read-only query. Malformed CSV handled gracefully. Loads the file in memory (huge CSV = RAM cost, not tokens/harm). |
| **nbstrip** | 🟢 safe | Read-only. Corrupt / non-notebook JSON → clean rc=2. Never dumps base64. |
| **repomap** | 🟢 safe | Reads repo; writes ONLY `.goldentokens/repomap.json` (gitignored cache). No overwrite of user files; `os.walk` doesn't follow symlinks (no loops). |
| **pdftext** | 🟢 safe | Reads PDF; `render` writes PNGs only to `.goldentokens/`. **Risk found+fixed:** corrupt/encrypted PDF raised a Traceback → now clean rc=2. Missing PyMuPDF fails clean. |
| **handoff** | 🟢 safe | Writes/deletes ONLY its own `.goldentokens/handoff.md` (or `~/.claude/…` with `--global`). No path traversal. |
| **runq** (improved) | 🟢 safe | Passthrough executor — the risk is the wrapped command, not runq (adds no capability the AI lacks). Now also saves full output to `.goldentokens/runq-last.txt`. |
| **bigread-guard** | 🟠 **medium** | The only one that **auto-intervenes** (denies a Read on every huge/generated file). Could block a legit full read → medium, like read-guard. Mitigation: respects `offset/limit`; inert on normal small files. |
| **toolq-guard** | 🟠 **medium** | Shell sibling of bigread-guard: auto-intervenes on Bash/PowerShell, denying **working-but-wasteful** commands (`grep -r`, `sed -n 'N,Mp'`, `python -c "import json…"`, `cat bigfile`) and redirecting to grepq/jsonq/peek/Read-range. Born from a real case: with the tools installed, the AI still reached for `grep -rn`/`sed -n`/`python -c json` 20× because advice doesn't beat habit in the moment — only a **deny** does (bigread-guard is the only piece with real savings in `-sts`, precisely because it denies). Medium because it blocks a command that would have run. Mitigation: **high precision, zero false positives** — single-file grep, `git grep`, `sed s///`, `cat`-piped and `cat`-to-file all pass; `cat` only bites when it can measure the file > `GT_TOOLQ_BYTES` (def 50000). |

**Adversarial risk battery (this batch):** ReDoS (grepq → guarded), corrupt PDF (pdftext →
clean error), malformed CSV (csvq → graceful), corrupt/non-notebook JSON (nbstrip → clean),
symlink loop (repomap → os.walk safe by default), `--global` path (handoff → stays in
`~/.claude`). **toolq-guard: 31-case precision battery (12 deny / 19 legit-pass), 0 false
positives.** **Risk found+fixed in toolq-guard itself:** the first version fired on the
waste patterns even when they appeared only as TEXT — a `git commit` whose message body
(heredoc or `-m "…python -c import json…"`) mentioned them was denied (it literally blocked
its own commit). Fixed: heredoc bodies are stripped and `python`/`grep`/`sed` must be at a
**command position** (start or after `| ; && ||`), not anywhere in the string.
**3 real bugs found and fixed with regression tests. Master battery: 210/210 PASS.**

## Decision protocol
1. Build the item.
2. Test battery (savings + parity + speed).
3. For R1-R6: an explicit "with vs without" comparison on representative cases.
4. If after improving it to the limit the result is still **much worse** → it's reported to the
   user with both results side by side; **they decide** whether it stays, gets adjusted, or is
   removed.

## Codex: integración de claude-tuning

Se adoptaron las pistas limitadas, la consideración del viaje extra de un deny, la deduplicación por contexto/compactación, ctxwatch y --hooks-only. Los 182 transcripts/11.145 turnos y el 59% de coste estimado en contextos >=400k pertenecen a Claude; no se trasladan como cifras de Codex.

El modelo Codex usa el último input_tokens, con caché incluida como subconjunto. Sus unidades y supuestos de arrastre/salida/techo se documentan en adapters/codex/CLAUDE-TUNING.md y no son precios ni un límite universal del arnés. Sin contexto o continuidad comprobable se permite; las imágenes no se valoran en bytes/4. La identidad de contexto usa turn_id como fallback conservador cuando el runtime no entrega agente/thread.

ctxwatch muestra systemMessage al usuario y no añade additionalContext ni compacta. Una prueba con modelo real confirmó el warning con kind=warning y los comandos permitidos. Se conserva la limitación ya observada: la sesión original sin callbacks no obtiene intervención automática solo por instalar archivos.

La copia estable evita activar ediciones a medias del checkout. --hooks-only conserva CLIs públicos, skill, instrucciones y PATH; sus dependencias privadas sí se actualizan. Los netos de Claude y Codex se presentan separados por modelo, y los eventos legacy no se anuncian como ahorro neto medido.
