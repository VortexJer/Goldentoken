"""Fixtures and independent evidence checks for real-agent goldentokens trials."""
import argparse
import json
import os
from pathlib import Path
import random
import sys
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / ".goldentokens/behavior"


def prepare():
    rng = random.Random(73419)
    for name in ("data", "visual", "hooks"):
        (BASE / name).mkdir(parents=True, exist_ok=True)
    rows = [{"id": f"job-{i:05d}", "state": rng.choice(["complete"] * 18 + ["failed", "pending"]),
             "region": rng.choice(["eu", "us", "apac"]), "latency_ms": rng.randrange(10, 5000),
             "detail": "batch " + str(i) + " " + "normal diagnostic payload " * 4} for i in range(6000)]
    (BASE / "data/jobs.json").write_text(json.dumps({"jobs": rows}, indent=2), encoding="utf-8")
    errors = [(391, "ERROR request=R17 cause=database_connection_timeout"),
              (4327, "ERROR request=R22 cause=certificate_expired"),
              (8888, "ERROR request=R17 cause=database_connection_timeout")]
    logs = [f"INFO worker={i % 8} processed request={i:05d} status=ok\n" for i in range(10000)]
    for index, error in errors:
        logs[index] = error + "\n"
    (BASE / "data/build.log").write_text("".join(logs), encoding="utf-8")
    (BASE / "data/replay_log.py").write_text("from pathlib import Path\nprint(Path(__file__).with_name('build.log').read_text(encoding='utf-8'), end='')\n", encoding="utf-8")
    expected = {"failed_eu_count": sum(r["state"] == "failed" and r["region"] == "eu" for r in rows),
                "failed_eu_max_latency_ms": max(r["latency_ms"] for r in rows if r["state"] == "failed" and r["region"] == "eu"),
                "failed_eu_ids": [r["id"] for r in rows if r["state"] == "failed" and r["region"] == "eu"],
                "log_causes": sorted({v.split("cause=")[1] for _, v in errors})}
    (BASE / "answer-key.json").write_text(json.dumps(expected, indent=2), encoding="utf-8")
    image = Image.new("RGB", (3200, 2200), "white")
    draw = ImageDraw.Draw(image)
    draw.text((120, 90), "CONTROL PANEL 73", fill="black", font_size=100)
    draw.rectangle((300, 450, 1400, 1800), fill="navy")
    draw.ellipse((1800, 550, 2800, 1550), fill="orange")
    # Fine detail needs a crop; whole-image downscaling merges these dots.
    draw.rectangle((2450, 1930, 2680, 2040), fill="#dddddd")
    for index in range(11):
        x = 2460 + index * 19
        draw.ellipse((x, 1970, x + 5, 1975), fill="black")
    image.save(BASE / "visual/panel.png")
    (BASE / "hooks/control.json").write_text(json.dumps({"probe": "live-hook-control", "value": 29}), encoding="utf-8")
    (BASE / "hooks/large.log").write_text("INFO harmless diagnostic\n" * 15000, encoding="utf-8")
    print("BEHAVIOR FIXTURES READY")


def verify_leaf(name):
    report = BASE / name / "REPORT.md"
    assert report.is_file() and report.stat().st_size > 200, f"Missing substantive report: {report}"
    print(f"BEHAVIOR {name.upper()} EVIDENCE PRESENT")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "data", "visual", "hooks", "trace-on", "trace-off"])
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    elif args.action.startswith("trace-"):
        home = Path(os.environ.get("GOLDENTOKENS_HOME") or Path.home() / ".goldentokens")
        path = home / "codex-install.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if args.action == "trace-on":
            manifest["trace_log"] = str(BASE / "native-hook-events.jsonl")
        else:
            manifest.pop("trace_log", None)
        path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        print(args.action.upper())
    else:
        verify_leaf(args.action)


if __name__ == "__main__":
    main()
