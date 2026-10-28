#!/usr/bin/env python3
"""Install neutral CLIs and Codex integration; never writes to .claude."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
BEGIN = "<!-- goldentokens:codex:begin -->"
END = "<!-- goldentokens:codex:end -->"


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8-sig") != text:
        backup = path.with_name(path.name + ".gt-backup")
        if not backup.exists():
            shutil.copy2(path, backup)
    path.write_text(text, encoding="utf-8", newline="\n")


def merged_agents(old, block):
    if BEGIN in old:
        before, rest = old.split(BEGIN, 1)
        if END not in rest:
            raise ValueError("Bloque goldentokens incompleto; no se sobrescribe AGENTS.md")
        old = before + rest.split(END, 1)[1]
    return old.rstrip() + "\n\n" + BEGIN + "\n" + block.rstrip() + "\n" + END + "\n"


def snapshot_claude():
    base = Path.home() / ".claude"
    # Running Claude sessions append telemetry independently of this installer.
    # Compare installation/config files, not their live savings/event log.
    paths = [base / "CLAUDE.md", base / "settings.json"]
    for directory in (base / "bin", base / "skills" / "goldentokens", base / "goldentokens/hooks"):
        if directory.exists():
            paths.extend(p for p in directory.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}


def install(home, codex_home, skills_root, tier, hooks=True, hooks_only=False):
    before = snapshot_claude()
    home, codex_home, skills_root = (p.expanduser().resolve() for p in (home, codex_home, skills_root))
    claude = (Path.home() / ".claude").resolve()
    for path in (home, codex_home, skills_root):
        if path == claude or claude in path.parents:
            raise ValueError("Los destinos Codex no pueden estar dentro de .claude")
    dest = home / "bin"
    manifest_path = home / "codex-install.json"
    previous = json.loads(manifest_path.read_text(encoding="utf-8-sig")) if manifest_path.exists() else {}
    if hooks_only and not previous:
        raise ValueError("--hooks-only requiere una instalación Codex existente")
    owned_files = list(previous.get("owned_files") or legacy_owned_files(home, skills_root)) if hooks_only else []
    dest.mkdir(parents=True, exist_ok=True)
    for source in ([] if hooks_only else sorted((ROOT / "bin").glob("*.py"))):
        shutil.copy2(source, dest / source.name)
        owned_files.append(str(dest / source.name))
        if source.name.startswith("_"):
            continue
        stem = source.stem
        put(dest / (stem + ".cmd"), f'@echo off\nsetlocal\nset "GOLDENTOKENS_HOME={home}"\n"{sys.executable}" "%~dp0{stem}.py" %*\n')
        launcher = dest / stem
        put(launcher, '#!/usr/bin/env sh\n' +
            f'export GOLDENTOKENS_HOME={shlex.quote(home.as_posix())}\n' +
            f'exec {shlex.quote(Path(sys.executable).as_posix())} {shlex.quote((dest / source.name).as_posix())} "$@"\n')
        launcher.chmod(0o755)
        owned_files.extend([str(dest / (stem + ".cmd")), str(launcher)])
    rules = (ROOT / "adapters/codex/AGENTS.md").read_text(encoding="utf-8")
    rules += f'\nInstalación: `{dest.as_posix()}`.\nEjemplo: `python "{(dest / "jsonq.py").as_posix()}" schema "archivo.json"`.\n'
    if home != (Path.home() / ".goldentokens").resolve():
        rules += f'Para Python directo en esta instalación personalizada, establece GOLDENTOKENS_HOME a `{home.as_posix()}`; los shims ya lo establecen.\n'
    agents = codex_home / "AGENTS.md"
    if not hooks_only:
        put(agents, merged_agents(agents.read_text(encoding="utf-8-sig") if agents.exists() else "", rules))
    skill = skills_root / "goldentokens"
    if not hooks_only:
        put(skill / "SKILL.md", (ROOT / "adapters/codex/skills/goldentokens/SKILL.md").read_text(encoding="utf-8"))
        put(skill / "references/AGENTS.md", rules)
    owned_files.extend([str(skill / "SKILL.md"), str(skill / "references/AGENTS.md")])
    runtime = home / "codex-runtime"
    for part, pattern in (("hooks", "*.py"), ("bin", "*.py"), ("adapters/codex", "*.py")):
        out = runtime / part
        out.mkdir(parents=True, exist_ok=True)
        for source in (ROOT / part).glob(pattern):
            if part == "adapters/codex" and source.name not in ("guard.py", "economics.py"):
                continue
            shutil.copy2(source, out / source.name)
            owned_files.append(str(out / source.name))
    guard = runtime / "adapters/codex/guard.py"
    # The reused guards import this sibling; isolate their telemetry from Claude.
    shutil.copy2(ROOT / "bin" / "_savings.py", runtime / "hooks" / "_savings.py")
    manifest = {**previous, "adapter": "codex", "tier": tier, "home": str(home), "bin": str(dest),
                "python": sys.executable, "source": str(ROOT), "skill": str(skill),
                "codex_home": str(codex_home), "skills_root": str(skills_root),
                "hooks_enabled": hooks, "owned_files": owned_files,
                "shell": "powershell" if os.name == "nt" else "bash", "claude_before": before}
    manifest["cli_hashes"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.glob("*.py")}
    put(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    if hooks:
        hook_path = codex_home / "hooks.json"
        config = json.loads(hook_path.read_text(encoding="utf-8-sig")) if hook_path.exists() else {}
        events = config.setdefault("hooks", {})
        bootstrap = home / "codex-hook.py"
        put(bootstrap, 'import os, runpy\n' +
            f'os.environ["GOLDENTOKENS_HOME"] = {str(home)!r}\n' +
            f'os.environ["GOLDENTOKENS_MANIFEST"] = {str(manifest_path)!r}\n' +
            f'runpy.run_path({str(guard)!r}, run_name="__main__")\n')
        owned_files.append(str(bootstrap))
        command = f'"{Path(sys.executable).as_posix()}" "{bootstrap.as_posix()}"'
        # A quoted executable alone is a string expression in PowerShell.
        # Use an explicit shell command that also survives cmd.exe's /C quoting.
        ps_python = Path(sys.executable).as_posix().replace("'", "''")
        ps_script = bootstrap.as_posix().replace("'", "''")
        windows_command = f'powershell.exe -NoProfile -NonInteractive -Command "& \'{ps_python}\' \'{ps_script}\'"'
        for event in ("PreToolUse", "PostToolUse", "UserPromptSubmit"):
            groups = events.setdefault(event, [])
            kept = []
            for group in groups:
                group = dict(group)
                group["hooks"] = [h for h in group.get("hooks", []) if h.get("statusMessage") != "goldentokens:codex"]
                if group["hooks"]:
                    kept.append(group)
            kept.append({"matcher": "*", "hooks": [{"type": "command", "command": command,
                         "commandWindows": windows_command, "timeout": 30, "statusMessage": "goldentokens:codex"}]})
            events[event] = kept
        put(hook_path, json.dumps(config, ensure_ascii=False, indent=2) + "\n")
    manifest["owned_files"] = sorted(set(owned_files))
    put(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    assert snapshot_claude() == before, "La instalación de Claude cambió"
    print(f"CLIs: {dest}\nAGENTS: {agents}\nSkill: {skill}\nNivel: {tier}")
    print("Hooks preparados. En Codex usa /hooks para revisar y confiar sus definiciones.")
    print("CODEX INSTALL PASSED; Claude intacto")
    return manifest


def legacy_owned_files(home, skills_root):
    files = []
    for source in (ROOT / "bin").glob("*.py"):
        files.append(str(home / "bin" / source.name))
        if not source.name.startswith("_"):
            files.extend(str(home / "bin" / (source.stem + ext)) for ext in ("", ".cmd"))
    for part in ("bin", "hooks", "adapters/codex"):
        files.extend(str(p) for p in (home / "codex-runtime" / part).glob("*.py"))
    skill = skills_root / "goldentokens"
    return files + [str(home / "codex-hook.py"), str(skill / "SKILL.md"), str(skill / "references/AGENTS.md")]


def uninstall(home, codex_home, skills_root):
    """Remove only generated files and our managed configuration blocks."""
    home, codex_home, skills_root = (p.expanduser().resolve() for p in (home, codex_home, skills_root))
    path = home / "codex-install.json"
    manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    skill = skills_root / "goldentokens"
    files = manifest.get("owned_files")
    if files is None:
        files = []
        for source in (ROOT / "bin").glob("*.py"):
            files.append(str(home / "bin" / source.name))
            if not source.name.startswith("_"):
                files.extend(str(home / "bin" / (source.stem + ext)) for ext in ("", ".cmd"))
        for part in ("bin", "hooks", "adapters/codex"):
            files.extend(str(p) for p in (home / "codex-runtime" / part).glob("*.py"))
        files += [str(home / "codex-hook.py"), str(skill / "SKILL.md"), str(skill / "references/AGENTS.md")]
    checked = []
    for filename in files:
        target = Path(filename).resolve()
        if not any(target != base and base in target.parents for base in (home / "bin", home / "codex-runtime", skill)) and target != home / "codex-hook.py":
            raise ValueError(f"Archivo fuera de los destinos administrados: {target}")
        checked.append(target)
    agents = codex_home / "AGENTS.md"
    if agents.exists():
        text = agents.read_text(encoding="utf-8-sig")
        if BEGIN in text:
            before, rest = text.split(BEGIN, 1)
            if END not in rest:
                raise ValueError("AGENTS.md tiene un bloque administrado incompleto")
            put(agents, before + rest.split(END, 1)[1])
    hook_path = codex_home / "hooks.json"
    if hook_path.exists():
        config = json.loads(hook_path.read_text(encoding="utf-8-sig"))
        for event, groups in list(config.get("hooks", {}).items()):
            kept = []
            for group in groups:
                group = dict(group)
                group["hooks"] = [handler for handler in group.get("hooks", [])
                                  if handler.get("statusMessage") != "goldentokens:codex"]
                if group["hooks"]:
                    kept.append(group)
            if kept:
                config["hooks"][event] = kept
            else:
                config["hooks"].pop(event, None)
        put(hook_path, json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    for target in checked:
        if target.is_file():
            target.unlink()
    path.unlink()
    print(f"CODEX UNINSTALL PASSED: {home}; registros y backups conservados")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--home", type=Path, default=Path(os.environ.get("GOLDENTOKENS_HOME") or Path.home() / ".goldentokens"))
    ap.add_argument("--codex-home", type=Path, default=Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex"))
    ap.add_argument("--skills-root", type=Path, default=Path.home() / ".agents" / "skills")
    ap.add_argument("--tier", choices=["safe", "medium", "dangerous"])
    ap.add_argument("--hooks-only", action="store_true")
    ap.add_argument("--no-hooks", action="store_true")
    args = ap.parse_args()
    tier = args.tier or (json.loads((args.home / "codex-install.json").read_text(encoding="utf-8"))["tier"] if args.hooks_only else "medium")
    manifest = install(args.home, args.codex_home, args.skills_root, tier, not args.no_hooks, args.hooks_only)
    sys.path.insert(0, str(ROOT))
    from adapters.manager import register
    register({"agent": "codex", "home": manifest["home"], "codex_home": manifest["codex_home"],
              "skills_root": manifest["skills_root"], "hooks_enabled": manifest["hooks_enabled"]})


if __name__ == "__main__":
    main()
