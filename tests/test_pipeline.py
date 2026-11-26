import json

import numpy as np
import pytest
import pyvista as pv

from shapes import side_aneurysm, side_aneurysm_with_branch
from vsw.cli import main
from vsw.pipeline import deploy_case


@pytest.mark.vmtk
def test_deploy_side_aneurysm_end_to_end(tmp_path):
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    code = main(["deploy", str(src), "--aneurysm", "0,7,0", "--inlet-near", "0,0,-18", "--out", str(tmp_path / "runs")])
    run = next((tmp_path / "runs" / "side").iterdir())
    m = json.loads((run / "metrics.json").read_text())
    assert code == 0, m
    for f in ["combined.vtm", "fluid.stl", "centreline.vtp", "placement.json", "metrics.json", "frames/envelope.npz"]:
        assert (run / f).exists(), f
    assert m["category"] == "within_limits" and 0.2 < m["coverage"] < 0.4
    assert pv.read(run / "fluid.stl").n_open_edges == 0


@pytest.mark.vmtk
def test_deploy_across_side_branch_passes(tmp_path):
    src = tmp_path / "sab.vtp"
    side_aneurysm_with_branch().save(src)
    code = main(["deploy", str(src), "--aneurysm", "0,7,0", "--inlet-near", "0,0,-18",
                 "--length", "14", "--diameter", "4.0", "--out", str(tmp_path / "runs")])
    m = json.loads(next((tmp_path / "runs" / "sab").glob("*/metrics.json")).read_text())
    assert code == 0, m
    assert all(c["passed"] for c in m["checks"]) and m["openings"]["branch_cells"] > 0


@pytest.mark.vmtk
def test_vessel_wider_than_any_device_deploys_with_findings(tmp_path):
    # user-led: a 6 mm vessel gets the largest device and a warning, not a refusal
    src = tmp_path / "wide.vtp"
    side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0).save(src)
    assert main(["deploy", str(src), "--aneurysm", "0,10,0", "--inlet-near", "0,0,-18", "--out", str(tmp_path)]) == 1
    m = json.loads(next((tmp_path / "wide").glob("*/metrics.json")).read_text())
    assert m["category"] == "with_findings" and m["device"]["diameter"] == 5.0
    assert "diameter" in [w["code"] for w in m["warnings"]]


def test_error_never_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("VSW_VMTK_PYTHON", "/nonexistent/python")
    src = tmp_path / "s.vtp"
    side_aneurysm().save(src)
    r = deploy_case(src, np.array([0, 7.0, 0]), tmp_path)
    assert r.category == "error" and "setup_envs.sh" in r.metrics["error"]


@pytest.mark.vmtk
def test_worker_traceback_reaches_metrics(tmp_path):
    # review I7: a VMTK failure keeps the worker's own traceback. Two separate triangles: two open ends
    # (an inlet and an outlet, so the roles check passes) that VMTK cannot join with a centreline.
    tri = pv.PolyData.from_regular_faces(np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0.0],
                                                   [20, 0, 0], [30, 0, 0], [20, 10, 0.0]]),
                                         np.array([[0, 1, 2], [3, 4, 5]]))
    src = tmp_path / "tri.vtp"
    tri.save(src)
    r = deploy_case(src, np.array([1.0, 1.0, 0]), tmp_path)
    assert r.category == "error" and "produced no centrelines" in r.metrics["worker_traceback"]


@pytest.mark.vmtk
def test_deploy_placement_matches_deploy_case(side_vessel):
    from vsw.pipeline import deploy_placement
    from vsw.placement import plan_placement
    dep = deploy_placement(side_vessel, plan_placement(side_vessel, np.array([0, 7.0, 0])))
    assert dep.passed
    assert [c.name for c in dep.checks] == ["no_penetration", "apposition", "wire_lengths", "spacing", "kinks",
                                            "converged", "outputs", "aneurysm_opening", "end_squeeze"]
    assert 0.15 < dep.coverage < 0.4 and dep.fluid is not None


def test_vmtk_version_is_asked_once_per_process(monkeypatch):
    import vsw.bridge
    from vsw import pipeline
    calls = []
    monkeypatch.setattr(vsw.bridge, "run_job", lambda *a, **k: calls.append(a) or ({}, {"vmtk": "x"}))
    pipeline._vmtk_env_version.cache_clear()
    v1, v2 = pipeline._versions(), pipeline._versions()
    assert v1["vmtk_env"] == v2["vmtk_env"] == {"vmtk": "x"}
    assert len(calls) == 1



@pytest.mark.vmtk
def test_braid_starts_at_the_planned_far_end(side_vessel):
    from vsw.pipeline import deploy_placement
    from vsw.placement import plan_placement
    p = plan_placement(side_vessel, np.array([0, 7.0, 0]))
    dep = deploy_placement(side_vessel, p)
    far = [p.path.project(w[0])[0] for w in dep.braid.wires]
    assert np.allclose(far, p.s_end, atol=0.15)    # 3 rings: the anchor snaps to a ring; jittered centreline
    assert dep.passed


