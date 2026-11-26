"""Automatic stent placement across the aneurysm opening along one centreline path."""
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import median_filter
import vtk

from vsw.device import RATED_DIAMETERS, RATED_LENGTHS, BraidedDevice
from vsw.vessel import Path, Vessel

MAX_POINT_DISTANCE = 10.0   # mm from the nearest path
NECK_SEARCH = 15.0          # mm each side of the aneurysm's position along the path
NECK_RATIO = 1.5            # ray hit distance / local radius above which the wall is "open"
ANCHOR_STEP = 0.25          # mm between centreline points tested for line of sight to the aneurysm
SIGHT_RANGE = 25.0          # mm; centreline points further from the aneurysm point are not tested
VISIBILITY_MARGIN = 0.3     # mm short of the aneurysm point (it lies on the wall itself)
MAX_COMPRESSION = 0.30      # a stent end may be at most 30% narrower than the device (Li et al. 2024 deployed
                            # braided devices up to 30% below resting size; the Pipeline IFU gives no taper limit)
MIN_VESSEL = 2.0            # mm; smallest parent vessel in the Pipeline's labelled range (2.0–5.0 mm)
END_ZONE = 1.0              # mm at each stent end over which the end diameter is averaged
NECK_SNAP = 3.0             # mm along the path to look for the opening when the anchor sits at its rim
DOWNSTREAM_WINDOW = 15.0    # mm past the anchor over which paths sharing it are compared (where the stent lands)
SLIDE_STEP = 0.25           # mm between the positions tried when the stent centred on the opening does not fit
MAX_SLIDE = 15.0            # mm either way; every position tried still covers the opening and both landing zones
DESPIKE_DIAMETERS = 2.0     # sizing reads the inscribed radius median-filtered over this many vessel diameters


class PlacementError(ValueError):
    pass


class OutOfDeviceRange(ValueError):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason  # "diameter" | "length" | "vessel end"


@dataclass(frozen=True)
class PlanWarning:
    code: str      # diameter | taper | length | aneurysm_far | no_neck
    message: str


@dataclass(frozen=True)
class Placement:
    path_index: int
    path: Path
    s_start: float
    s_end: float
    neck_span: tuple[float, float] | None
    device: BraidedDevice
    aneurysm_point: np.ndarray | None
    warnings: tuple[PlanWarning, ...] = ()
    blocked: str | None = None     # why it cannot be deployed at all (it runs past an end of the path)


def _locator(vessel: Vessel) -> vtk.vtkOBBTree:
    """Ray-test tree of the vessel wall, built once per vessel (re-planning while a slider moves reuses it)."""
    tree = vessel.__dict__.get("_obb_tree")
    if tree is None:
        tree = vtk.vtkOBBTree()
        tree.SetDataSet(vessel.surface)
        tree.BuildLocator()
        vessel.__dict__["_obb_tree"] = tree
    return tree


