"""The expansion replay player, on a small stand-in deployment (no VMTK, no GPU)."""
from types import SimpleNamespace

import numpy as np
import pytest

from vsw.vessel import Path


def _dep(n_frames=6, n_u=5):
    s = np.linspace(0.0, 40.0, 81)
    path = Path(points=np.c_[np.zeros_like(s), np.zeros_like(s), s], radius=np.full_like(s, 2.0), s=s)
    u = np.linspace(20.0, 30.0, n_u)
    front = np.r_[n_u, np.linspace(n_u - 1, 0, n_frames - 2).round().astype(int), 0]
    return SimpleNamespace(expansion=SimpleNamespace(front=front, frames=np.zeros((n_frames, n_u, 4, 3))),
                           envelope=SimpleNamespace(u=u), placement=SimpleNamespace(path=path))


def _wires(n_frames=6):
    return [[np.array([[0, 1.0, 20.0 + i], [0, 1.0, 21.0 + i]])] for i in range(n_frames)]


@pytest.fixture
def player(qtbot):
    from fake_viewer import FakeViewer
    from vsw.app.replay import ReplayPlayer
    fv = FakeViewer()
    p = ReplayPlayer(fv)
    dep = _dep()
    p.load(dep, _wires(), is_current=lambda d: d is dep, autoplay=False)
    return p, fv, dep


def _drawn(fv):
    return [c for c in fv.calls if c[0] in ("show_replay_frame", "show_result")][-1]


def test_catheter_runs_from_the_inlet_to_the_release_front():
    from vsw.app.replay import catheter_tip, catheter_line
    dep = _dep()
    assert catheter_tip(dep, 0) == pytest.approx(30.0)          # nothing out yet: tip at the far end
    assert catheter_tip(dep, len(dep.expansion.front) - 1) == pytest.approx(20.0)
    line = catheter_line(dep.placement.path, 25.0)
    assert line[0][2] == pytest.approx(0.0) and line[-1][2] == pytest.approx(25.0)


def test_load_shows_the_first_frame(player):
    p, fv, _ = player
    assert p.n == 6 and p.index == 0 and not p.playing
    name, (wires, catheter) = _drawn(fv)
    assert name == "show_replay_frame" and wires[0][0][2] == 20.0 and catheter[-1][2] == pytest.approx(30.0)


def test_seek_and_step(player):
    p, fv, _ = player
    p.seek(3)
    assert p.index == 3 and _drawn(fv)[1][0][0][0][2] == 23.0
    p.step(1)
    assert p.index == 4
    p.step(-2)
    assert p.index == 2
    p.step(-10)
    assert p.index == 0


def test_last_frame_is_the_deployed_stent(player):
    p, fv, dep = player
    p.seek(p.n - 1)
    assert fv.calls[-1] == ("show_result", (dep,))


def test_play_runs_to_the_end_and_stops(qtbot, player):
    p, fv, dep = player
    p.set_speed(4.0)
    p.play()
    qtbot.waitUntil(lambda: not p.playing, timeout=3000)
    assert p.index == p.n - 1 and fv.calls[-1] == ("show_result", (dep,))


def test_loop_starts_again(qtbot, player):
    p, _, _ = player
    p.set_speed(4.0)
    p.set_loop(True)
    p.seek(p.n - 2)
    p.play()
    qtbot.waitUntil(lambda: p.index < p.n - 2, timeout=3000)
    assert p.playing
    p.pause()


def test_speed_sets_the_frame_interval(player):
    from vsw.app.replay import BASE_MS
    p, _, _ = player
    p.set_speed(2.0)
    assert p.interval_ms() == BASE_MS // 2
    p.set_speed(0.5)
    assert p.interval_ms() == BASE_MS * 2


def test_play_from_the_end_starts_over(player):
    p, _, _ = player
    p.seek(p.n - 1)
    p.play()
    assert p.index == 0 and p.playing
    p.pause()


def test_a_stale_deployment_is_never_drawn(player):
    p, fv, dep = player
    p._is_current = lambda d: False          # the plan changed: the session no longer has this deployment
    n = len(fv.calls)
    p.seek(p.n - 1)
    assert fv.calls[n:] == [] and p.dep is None and p.n == 0


def test_one_x_is_the_old_half_speed(player):
    # 1x plays at the pace the old 0.5x did (one frame every 80 ms); the other speeds scale with it
    p, _, _ = player
    assert p.speed == 1.0 and p.interval_ms() == 80
    p.set_speed(4.0)
    assert p.interval_ms() == 20
