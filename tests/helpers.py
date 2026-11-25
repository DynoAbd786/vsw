"""Shared test helpers (imported as `helpers`, not from conftest: two conftest.py files share that name)."""
import pytest


def fixed_placement(vessel, device, s_start, s_end, path_index=None, aneurysm_point=(0.0, 0.0, 0.0)):
    """Placement built directly (no sizing). Default path: the one whose last point has the largest z."""
    import numpy as np
    from vsw.placement import Placement
    if path_index is None:
        path_index = int(np.argmax([p.points[-1][2] for p in vessel.paths]))
    return Placement(path_index=path_index, path=vessel.paths[path_index], s_start=float(s_start),
                     s_end=float(s_end), neck_span=(float(s_start), float(s_end)), device=device,
                     aneurysm_point=np.asarray(aneurysm_point, float))


def cylinder_points(radius, length, du=0.05, n_v=96):
    """Analytic envelope: rows along z from 0 to `length`. Returns (points (n_u,n_v,3), u (n_u,))."""
    import numpy as np
    u = np.linspace(0.0, length, int(round(length / du)) + 1)
    th = 2 * np.pi * np.arange(n_v) / n_v
    pts = np.stack(np.broadcast_arrays(radius * np.cos(th)[None, :], radius * np.sin(th)[None, :], u[:, None]), axis=-1)
    return pts.astype(float), u


def shift_z(braid, dz):
    """Copy of a Braid moved along z."""
    import dataclasses
    import numpy as np
    return dataclasses.replace(braid, wires=[w + np.array([0.0, 0.0, dz]) for w in braid.wires])
