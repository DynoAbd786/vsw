"""Run every vessel in a folder and write the pass-rate report."""
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from vsw.aneurysm import read_points
from vsw.pipeline import deploy_case

CATEGORIES = ("within_limits", "with_findings", "failed", "could_not_deploy", "error")
SUFFIXES = {".vtp", ".stl", ".obj", ".vtk"}


@dataclass
class BatchReport:
    total: int
    counts: dict[str, int]
    pass_rate: float
    rows: list[dict]


def model_files(models_dir: Path) -> list[Path]:
    return sorted(p for p in Path(models_dir).iterdir() if p.suffix.lower() in SUFFIXES)


def run_batch(models_dir: Path, points_csv: Path, out_root: Path) -> BatchReport:
    out_root = Path(out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    points = read_points(points_csv)
    rows = []
    for path in model_files(models_dir):
        case = path.stem
        if case not in points:
            rows.append({"case_id": case, "category": "could_not_deploy", "failing_checks": [], "coverage": None,
                         "seconds": 0.0, "run_dir": None, "message": "no aneurysm point in the points file"})
            continue
        point, inlet = points[case]
        r = deploy_case(path, point, out_root, case_id=case, inlet_near=inlet)
        m = r.metrics
        rows.append({"case_id": case, "category": r.category,
                     "failing_checks": [c["name"] for c in m.get("checks", []) if c["passed"] is False],
                     "coverage": m.get("coverage"), "seconds": m.get("timings", {}).get("total"),
                     "run_dir": str(r.run_dir),
                     "message": m.get("error") or m.get("could_not_deploy")
                     or "; ".join(w["message"] for w in m.get("warnings", []))})
    counts = {c: sum(r["category"] == c for r in rows) for c in CATEGORIES}
    total = len(rows)
    report = BatchReport(total=total, counts=counts, pass_rate=counts["within_limits"] / total if total else 0.0, rows=rows)
    (out_root / "report.json").write_text(json.dumps(asdict(report), indent=2))
    (out_root / "report.md").write_text(_markdown(report))
    return report


def _markdown(r: BatchReport) -> str:
    order = {c: k for k, c in enumerate(("error", "failed", "could_not_deploy", "with_findings", "within_limits"))}
    lines = [f"# Batch report", "",
             f"**within limits {r.counts['within_limits']} / total {r.total} ({r.pass_rate:.0%})**", "",
             "Within limits: every check inside its usual limit and no plan warnings. With findings: deployed, but "
             "the anatomy is outside the device's usual limits somewhere (a finding, not a fault).", "",
             "| category | count |", "|---|---|"]
    lines += [f"| {c} | {r.counts[c]} |" for c in CATEGORIES]
    lines += ["", "| case | category | failing checks | coverage | seconds | note |", "|---|---|---|---|---|---|"]
    for row in sorted(r.rows, key=lambda x: (order[x["category"]], x["case_id"])):
        cov = "" if row["coverage"] is None else f"{row['coverage']:.1%}"
        sec = "" if row["seconds"] is None else f"{row['seconds']:.1f}"
        note = (row.get("message") or "").splitlines()[0][:120] if row.get("message") else ""
        lines.append(f"| {row['case_id']} | {row['category']} | {', '.join(row['failing_checks'])} | {cov} | {sec} | {note} |")
    return "\n".join(lines) + "\n"
