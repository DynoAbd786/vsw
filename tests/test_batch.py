import json

import pytest

from shapes import side_aneurysm, straight_tube
from vsw.batch import run_batch
from vsw.cli import main

pytestmark = pytest.mark.vmtk


def _models(tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    side_aneurysm().save(models / "a_side.vtp")
    side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0).save(models / "b_wide.vtp")
    straight_tube().save(models / "c_nopoint.vtp")
    csv = tmp_path / "points.csv"
    csv.write_text("case_id,x,y,z,source,inlet_x,inlet_y,inlet_z\n"
                   "a_side,0,7,0,checked,0,0,-18\n"
                   "b_wide,0,10,0,checked,0,0,-18\n")
    return models, csv


def test_batch_counts_everything(tmp_path):
    models, csv = _models(tmp_path)
    r = run_batch(models, csv, tmp_path / "runs")
    assert r.total == 3
    assert r.counts == {"within_limits": 1, "with_findings": 1, "failed": 0, "could_not_deploy": 1, "error": 0}
    md = (tmp_path / "runs" / "report.md").read_text()
    assert "within limits 1 / total 3" in md
    for c in ("within_limits", "with_findings", "failed", "could_not_deploy", "error"):
        assert f"| {c} |" in md
    assert md.index("c_nopoint") < md.index("a_side")          # failures listed first
    rep = json.loads((tmp_path / "runs" / "report.json").read_text())
    assert rep["total"] == 3 and len(rep["rows"]) == 3


def test_points_command_writes_guesses(tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    side_aneurysm().save(models / "a_side.vtp")
    assert main(["points", str(models), "--out", str(tmp_path / "pts")]) == 0
    rows = (tmp_path / "pts" / "guesses.csv").read_text().splitlines()
    assert rows[0].startswith("case_id,x,y,z,source") and rows[1].startswith("a_side,")
    assert (tmp_path / "pts" / "a_side.png").stat().st_size > 1000
