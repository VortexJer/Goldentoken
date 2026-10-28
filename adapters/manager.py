"""One terminal command for every registered/detected goldentokens install."""
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def registry_path():
    return Path(os.environ.get("GOLDENTOKENS_REGISTRY") or Path.home() / ".goldentokens/installations.json")


def registry():
    path = registry_path()
    return read_json(path) if path.exists() else {"version": 1, "installations": []}


def register(entry):
    state = registry()
    key = (entry["agent"], str(Path(entry["home"]).resolve()).casefold())
    entries = [e for e in state["installations"]
               if (e["agent"], str(Path(e["home"]).resolve()).casefold()) != key]
    state["installations"] = entries + [entry]
    path = registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def codex_adapter():
    spec = importlib.util.spec_from_file_location("gt_codex_manager", ROOT / "adapters/codex/install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def discover(legacy):
    candidates = list(registry()["installations"])
    candidates += [
        {"agent": "claude", "home": os.environ.get("CLAUDE_CONFIG_DIR") or legacy.CLAUDE},
        {"agent": "codex", "home": os.environ.get("GOLDENTOKENS_HOME") or str(Path.home() / ".goldentokens")},
    ]
    result = {}
    for entry in candidates:
        home = Path(entry["home"]).expanduser().resolve()
        manifest_path = home / ("codex-install.json" if entry["agent"] == "codex" else "goldentokens-install.json")
        if not manifest_path.is_file():
            continue  # A stale registry entry is not an installed integration.
        data = read_json(manifest_path)
        actual = dict(entry, home=str(home), tier=data.get("tier", "unknown"))
        if entry["agent"] == "codex":
            actual["codex_home"] = data.get("codex_home") or entry.get("codex_home") or os.environ.get("CODEX_HOME") or str(Path.home() / ".codex")
            actual["skills_root"] = data.get("skills_root") or entry.get("skills_root") or (str(Path(data["skill"]).parent) if data.get("skill") else str(Path.home() / ".agents/skills"))
            actual["hooks_enabled"] = data.get("hooks_enabled", True)
        result[(entry["agent"], str(home).casefold())] = actual
    return list(result.values())


@contextmanager
def claude_paths(module, home):
    home = Path(home)
    paths = {"CLAUDE": home, "BIN_DST": home / "bin", "SETTINGS": home / "settings.json",
             "HOOKS_DST": home / "goldentokens/hooks",
             "STYLES_DIR": home / "output-styles", "STYLE_DST": home / "output-styles/concise.md",
             "MANIFEST": home / "goldentokens-install.json", "BACKUP": home / "settings.json.gt-backup",
             "SKILL_DIR": home / "skills/goldentokens", "SKILL_DST": home / "skills/goldentokens/SKILL.md",
             "CLAUDE_MD": home / "CLAUDE.md"}
    previous = {key: getattr(module, key) for key in paths}
    try:
        for key, value in paths.items():
            setattr(module, key, str(value))
        yield
    finally:
        for key, value in previous.items():
            setattr(module, key, value)


def stats(entry):
    path = Path(entry["home"]) / "goldentokens-savings.jsonl"
    total = count = 0
    net_models = {}
    net_counts = {}
    net_count = 0
    by_tool = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            try:
                record = json.loads(line)
                saved = int(record.get("saved", 0))
                tool = str(record.get("tool", "?"))
                if "net" in record:
                    model = record.get("net_model") or ("claude_tuning_units_v1" if entry["agent"] == "claude" else "unknown_net_model")
                    units = int(record["net"])
                    net_models[model] = net_models.get(model, 0) + units
                    net_counts[model] = net_counts.get(model, 0) + 1
                    net_count += 1
                else:
                    total += saved
                    by_tool[tool] = by_tool.get(tool, 0) + saved
                    count += 1
            except (ValueError, TypeError, AttributeError):
                continue
    print(f"  {entry['agent']} [{entry['home']}]: legacy={count}; ~{total:,} tokens estimados sin descontar viajes")
    for tool, saved in sorted(by_tool.items(), key=lambda pair: -pair[1]):
        print(f"    {tool}: ~{saved:,}")
    for model, units in sorted(net_models.items()):
        print(f"    NETO estimado [{model}]: {units:+,} unidades; {net_counts[model]} eventos con neto")
    return total


def manage(args, legacy):
    entries = discover(legacy)
    if args.agent != "all":
        entries = [entry for entry in entries if entry["agent"] == args.agent]
    if args.list:
        for entry in entries:
            print(f"{entry['agent']}: {entry['tier']} | {entry['home']}")
        if not entries:
            print("No hay instalaciones goldentokens detectadas.")
        return 0
    if args.stats:
        total = sum(stats(entry) for entry in entries)
        print(f"TOTAL legacy ({len(entries)} instalaciones): ~{total:,} tokens; no es usage facturado. Netos separados por modelo de coste.")
        return 0
    if not entries and not args.uninstall and not args.hooks_only:
        # Explicit target can create a first installation. With no installations,
        # 'all' bootstraps both supported integrations.
        agents = [args.agent] if args.agent != "all" else ["claude", "codex"]
        for agent in agents:
            entries.append({"agent": agent, "home": str(
                Path(os.environ.get("CLAUDE_CONFIG_DIR") or legacy.CLAUDE) if agent == "claude" else
                Path(os.environ.get("GOLDENTOKENS_HOME") or Path.home() / ".goldentokens")),
                "codex_home": os.environ.get("CODEX_HOME") or str(Path.home() / ".codex"),
                "skills_root": str(Path.home() / ".agents/skills")})
    tier = args.tier or (None if args.uninstall or args.hooks_only else legacy.interactive_select())
    action = "desinstalar" if args.uninstall else ("solo hooks, nivel instalado" if args.hooks_only and tier is None else tier)
    print(f"goldentoken: {action} -> {len(entries)} instalación(es)")
    failures = []
    for entry in entries:
        try:
            selected_tier = tier or entry.get("tier")
            if entry["agent"] == "claude":
                with claude_paths(legacy, entry["home"]):
                    code = legacy.do_uninstall() if args.uninstall else legacy.do_install(selected_tier, hooks_only=args.hooks_only)
                if code:
                    raise RuntimeError(f"exit={code}")
            elif entry["agent"] == "codex":
                adapter = codex_adapter()
                if args.uninstall:
                    adapter.uninstall(Path(entry["home"]), Path(entry["codex_home"]), Path(entry["skills_root"]))
                else:
                    adapter.install(Path(entry["home"]), Path(entry["codex_home"]), Path(entry["skills_root"]), selected_tier, entry.get("hooks_enabled", True), args.hooks_only)
            else:
                raise ValueError(f"Adaptador no soportado: {entry['agent']}")
            if not args.uninstall:
                register(dict(entry, tier=selected_tier))
            print(f"[OK] {entry['agent']}: {entry['home']}")
        except Exception as error:
            failures.append(entry["agent"])
            print(f"[ERROR] {entry['agent']} ({entry['home']}): {error}")
    if failures:
        print("No se aplicó a todas las instalaciones; errores: " + ", ".join(failures))
        return 1
    return 0
