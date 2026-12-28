import os, subprocess, sys, tempfile, json
from PIL import Image, ImageDraw

IMG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "img.py")
PY = sys.executable
tmp = tempfile.mkdtemp()
OK = []

def check(name, cond, out=""):
    OK.append(cond)
    print(("PASS" if cond else "FAIL") + " " + name)
    if not cond:
        print("\n".join("   " + l for l in out.splitlines()))

def run(args):
    r = subprocess.run([PY, IMG] + args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout + r.stderr

# render base 2000x2000 gris con una pieza
base = Image.new("RGB", (2000, 2000), (40, 42, 46))
d = ImageDraw.Draw(base); d.rectangle([400, 400, 1600, 1600], fill=(150, 152, 156))
a_path = os.path.join(tmp, "a.png"); base.save(a_path)

# variante B: mismo, pero con un "taladro" negro de 8px (cambio diminuto y localizado)
b = base.copy(); ImageDraw.Draw(b).ellipse([1000, 1000, 1008, 1008], fill=(0, 0, 0))
b_path = os.path.join(tmp, "b.png"); b.save(b_path)

out = run(["diff", a_path, b_path])  # default --max 400 (lo que antes borraba la aguja)
# 1) el % puede ser bajisimo, pero NO debe decir 0 divergentes y debe AVISAR aguja
line = [l for l in out.splitlines() if "metricas" in l]
m = json.loads(line[0].split("metricas: ")[1]) if line else {}
check("diff detecta la aguja de 8px (n_div>0 a resolucion alta)", m.get("px_divergentes_n", 0) > 0, out)
check("diff AVISA de cambio localizado (no 'identico')", "cambio LOCALIZADO" in out, out)
check("diff mide a resolucion alta, no 400", m.get("res_medida", "").startswith("1600"), out)

# 2) imagenes identicas -> sin avisos de aguja/sutil
out2 = run(["diff", a_path, a_path])
check("diff identicas: sin falso aviso de aguja", "cambio LOCALIZADO" not in out2, out2)

# 3) cambio sutil de tono global (>12 pero <30) -> avisa 'sutil'
c = Image.new("RGB", (2000, 2000), (40, 42, 46)); ImageDraw.Draw(c).rectangle([400,400,1600,1600], fill=(168,170,174))
c_path = os.path.join(tmp, "c.png"); c.save(c_path)
out3 = run(["diff", a_path, c_path])
check("diff cambio de tono -> lo reporta (no lo esconde)",
      "sutil" in out3 or json.loads([l for l in out3.splitlines() if "metricas" in l][0].split("metricas: ")[1])["px_divergentes_n"] > 0, out3)

print(f"\n{sum(OK)}/{len(OK)} PASS")
sys.exit(0 if all(OK) else 1)