def opened_profile(placement: "Placement", n: int = 120) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(arc length, centreline point, radius) along the planned stent, with the radius it is expected to open
    to: its rated radius where the vessel is wider, else the vessel's inscribed radius (also across a side
    opening, where the far wall still holds it). For previews; the deployment itself finds the wall exactly."""
    path = placement.path
    s = np.linspace(max(placement.s_start, 0.0), min(placement.s_end, path.length), n)
    pts = np.array([path.point_at(x) for x in s])
    r = np.minimum(placement.device.diameter / 2, np.array([path.radius_at(x) for x in s]))
    return s, pts, r


def _visible(tree: vtk.vtkOBBTree, o: np.ndarray, target: np.ndarray) -> bool:
    """True when the straight line from `o` to just short of `target` crosses no wall."""
    d = target - o
    L = np.linalg.norm(d)
    if L < 1e-9:
        return True
    end = o + d * max(0.0, (L - VISIBILITY_MARGIN) / L)
    hits = vtk.vtkPoints()
    tree.IntersectWithLine(o, end, hits, None)
    return hits.GetNumberOfPoints() == 0


def locate_anchor(vessel: Vessel, aneurysm_point: np.ndarray, path_index: int | None = None,
                  tree: vtk.vtkOBBTree | None = None) -> tuple[int, float]:
    """(path index, arc length) of the centreline point the aneurysm hangs off.

    The parent is the widest centreline that can see the aneurysm point through the lumen (the neck joins
    the sac to the parent). The nearest centreline is often a thin branch running past the dome, which is
    why distance alone failed on most Aneurisk vessels."""
    if path_index is not None and not 0 <= path_index < len(vessel.paths):
        raise PlacementError(f"path {path_index} does not exist (vessel has {len(vessel.paths)} paths)")
    tree = tree or _locator(vessel)
    proj = [p.project(aneurysm_point) for p in vessel.paths]
    best = min(d for _, d in proj)
    if best > MAX_POINT_DISTANCE:
        raise PlacementError(f"the aneurysm point is {best:.1f} mm from the nearest centreline "
                             f"(limit {MAX_POINT_DISTANCE:.0f} mm); is it on this vessel?")
    cands = []  # (radius, -distance, path, s)
    for i, p in enumerate(vessel.paths):
        if path_index is not None and i != path_index:
            continue
        for s in np.arange(0.0, p.length, ANCHOR_STEP):
            o = p.point_at(s)
            dist = float(np.linalg.norm(aneurysm_point - o))
            if dist <= SIGHT_RANGE and _visible(tree, o, aneurysm_point):
                cands.append((p.radius_at(s), -dist, i, float(s)))
    if not cands:  # nothing sees it: fall back to the nearest path
        i = path_index if path_index is not None else int(np.argmin([d for _, d in proj]))
        return i, proj[i][0]
    r_max = max(c[0] for c in cands)
    wide = [c for c in cands if c[0] >= 0.95 * r_max]
    _, _, i, s = max(wide, key=lambda c: c[1])  # nearest among the widest
    if path_index is None:
        # paths sharing this point (common trunk): prefer the one that stays wide where the stent lands.
        # Only the next DOWNSTREAM_WINDOW mm count, and a path that ends inside it counts as zero there:
        # a median over everything downstream favoured a short twig (a few mm of the wide trunk, then the
        # twig) over a long parent that narrows gradually far away (Aneurisk 0001).
        o = vessel.paths[i].point_at(s)
        sharing = [k for k, p in enumerate(vessel.paths) if p.project(o)[1] < 0.05]

        def downstream_radius(k):
            pk = vessel.paths[k]
            ss = pk.project(o)[0] + np.arange(0.0, DOWNSTREAM_WINDOW, ANCHOR_STEP)
            r = np.where(ss <= pk.length, np.interp(ss, pk.s, pk.radius), 0.0)
            return float(np.median(r))

        i = max(sharing, key=downstream_radius)
        s = vessel.paths[i].project(o)[0]
    return i, s


def choose_path(vessel: Vessel, aneurysm_point: np.ndarray, path_index: int | None = None) -> int:
    return locate_anchor(vessel, aneurysm_point, path_index)[0]


def estimate_neck_span(vessel: Vessel, path: Path, aneurysm_point: np.ndarray, s_a: float | None = None,
                       tree: vtk.vtkOBBTree | None = None) -> tuple[float, float]:
    """Arc-length span along `path` where a ray towards the aneurysm leaves the vessel far away."""
    if s_a is None:
        s_a, _ = path.project(aneurysm_point)
    t = path.tangent_at(s_a)
    d = aneurysm_point - path.point_at(s_a)
    d = d - np.dot(d, t) * t
    if np.linalg.norm(d) < 1e-6:
        raise PlacementError("the aneurysm point lies on the centreline; click on the aneurysm wall")
    d /= np.linalg.norm(d)
    tree = tree or _locator(vessel)
    ss = np.arange(max(0.0, s_a - NECK_SEARCH), min(path.length, s_a + NECK_SEARCH) + 1e-9, 0.1)
    opening = np.zeros(len(ss), bool)
    hits = vtk.vtkPoints()
    for k, s in enumerate(ss):
        tk = path.tangent_at(s)
        dk = d - np.dot(d, tk) * tk
        dk /= np.linalg.norm(dk)
        o = path.point_at(s)
        hits.Reset()
        tree.IntersectWithLine(o, o + 60.0 * dk, hits, None)
        h = min((np.linalg.norm(np.array(hits.GetPoint(j)) - o) for j in range(hits.GetNumberOfPoints())),
                default=np.inf)
        opening[k] = h > NECK_RATIO * path.radius_at(s)
    ia = int(np.argmin(np.abs(ss - s_a)))
    if not opening[ia]:
        # the anchor can sit right at the rim, where the sideways ray grazes the wall: use the nearest
        # open sample within NECK_SNAP
        near = np.nonzero(opening & (np.abs(ss - s_a) <= NECK_SNAP))[0]
        if len(near) == 0:
            raise PlacementError("no aneurysm opening found beside the path at the aneurysm point")
        ia = int(near[np.argmin(np.abs(ss[near] - s_a))])
    lo = ia
    while lo > 0 and opening[lo - 1]:
        lo -= 1
    hi = ia
    while hi < len(ss) - 1 and opening[hi + 1]:
        hi += 1
    return float(ss[lo]), float(ss[hi])


def _radii(path: Path, a: float, b: float) -> np.ndarray:
    m = (path.s >= a) & (path.s <= b)
    return path.radius[m] if m.any() else np.array([path.radius_at(np.clip((a + b) / 2, 0, path.length))])


def sizing_profile(path: Path, vessel_radius: float, step: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
    """(arc length, radius) for sizing: the inscribed radius median-filtered over DESPIKE_DIAMETERS vessel
    diameters. The inscribed sphere swells for about a millimetre at a branch junction, a sac edge or a
    second aneurysm (Aneurisk 0002, 0062, 0088b); sized on the raw profile such a spike chose a device too
    big for the vessel around it. A median keeps steps and wide sections longer than half the window."""
    grid = np.arange(0.0, path.length + 1e-9, step)
    r = np.interp(grid, path.s, path.radius)
    k = int(round(DESPIKE_DIAMETERS * 2 * vessel_radius / step)) | 1
    return grid, median_filter(r, size=max(k, 1), mode="nearest")


def plan_placement(vessel: Vessel, aneurysm_point: np.ndarray, path_index: int | None = None,
                   landing: float = 3.0, device: BraidedDevice | None = None,
                   centre_s: float | None = None) -> Placement:
    """Plan the stent over the opening. With `centre_s` the stent sits exactly there (the user's choice).
    Otherwise it is centred on the opening, and if no device fits there it slides along the path in
    SLIDE_STEP steps (nearest first, up to MAX_SLIDE) to the first position that fits while still covering
    the opening plus `landing` on each side, as a clinician would place it (Aneurisk 0001: the centred
    stent's far end sat on a narrowing). Sizing reads the real inscribed-radius profile; only when no
    position fits on it does it try the spike-free sizing_profile (smoothing first chose one size smaller
    over real wide spots, and those rings floated: Aneurisk 0004, 0064, 0067). When nothing fits, the reason
    given is the centred one on the real profile."""
    aneurysm_point = np.asarray(aneurysm_point, float)
    tree = _locator(vessel)
    i, s_a = locate_anchor(vessel, aneurysm_point, path_index, tree)
    path = vessel.paths[i]
    s0, s1 = estimate_neck_span(vessel, path, aneurysm_point, s_a, tree)
    r_env_vessel = float(np.median(_radii(path, s0 - landing, s1 + landing)))
    need = (s1 - s0) + 2 * landing
    profiles = [(path.s, path.radius), sizing_profile(path, r_env_vessel)]   # real first, spike-free fallback

    def fit(centre: float, cover: bool, profile) -> Placement:
        prof_s, prof_r = profile

        def radii(a, b):
            m = (prof_s >= a) & (prof_s <= b)
            return prof_r[m] if m.any() else np.array([np.interp(np.clip((a + b) / 2, 0, path.length), prof_s, prof_r)])

        """The plan with the stent centred at `centre`; with `cover`, only devices whose deployed span
        covers the opening plus both landing zones there."""
        def span(dev):
            deployed = dev.deployed_length(r_env_vessel - dev.wire_radius)
            return centre - deployed / 2, centre + deployed / 2

        def covers(dev):
            a, b = span(dev)
            return a <= s0 - landing + 1e-9 and b >= s1 + landing - 1e-9

        def smallest_fitting(d_needed, what):
            fits = [d for d in RATED_DIAMETERS if d >= d_needed - 1e-9]
            if not fits or d_needed < MIN_VESSEL:
                raise OutOfDeviceRange("diameter", f"parent vessel is {d_needed:.2f} mm wide {what}; devices treat "
                                                   f"{MIN_VESSEL}–{RATED_DIAMETERS[-1]} mm vessels")
            return fits[0]

        def shortest(diameter):
            for L in RATED_LENGTHS:
                cand = BraidedDevice(diameter, float(L))
                if covers(cand) if cover else cand.deployed_length(r_env_vessel - cand.wire_radius) >= need:
                    return cand
            raise OutOfDeviceRange("length", f"opening plus landing zones need {need:.1f} mm; "
                                             f"longest rated device is {RATED_LENGTHS[-1]} mm")

        dev = device
        if dev is None:
            # Size to the widest vessel the stent will actually cover, not only next to the neck: a device
            # narrower than the vessel anywhere along it leaves rings floating. The span depends on the
            # device, so iterate until the size stops growing.
            d_land = 2 * float(max(radii(s0 - landing, s0).max(), radii(s1, s1 + landing).max()))
            dev = shortest(smallest_fitting(d_land, "at the landing zones"))
            for _ in range(8):
                a, b = span(dev)
                # the vessel under the stent, excluding the neck, where the inscribed sphere grows into the sac
                outside = (prof_s >= max(a, 0.0)) & (prof_s <= min(b, path.length)) & ((prof_s < s0) | (prof_s > s1))
                d_span = 2 * float(prof_r[outside].max()) if outside.any() else d_land
                if d_span <= dev.diameter + 1e-9:
                    break
                dev = shortest(smallest_fitting(d_span, "under the stent"))
        elif cover and not covers(dev):
            raise OutOfDeviceRange("length", "this device does not cover the opening and landing zones here")
        s_start, s_end = span(dev)
        if s_start < 0 or s_end > path.length:
            raise OutOfDeviceRange("vessel end", f"the stent would run from {s_start:.1f} to {s_end:.1f} mm along a "
                                                 f"{path.length:.1f} mm path; the aneurysm is too close to a vessel end")
        d_ends = [2 * float(radii(s_start, s_start + END_ZONE).mean()), 2 * float(radii(s_end - END_ZONE, s_end).mean())]
        if min(d_ends) < (1 - MAX_COMPRESSION) * dev.diameter:
            raise OutOfDeviceRange("taper", f"the vessel tapers to {min(d_ends):.2f} mm at a stent end, more than "
                                            f"{MAX_COMPRESSION:.0%} below the {dev.diameter} mm device that the widest "
                                            f"part needs; no single device fits")
        return Placement(path_index=i, path=path, s_start=s_start, s_end=s_end, neck_span=(s0, s1), device=dev,
                         aneurysm_point=aneurysm_point)

    c0 = (s0 + s1) / 2
    offsets = np.arange(SLIDE_STEP, MAX_SLIDE + 1e-9, SLIDE_STEP)
    tries = [(float(centre_s), False)] if centre_s is not None else \
        [(c0, False)] + [(c0 + off, True) for off in np.ravel(np.c_[-offsets, offsets])]   # nearest first
    first = None
    for profile in profiles:
        for centre, cover in tries:
            try:
                return fit(centre, cover, profile)
            except OutOfDeviceRange as e:
                first = first or e
    raise first


# ---- user-led placement: the user chooses path, far end and device; anatomy only ever warns -------------

AUTO_LENGTH = 10.0      # mm rated length when nothing says otherwise (no aneurysm to cover)
SUGGEST_MAX_SIN = 0.999   # as braid.MAX_SIN: the helix angle stays below 90° in a ring wider than rated


def near_end(path: Path, far_end_s: float, device: BraidedDevice, step: float = 0.05) -> float:
    """Where the near (upstream) end lands when the far end is at `far_end_s`: walk upstream spending the wire
    length ring by ring with lay_braid's helix rule, each ring opened to the smaller of the rated envelope and
    the vessel (inscribed radius less a wire radius). -inf if the wire is not used up before the path start."""
    sin0 = np.sin(np.radians(device.braid_angle_deg))
    used, s = 0.0, float(far_end_s)
    total = device.wire_length
    while s > 0.0:
        ds = min(step, s)
        r = min(device.rated_envelope_radius, path.radius_at(s - ds / 2) - device.wire_radius)
        sin_a = min(SUGGEST_MAX_SIN, sin0 * max(r, 1e-6) / device.rated_envelope_radius)
        per_mm = 1.0 / np.sqrt(1.0 - sin_a ** 2)        # wire length per mm along the axis
        if used + ds * per_mm >= total:
            return s - (total - used) / per_mm
        used += ds * per_mm
        s -= ds
    return -np.inf


def _end_diameters(path: Path, s_start: float, s_end: float) -> tuple[float, float]:
    return (2 * float(_radii(path, s_start, s_start + END_ZONE).mean()),
            2 * float(_radii(path, s_end - END_ZONE, s_end).mean()))


def place(vessel: Vessel, path_index: int, far_end_s: float, device: BraidedDevice | None = None,
          aneurysm_point: np.ndarray | None = None, neck_span: tuple[float, float] | None = None,
          landing: float = 3.0) -> Placement:
    """The stent with its far end at `far_end_s` on path `path_index`; the near end follows from the braid.

    `device` None is Auto: the smallest rated diameter at or above the widest vessel under the stent (outside
    the neck), and the shortest rated length that covers the neck plus `landing` each side, or AUTO_LENGTH
    without a neck. Anatomy outside the device's labelled use is a warning; only running past either end of
    the path blocks."""
    path = vessel.paths[path_index]
    far = float(far_end_s)
    warnings: list[PlanWarning] = []
    neck = tuple(neck_span) if neck_span is not None else None
    if not 0.0 <= far <= path.length + 1e-9:
        dev = device or BraidedDevice(RATED_DIAMETERS[0], AUTO_LENGTH)
        return Placement(path_index, path, far - dev.length, far, neck, dev, aneurysm_point, (),
                         f"the far end is past the end of the path ({far:.1f} mm of {path.length:.1f} mm)")

    def covers(dev):
        n = near_end(path, far, dev)
        return neck is None or (n <= neck[0] - landing + 1e-9 and far >= neck[1] + landing - 1e-9)

    def shortest(diameter):
        """Shortest rated length whose near end covers the upstream side of the neck plus landing (only the
        far end decides the downstream side); failing that, the longest that still fits on the path."""
        if neck is None:
            return BraidedDevice(diameter, AUTO_LENGTH)
        devs = [BraidedDevice(diameter, float(L)) for L in RATED_LENGTHS]
        ends = [near_end(path, far, d) for d in devs]
        for d, n in zip(devs, ends):
            if np.isfinite(n) and n <= neck[0] - landing + 1e-9:
                return d
        on_path = [d for d, n in zip(devs, ends) if np.isfinite(n)]
        return on_path[-1] if on_path else devs[0]

    dev = device
    if dev is None:
        diameter = RATED_DIAMETERS[0]
        for _ in range(8):
            dev = shortest(diameter)
            n = max(near_end(path, far, dev), 0.0)
            under = (path.s >= n) & (path.s <= far)
            if neck is not None:
                under &= (path.s < neck[0]) | (path.s > neck[1])
            d_vessel = 2 * float(path.radius[under].max()) if under.any() else 2 * path.radius_at(far)
            fits = [d for d in RATED_DIAMETERS if d >= d_vessel - 1e-9]
            new = fits[0] if fits else RATED_DIAMETERS[-1]
            if new <= diameter:
                break
            diameter = new
        dev = shortest(diameter)
    s_start = near_end(path, far, dev)
    if not np.isfinite(s_start):
        return Placement(path_index, path, 0.0, far, neck, dev, aneurysm_point, tuple(warnings),
                         "the braid would run past the vessel start: move the far end downstream or use a "
                         "shorter device")
    under = (path.s >= max(s_start, 0.0)) & (path.s <= far)       # for any device, chosen or Auto
    if neck is not None:
        under &= (path.s < neck[0]) | (path.s > neck[1])
    d_vessel = 2 * float(path.radius[under].max()) if under.any() else 2 * path.radius_at(far)
    if d_vessel > RATED_DIAMETERS[-1] + 1e-9:
        warnings.append(PlanWarning("diameter", f"the vessel is {d_vessel:.2f} mm wide under the stent, wider "
                                                f"than the largest device ({RATED_DIAMETERS[-1]} mm)"))
    elif d_vessel > dev.diameter + 1e-9:
        warnings.append(PlanWarning("diameter", f"the vessel is {d_vessel:.2f} mm wide under the stent, wider than "
                                                f"the {dev.diameter} mm device: rings there will not touch the wall"))
    elif d_vessel < MIN_VESSEL:
        warnings.append(PlanWarning("diameter", f"the vessel is {d_vessel:.2f} mm wide, below the "
                                                f"{MIN_VESSEL} mm devices are labelled for"))
    d_ends = _end_diameters(path, s_start, far)
    if min(d_ends) < (1 - MAX_COMPRESSION) * dev.diameter:
        warnings.append(PlanWarning("taper", f"the vessel narrows to {min(d_ends):.2f} mm at a stent end, more than "
                                             f"{MAX_COMPRESSION:.0%} below the {dev.diameter} mm device"))
    if neck is not None and not covers(dev):
        warnings.append(PlanWarning("length", f"the stent does not cover the opening ({neck[0]:.1f}–{neck[1]:.1f} mm) "
                                              f"plus {landing:g} mm each side"))
    return Placement(path_index, path, float(s_start), far, neck, dev, aneurysm_point, tuple(warnings))


def _centred(vessel, path_index, centre, neck, aneurysm_point, device=None):
    """place() with the stent centred at `centre`. Auto takes its diameter from one sizing pass, then the
    shortest rated length that, centred on its own deployed length, covers the neck plus landing zones
    without running off the path; failing that, the last one that is not blocked."""
    path = vessel.paths[path_index]
    if device is None:
        p0 = place(vessel, path_index, min(centre + AUTO_LENGTH / 2, path.length), None, aneurysm_point, neck)
        devices = [BraidedDevice(p0.device.diameter, float(L)) for L in RATED_LENGTHS]
    else:
        devices = [device]
    fallback = None
    for dev in devices:
        far = min(centre + dev.length / 2, path.length)
        for _ in range(3):      # the deployed length depends on where the stent sits
            p = place(vessel, path_index, far, dev, aneurysm_point, neck)
            if p.blocked:
                break
            far = min(centre + (p.s_end - p.s_start) / 2, path.length)
        p = place(vessel, path_index, far, dev, aneurysm_point, neck)
        if p.blocked:
            continue
        fallback = fallback or p
        if "length" not in {w.code for w in p.warnings}:
            return p
    return fallback or p


def suggest(vessel: Vessel, aneurysm_point: np.ndarray, path_index: int | None = None) -> Placement:
    """A best-fit stent for the aneurysm, for the user to adjust: plan_placement's choice (path, far end,
    device) re-expressed through place(). Where plan_placement refuses, the stent is still suggested, with
    the reason as a warning: centred on the opening when it was found, else at the point's projection onto
    the anchor (or nearest) path."""
    a = np.asarray(aneurysm_point, float)
    try:
        p = plan_placement(vessel, a, path_index=path_index)
        return place(vessel, p.path_index, p.s_end, p.device, a, p.neck_span)
    except OutOfDeviceRange as e:
        tree = _locator(vessel)
        i, s_a = locate_anchor(vessel, a, path_index, tree)
        neck = estimate_neck_span(vessel, vessel.paths[i], a, s_a, tree)
        p = _centred(vessel, i, (neck[0] + neck[1]) / 2, neck, a)
        code = e.reason if e.reason in ("diameter", "taper", "length") else "length"
        extra = () if code in {w.code for w in p.warnings} else (PlanWarning(code, str(e)),)
        return Placement(**{**p.__dict__, "warnings": p.warnings + extra})
    except PlacementError as e:
        proj = [q.project(a) for q in vessel.paths]
        far_away = min(d for _, d in proj) > MAX_POINT_DISTANCE
        if path_index is not None:
            i = path_index
        else:
            try:
                i = locate_anchor(vessel, a, None, _locator(vessel))[0] if not far_away else None
            except PlacementError:
                i = None
            i = int(np.argmin([d for _, d in proj])) if i is None else i
        s_a = vessel.paths[i].project(a)[0]
        p = _centred(vessel, i, s_a, None, a)
        w = PlanWarning("aneurysm_far" if far_away else "no_neck", str(e))
        return Placement(**{**p.__dict__, "warnings": p.warnings + (w,)})


def default_path(vessel: Vessel) -> int:
    """The path to start from: from the first inlet, to the outlet whose last 5 mm is widest."""
    first = vessel.path_inlet[0] if vessel.path_inlet else 0
    cands = [k for k, i in enumerate(vessel.path_inlet) if i == first] or list(range(len(vessel.paths)))
    return max(cands, key=lambda k: float(np.mean(vessel.paths[k].radius[vessel.paths[k].s >= vessel.paths[k].length - 5])))


def neck_on_path(vessel: Vessel, path_index: int, aneurysm_point: np.ndarray | None) -> tuple[float, float] | None:
    """The aneurysm opening along a given path, or None (no point, or no opening found): never refuses."""
    if aneurysm_point is None:
        return None
    try:
        return estimate_neck_span(vessel, vessel.paths[path_index], np.asarray(aneurysm_point, float), None,
                                  _locator(vessel))
    except PlacementError:
        return None
