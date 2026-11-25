import numpy as np
import pytest
import pyvista as pv

from conftest import cylinder_points, shift_z
from vsw.braid import lay_braid
from vsw.device import BraidedDevice
from vsw.export import fluid_solid, mesh_report, stent_mesh, wire_tube, write_combined


def test_wire_tube_closed_and_right_volume():
    s = np.linspace(0, 1, 2000)
    c = np.c_[np.cos(6 * np.pi * s), np.sin(6 * np.pi * s), -15 + 30 * s]
    t = wire_tube(c, 0.015)
    rep = mesh_report(t)
    assert rep["open_edges"] == 0 and rep["manifold"] and rep["bodies"] == 1
    length = np.linalg.norm(np.diff(c, axis=0), axis=1).sum()
    assert rep["volume"] == pytest.approx(length * 4 * 0.015 ** 2 * np.sin(np.pi / 4), rel=0.02)


@pytest.fixture(scope="module")
def braid_in_tube():
    dev = BraidedDevice(4.0, 20.0)
    pts, u = cylinder_points(dev.rated_envelope_radius - 0.0006, 30.0)   # just inside the 128-gon facets
    b = shift_z(lay_braid(pts, u, dev, 0.0), -10.0)                      # centre the 20 mm braid on z=0
    vessel = pv.Cylinder(direction=(0, 0, 1), radius=2.0, height=40, resolution=128).triangulate()
    return dev, b, vessel


def test_fluid_solid_straight(braid_in_tube):
    dev, b, vessel = braid_in_tube
    f = fluid_solid(vessel, b, dev)
    rep = mesh_report(f)
    assert rep["open_edges"] == 0 and rep["manifold"] and rep["bodies"] == 1
    wires_vol = sum(mesh_report(wire_tube(w, dev.wire_radius))["volume"] for w in b.wires)
    assert vessel.volume - rep["volume"] == pytest.approx(wires_vol, rel=0.15)  # crossings overlap in the union


def test_combined_has_two_blocks(braid_in_tube, tmp_path):
    dev, b, vessel = braid_in_tube
    stent = stent_mesh(b, dev)
    assert mesh_report(stent)["open_edges"] == 0
    write_combined(tmp_path / "combined.vtm", vessel, stent)
    mb = pv.read(tmp_path / "combined.vtm")
    assert list(mb.keys()) == ["vessel", "stent"]
    assert mb["stent"].n_cells == stent.n_cells


def test_cavity_is_not_a_second_body():
    outer = pv.Cube(x_length=4, y_length=4, z_length=4).triangulate()
    inner = pv.Cube(x_length=1, y_length=1, z_length=1).triangulate()
    inner = pv.PolyData.from_regular_faces(inner.points, inner.faces.reshape(-1, 4)[:, :0:-1])  # inward-facing
    rep = mesh_report(pv.merge([outer, inner], merge_points=False))
    assert rep["bodies"] == 1
    assert rep["volume"] == pytest.approx(64 - 1, rel=1e-6)


def test_tiny_pockets_are_dropped_from_fluid():
    dev = BraidedDevice(4.0, 20.0)
    big = pv.Cube(x_length=10, y_length=10, z_length=10).triangulate()
    tiny = pv.Cube(center=(20, 0, 0), x_length=0.004, y_length=0.004, z_length=0.004).triangulate()  # 6.4e-8 mm³
    capped = pv.merge([big, tiny], merge_points=False)
    s = np.linspace(0, 1, 200)
    wire = np.c_[np.zeros_like(s), np.zeros_like(s), -3 + 6 * s]
    from vsw.braid import Braid
    b = Braid(wires=[wire], uv=[np.zeros((200, 2))], direction=np.array([1]), design_length=6.0, u_start=0.0)
    f = fluid_solid(capped, b, dev)
    assert mesh_report(f)["bodies"] == 1
    assert f.field_data["dropped_pocket_volume"][0] == pytest.approx(6.4e-8, rel=0.01)


def test_tube_survives_a_zero_length_segment():
    # review I5: a wire ending a hair past a ring collapses to a repeated point after float32
    c = np.c_[np.zeros(50), np.zeros(50), np.linspace(0, 5, 50)]
    c = np.r_[c, c[-1:]]
    t = wire_tube(c, 0.015)
    assert np.isfinite(t.points).all() and t.n_open_edges == 0
