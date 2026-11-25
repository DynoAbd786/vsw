"""Open the newest vsw result in a 3D window: python scripts/view.py runs/try/0065"""
import glob
import sys

import pyvista as pv

folder = sys.argv[1] if len(sys.argv) > 1 else "runs/try"
runs = sorted(glob.glob(f"{folder}/**/combined.vtm", recursive=True))
if not runs:
    sys.exit(f"no combined.vtm under {folder}; run `vsw deploy ... --out {folder}` first")
m = pv.read(runs[-1])
print("showing", runs[-1])
p = pv.Plotter(title="vsw: " + runs[-1])
p.add_mesh(m["vessel"], color="#cfe0e3", opacity=0.35, smooth_shading=True)
p.add_mesh(m["stent"], color="#e39a2d", smooth_shading=True)
p.show()
