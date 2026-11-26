"""`vsw` command line."""
import argparse
import sys

import numpy as np

EXIT = {"within_limits": 0, "with_findings": 1, "could_not_deploy": 2, "failed": 3, "error": 3}


def _point(text: str) -> np.ndarray:
    parts = [float(x) for x in text.split(",")]
    if len(parts) != 3:
        raise argparse.ArgumentTypeError(f"expected X,Y,Z, got {text!r}")
    return np.array(parts)


def _cmd_doctor(args) -> int:
    from vsw.doctor import run_doctor
    results = run_doctor()
    for name, ok, detail in results:
        print(f"{'ok ' if ok else 'BAD'}  {name:12s} {detail}")
    return 0 if all(ok for _, ok, _ in results) else 1


def _cmd_deploy(args) -> int:
    from vsw.device import BraidedDevice
    from vsw.pipeline import deploy_case
    if (args.diameter is None) != (args.length is None):
        print("give both --diameter and --length, or neither", file=sys.stderr)
        return EXIT["error"]
    if args.aneurysm is None and args.far_end is None:
        print("give --aneurysm for a suggestion or --far-end to place", file=sys.stderr)
        return EXIT["could_not_deploy"]
    if (args.from_inlet is None) != (args.to_outlet is None) or (args.from_inlet is not None and args.path is not None):
        print("give --from-inlet with --to-outlet, or --path, not both", file=sys.stderr)
        return EXIT["error"]
    device = BraidedDevice(args.diameter, args.length) if args.diameter is not None else None
    seeds = None
    if args.inlet_point is not None or args.outlet_point:
        if args.inlet_point is None or not args.outlet_point:
            print("--inlet-point needs at least one --outlet-point (and the other way round)", file=sys.stderr)
            return EXIT["error"]
        seeds = (args.inlet_point, args.outlet_point)
    r = deploy_case(args.surface, args.aneurysm, args.out,
                    inlet_near=None if args.inlet_near is None else np.array(args.inlet_near), path_index=args.path,
                    device=device, scale=args.scale, seeds=seeds, centre_s=args.centre, far_end=args.far_end,
                    from_inlet=args.from_inlet, to_outlet=args.to_outlet)
    print(f"{r.case_id}: {r.category}")
    for c in r.metrics.get("checks", []):
        mark = "n/a " if c["passed"] is None else "ok  " if c["passed"] else ("FAIL" if c["kind"] == "tool" else "over")
        print(f"  {mark} {c['name']:15s} {c['value']:.4g} (limit {c['limit']:.4g}) {c['detail']}")
    if r.metrics.get("coverage") is not None:
        print(f"  metal coverage over the opening: {r.metrics['coverage']:.1%}")
    for w in r.metrics.get("warnings", []):
        print(f"  warning: {w['message']}")
    for key in ("could_not_deploy", "error"):
        if key in r.metrics:
            print(f"  {r.metrics[key]}")
    print(f"  results: {r.run_dir}")
    return EXIT[r.category]


def _cmd_points(args) -> int:
    import csv
    from pathlib import Path

    import pyvista as pv

    from vsw.aneurysm import POINT_COLUMNS, guess_aneurysm_point
    from vsw.batch import model_files
    from vsw.vessel import load_surface, prepare_vessel
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "guesses.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(POINT_COLUMNS)
        for path in model_files(Path(args.models_dir)):
            case = path.stem
            try:
                v = prepare_vessel(load_surface(path))
                p = guess_aneurysm_point(v)
            except Exception as e:
                print(f"{case}: no guess ({type(e).__name__}: {e})")
                continue
            w.writerow([case, *(f"{x:.4f}" for x in p), "guess", "", "", ""])
            pl = pv.Plotter(off_screen=True, window_size=(800, 600))
            pl.add_mesh(v.surface, color="lightgrey", opacity=0.6)
            pl.add_mesh(pv.Sphere(radius=0.6, center=p), color="red")
            pl.add_text(case, font_size=14)
            pl.camera.focal_point = p
            pl.screenshot(str(out / f"{case}.png"))
            pl.close()
            print(f"{case}: guess {np.round(p, 2).tolist()}")
    return 0


def _cmd_batch(args) -> int:
    from vsw.batch import run_batch
    r = run_batch(args.models_dir, args.points, args.out)
    print(f"within limits {r.counts['within_limits']} / total {r.total} ({r.pass_rate:.0%}); {r.counts}")
    print(f"report: {args.out}/report.md")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vsw", description="Virtual flow-diverter deployment")
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("doctor", help="check both environments")
    d.set_defaults(func=_cmd_doctor)
    dp = sub.add_parser("deploy", help="deploy a stent into one vessel surface")
    dp.add_argument("surface")
    dp.add_argument("--aneurysm", type=_point, help="a point on the aneurysm, X,Y,Z in mm (for a suggested stent)")
    dp.add_argument("--far-end", type=float, help="place the stent's far (downstream) end here, mm along the path")
    dp.add_argument("--inlet-near", type=_point, action="append",
                    help="the open end nearest this point is an inlet (repeat for several inlets)")
    dp.add_argument("--inlet-point", type=_point, help="inlet seed for a surface with no open ends")
    dp.add_argument("--outlet-point", type=_point, action="append", default=[], help="outlet seed (repeatable)")
    dp.add_argument("--path", type=int, help="centreline path index to stent along")
    dp.add_argument("--from-inlet", type=int, help="open-end index of the inlet the catheter comes from")
    dp.add_argument("--to-outlet", type=int, help="open-end index of the outlet the stent runs towards")
    dp.add_argument("--centre", type=float, help="centre of the stent, mm along the path")
    dp.add_argument("--diameter", type=float, help="rated device diameter, mm")
    dp.add_argument("--length", type=float, help="rated device length, mm")
    dp.add_argument("--scale", type=float, default=1.0, help="multiply coordinates (1000 for metres)")
    dp.add_argument("--out", default="runs", help="output folder")
    dp.set_defaults(func=_cmd_deploy)
    pt = sub.add_parser("points", help="guess an aneurysm point per vessel and render a picture of each")
    pt.add_argument("models_dir")
    pt.add_argument("--out", required=True)
    pt.set_defaults(func=_cmd_points)
    b = sub.add_parser("batch", help="deploy into every vessel in a folder and write the pass-rate report")
    b.add_argument("models_dir")
    b.add_argument("--points", required=True, help="CSV: case_id,x,y,z,source,inlet_x,inlet_y,inlet_z")
    b.add_argument("--out", default="runs")
    b.set_defaults(func=_cmd_batch)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
