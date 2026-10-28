"""Real local CLI benchmark. Measures output volume, not provider token billing."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".goldentokens/codex-bench"


def execute(args):
    p = subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace", cwd=OUT)
    assert p.returncode == 0, p.stderr
    return p.stdout


def measure(before, after):
    return {"before_bytes": len(before.encode()), "after_bytes": len(after.encode()),
            "before_characters": len(before), "after_characters": len(after),
            "reduction_percent": round(100 * (1 - len(after.encode()) / len(before.encode())), 4),
            "before_sha256": hashlib.sha256(before.encode()).hexdigest(),
            "after_sha256": hashlib.sha256(after.encode()).hexdigest(),
            "provider_tokens": None}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    data = {"summary": {"failed": 3, "total": 12000}, "records": [
        {"id": n, "status": "failed" if n < 3 else "ok", "message": f"Completed processing batch {n:05d} with verified result", "duration_ms": n % 400}
        for n in range(12000)]}
    fixture = OUT / "large.json"
    fixture.write_text(json.dumps(data, indent=2), encoding="utf-8")
    log = OUT / "long.log"
    log.write_text("".join(f"INFO batch={n:05d} completed processing successfully\n" for n in range(20000)) + "ERROR batch=20000 missing dependency SENTINEL\nDONE\n", encoding="utf-8")
    reader = OUT / "read_fixture.py"
    reader.write_text("import pathlib, sys\nsys.stdout.reconfigure(encoding='utf-8')\nsys.stdout.write(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))\n", encoding="utf-8")
    before_json = execute([sys.executable, str(reader), str(fixture)])
    after_json = execute([sys.executable, str(ROOT / "bin/jsonq.py"), str(fixture), "summary"])
    assert json.loads(after_json) == data["summary"]
    before_log = execute([sys.executable, str(reader), str(log)])
    after_log = execute([sys.executable, str(ROOT / "bin/runq.py"), "--last", "3", "--save", "captured.log", "--", sys.executable, str(reader), str(log)])
    assert "ERROR batch=20000 missing dependency SENTINEL" in after_log and "DONE" in after_log
    assert (OUT / "captured.log").read_text(encoding="utf-8") == before_log
    original = OUT / "original.png"
    image = Image.new("RGB", (2400, 1600), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((200, 200, 1100, 1300), fill="navy")
    draw.ellipse((1300, 300, 2200, 1200), fill="orange")
    draw.text((100, 100), "GOLDENTOKENS 42", fill="black", font_size=72)
    image.save(original)
    derived = OUT / "derived.png"
    img_output = execute([sys.executable, str(ROOT / "bin/img.py"), "view", str(original), "--max", "768", "--out", str(derived)])
    with Image.open(derived) as im:
        size = im.size
    assert size == (768, 512)
    report = {"method": "Local subprocess execution; full outputs captured without truncation. Same JSON question and log sentinel checked.",
              "limitations": "No isolated provider usage available. Characters/bytes are exact; pixels/file size are not vision tokens. No claim of end-to-end model token savings. Commands, wrapper and skill overhead excluded. Synthetic reproducible fixtures, real CLI subprocesses; no model A/B billing experiment.",
              "json": measure(before_json, after_json), "log": measure(before_log, after_log),
              "image": {"before_dimensions": [2400, 1600], "after_dimensions": list(size),
                        "before_file_bytes": original.stat().st_size, "after_file_bytes": derived.stat().st_size,
                        "pixel_reduction_percent": round(100 * (1 - (size[0] * size[1]) / (2400 * 1600)), 4),
                        "provider_tokens": None, "cli_output": img_output.strip()}}
    for name, content in (("json-full.txt", before_json), ("json-query.txt", after_json), ("log-full.txt", before_log), ("log-query.txt", after_log)):
        (OUT / name).write_text(content, encoding="utf-8")
    (OUT / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    # Small reviewable report in the adapter; large generated artifacts stay ignored.
    (ROOT / "adapters/codex/measurements.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("BENCHMARK PASSED")


if __name__ == "__main__":
    main()
