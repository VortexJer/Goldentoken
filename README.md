<p align="center"><img src="docs/logo.svg" width="112" alt=""></p>
<h1 align="center">goldentokens</h1>
<p align="center">Small command-line tools that let <b>Claude Code</b> and <b>Codex</b> read big things without paying for all of them.</p>
<p align="center">
  <a href="#install"><b>Install</b></a> ·
  <a href="#what-it-saves">What it saves</a> ·
  <a href="#pick-how-far-it-goes">Levels</a> ·
  <a href="docs/tools.md">All the tools</a>
</p>

<p align="center"><img src="docs/cover.webp" alt="A gold coin with one slice cut off: a pile of grey coins on one side, three gold ones on the other"></p>

When an agent opens a photo, a long log or a big JSON file, the whole thing goes into its context and is paid for again on every turn. goldentokens gives it a tool for each case, so it reads only the part it needs.

<p align="center"><img src="docs/demo.gif" width="860" alt="A build log, a JSON file and an image, each read for a fraction of its size"></p>

## Install

```bash
git clone https://github.com/VortexJer/Goldentoken.git
cd Goldentoken
pip install -r requirements.txt
python goldentoken.py
```

A menu asks which level you want; Escape picks `safe`. It sets up every agent it finds (Claude Code, Codex or both). Restart them afterwards.

To remove everything: `python goldentoken.py --uninstall`.

## What it saves

| Instead of reading… | the agent uses | average saving |
|---|---|---:|
| a full-size image | `img` | 90 % |
| a whole JSON file | `jsonq` | 99 % |
| the output of a build or a test run | `runq`, which always keeps the errors | 95 % |
| a whole source file | `peek`, its skeleton | 59 % |

These come from a local benchmark that calls no model, not from anybody's bill: [cases and method](tests/SAVINGS.md). There are 23 tools in all, for PDFs, CSVs, notebooks, git, screenshots and more. [See the list](docs/tools.md).

You rarely run them yourself. The installer adds a skill that teaches the agent when to use each one.

## Pick how far it goes

Besides the tools, it can install hooks that step in when the agent is about to waste a read.

| Level | What it adds |
|---|---|
| 🟢 `--safe` | Warnings, and fixes for common Windows shell mistakes |
| 🟠 `--medium` | Also stops repeated or oversized reads when the saving is worth it |
| 🔴 `--dangerous` | Also shrinks images automatically. Fine detail can be lost |

The level is a real limit: on `safe` and `medium`, for example, the agent cannot run `ship push`. Change it whenever you like by running the installer again, and see the running estimate with `--stats`. [Every hook, and choosing a single agent](docs/levels.md).

## Tests

```bash
python tests/test_all.py        # 215 checks
python tests/bench_savings.py   # the table above
```

How answer quality is checked: [RISK-TRACKING.md](RISK-TRACKING.md).

## License

MIT