@pytest.mark.vmtk
def test_replay_braids_follow_the_unsheathing(side_vessel):
    from vsw.pipeline import deploy_placement, replay_braids
    from vsw.placement import plan_placement
    p = plan_placement(side_vessel, np.array([0, 7.0, 0]))
    dep = deploy_placement(side_vessel, p)
    frames = replay_braids(dep)
    assert len(frames) == len(dep.expansion.frames)
    assert all(len(f) == 48 for f in frames)
    def radius(wires):
        pts = np.concatenate(wires)
        return np.hypot(pts[:, 0], pts[:, 1])                   # the side tube's axis is z
    assert radius(frames[0]).max() < 0.35                        # all crimped at the start
    assert radius(frames[-1]).max() > 1.9                        # open at the end
    lengths = [np.linalg.norm(np.diff(w, axis=0), axis=1).sum() for w in frames[-1]]
    assert np.allclose(lengths, p.device.wire_length, rtol=0.01)


@pytest.mark.vmtk
def test_braid_running_past_the_vessel_start_cannot_deploy(straight_vessel):
    # review: the braid is laid upstream now, so it can only run off at the vessel start
    from helpers import fixed_placement
    from vsw.device import BraidedDevice
    from vsw.pipeline import CannotDeploy, deploy_placement
    p = fixed_placement(straight_vessel, BraidedDevice(5.0, 35.0), 5.0, 40.0)   # oversized: it lengthens a lot
    with pytest.raises(CannotDeploy, match="vessel start"):
        deploy_placement(straight_vessel, p)



@pytest.mark.vmtk
def test_deploy_without_an_aneurysm(tmp_path):
    from vsw.pipeline import deploy_case
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    r = deploy_case(src, None, tmp_path, inlet_near=np.array([0, 0, -18.0]), far_end=23.0, path_index=0)
    assert r.category in ("within_limits", "with_findings"), r.metrics
    assert r.metrics["placement"]["s_end"] == 23.0
    assert [o["label"] for o in r.metrics["openings_covered"]] == ["branch"]          # the sac, unnamed
    assert [c for c in r.metrics["checks"] if c["name"] == "aneurysm_opening"][0]["passed"] is None


@pytest.mark.vmtk
def test_warning_plan_deploys_with_findings(tmp_path):
    from shapes import side_aneurysm_tapered
    from vsw.pipeline import deploy_case
    src = tmp_path / "tapered.vtp"
    side_aneurysm_tapered().save(src)
    r = deploy_case(src, np.array([0, 7.0, 0]), tmp_path, inlet_near=np.array([0, 0, -18.0]))
    assert r.category == "with_findings", r.metrics
    assert "taper" in [w["code"] for w in r.metrics["warnings"]]


@pytest.mark.vmtk
def test_blocked_plan_is_could_not_deploy(tmp_path):
    from vsw.pipeline import deploy_case
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    r = deploy_case(src, None, tmp_path, inlet_near=np.array([0, 0, -18.0]), far_end=100.0, path_index=0)
    assert r.category == "could_not_deploy" and "past the end" in r.metrics["could_not_deploy"]


@pytest.mark.vmtk
def test_cli_far_end_without_aneurysm(tmp_path):
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    code = main(["deploy", str(src), "--far-end", "23", "--path", "0", "--inlet-near", "0,0,-18",
                 "--out", str(tmp_path / "runs")])
    m = json.loads(next((tmp_path / "runs" / "side").glob("*/metrics.json")).read_text())
    assert code in (0, 1) and m["placement"]["s_end"] == 23.0 and m["aneurysm_point"] is None


@pytest.mark.vmtk
def test_cli_from_inlet_to_outlet(tmp_path):
    from shapes import h_vessel
    from vsw.vessel import find_open_ends
    src = tmp_path / "h.vtp"
    s = h_vessel()
    s.save(src)
    ends = find_open_ends(s)
    inlets = [k for k, e in enumerate(ends) if e.centre[2] < 0]
    outlets = [k for k, e in enumerate(ends) if e.centre[2] > 0]
    i, o = inlets[1], outlets[0]
    code = main(["deploy", str(src), "--far-end", "25", "--from-inlet", str(i), "--to-outlet", str(o),
                 "--inlet-near=-6,0,-15", "--inlet-near=6,0,-15", "--out", str(tmp_path / "runs")])
    m = json.loads(next((tmp_path / "runs" / "h").glob("*/metrics.json")).read_text())
    assert code in (0, 1), m
    assert (m["placement"]["path_inlet"], m["placement"]["path_outlet"]) == (i, o)


def test_cli_needs_aneurysm_or_far_end(tmp_path, capsys):
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    assert main(["deploy", str(src), "--out", str(tmp_path / "runs")]) == 2
    assert "give --aneurysm for a suggestion or --far-end to place" in capsys.readouterr().err


@pytest.mark.vmtk
def test_cli_blocked_far_end_exits_2(tmp_path):
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    assert main(["deploy", str(src), "--far-end", "100", "--path", "0", "--inlet-near", "0,0,-18",
                 "--out", str(tmp_path / "runs")]) == 2



@pytest.mark.vmtk
def test_far_end_placement_keeps_the_marked_aneurysm(tmp_path):
    # review I4: placing by far end dropped the neck, so Auto ignored the opening and nothing warned
    from vsw.pipeline import deploy_case
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    r = deploy_case(src, np.array([0, 7.0, 0]), tmp_path, inlet_near=np.array([0, 0, -18.0]), far_end=19.0,
                    path_index=0)                                   # the far end sits inside the opening
    pm = r.metrics["placement"]
    assert pm["neck_span"] is not None
    assert "length" in [w["code"] for w in pm["warnings"]]
