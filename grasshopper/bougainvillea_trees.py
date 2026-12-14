# -*- coding: utf-8 -*-
"""
BOUGAINVILLEA TREES  -  Grasshopper Python script
==================================================
Makes web-like "trees" of steel tubes (like the trellises at Soundscape Park,
Miami Beach). Each tree starts as a ring of tubes at the ground. The tubes rise,
fork into more and more branches, flare out like a trumpet, and are tied
together with short cross pieces. At the top the trees' webs are stitched
together so the canopies connect.

HOW TO USE (short version, see the README for pictures-in-words):
  1. Put a Python script component on the Grasshopper canvas
     (Rhino 7: "GhPython Script" / Rhino 8: "Python 3 Script").
  2. Zoom in on it and click the small (+) on the left until it has 7 inputs.
  3. Double-click it, delete what is there, paste this whole file, close.
  4. Sliders appear by themselves. Right-click the "Tree bases" box, choose
     "Set Multiple Geometries", pick your 3 points in Rhino, press Enter.

INPUTS (in this order; names are optional, the order is what counts):
  0  points         the base location of every tree (pick points in Rhino)
  1  diameter       width of the tube ring at the ground, measured from the
                    outside edge of one tube to the outside of the opposite tube
  2  thickness      tube diameter
  3  webbiness      1 = a few simple ribs ... 10 = a dense web
  4  height         total height of the trees, IN FEET (whatever the file units)
  5  spread         canopy size. 1 = canopies meet nicely, more = bigger arches
  6  seed           change it to get a different random variation

OUTPUTS:
  a   the tubes (one mesh, ready to bake)
  b   the centre lines (feed them into the normal "Pipe" component if you
      want smooth NURBS tubes instead of a mesh)

Base diameter and thickness are in your Rhino file's units (e.g. inches).
Height is always in feet. Missing inputs fall back to defaults.
Works in Rhino 7 and Rhino 8 (IronPython 2 or Python 3).
"""

import math
import random

TWO_PI = 2.0 * math.pi

# Shape of the trumpet: radius grows like s^A, height grows like s^B (s = 0..1)
PROFILE_A = 1.9
PROFILE_B = 1.0

# Slider settings.
#   units "model": written in INCHES here, converted to your file's units
#   units "feet":  always feet
#   units "none":  plain numbers
#   name         min   default  max    decimals  integer?  units
SETTINGS = [
    ("diameter",  8.0,  34.0,    80.0,  1,        False,    "model"),
    ("thickness", 1.0,  4.5,     16.0,  1,        False,    "model"),
    ("webbiness", 1,    6,       10,    0,        True,     "none"),
    ("height",    6.0,  18.0,    40.0,  1,        False,    "feet"),
    ("spread",    0.5,  1.0,     2.0,   2,        False,    "none"),
    ("seed",      0,    7,       100,   0,        True,     "none"),
]

SLIDER_LABELS = {
    "diameter": "Base diameter",
    "thickness": "Tube thickness",
    "webbiness": "Webbiness (1-10)",
    "height": "Height (ft)",
    "spread": "Canopy spread",
    "seed": "Variation (seed)",
}
# Sliders made by the first version of this script: replaced automatically
OLD_SLIDER_LABELS = {"diameter": "Base circumference", "height": "Height"}


# ---------------------------------------------------------------------------
#  GEOMETRY (plain Python: no Rhino needed for this part)
# ---------------------------------------------------------------------------

def _ease(x):
    """0 -> 1 ease-out. Branches peel apart at an angle, then straighten."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    return 1.0 - (1.0 - x) * (1.0 - x)


def _wrap(a):
    """Angle to the range (-pi, pi]."""
    a = math.fmod(a + math.pi, TWO_PI)
    if a < 0.0:
        a += TWO_PI
    return a - math.pi


def _dist(p, q):
    return math.sqrt((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2)


class _Branch(object):
    """One tube segment of the branching ribs, from u0 to u1 (0 = ground, 1 = rim)."""

    def __init__(self, parent, lo, hi, u0, fork_w):
        self.parent = parent
        self.lo = lo
        self.hi = hi
        self.center = 0.5 * (lo + hi)
        self.u0 = u0
        self.u1 = 1.0
        self.fork_w = fork_w
        self.delta = (self.center - parent.center) if parent is not None else 0.0

    def theta(self, u):
        if self.parent is None:
            return self.center
        k = _ease((u - self.u0) / self.fork_w)
        return self.parent.theta(u) + self.delta * k


class _Tree(object):
    """One trumpet-shaped tree. Its canopy is clipped where it meets a neighbour."""

    def __init__(self, index, base, r0, height, rbase, neighbours, thickness, rng):
        self.index = index
        self.cx, self.cy, self.cz = base
        self.r0 = r0
        self.H = height
        self.rbase = rbase
        self.nb = neighbours            # list of (j, angle_to_j, half_distance, gap)
        self.t = thickness
        self.ks = 0.07 * rbase          # how rounded the seam corners are
        self.ph1 = rng.uniform(0.0, TWO_PI)
        self.ph2 = rng.uniform(0.0, TWO_PI)
        self.twist = rng.uniform(-0.3, 0.3)
        self.rot = rng.uniform(0.0, TWO_PI)
        self.nodes = []
        self.rim = []                   # list of (theta, point, label)

    # -- canopy outline --------------------------------------------------
    def rfree(self, th):
        wob = 0.6 * math.sin(2.0 * th + self.ph1) + 0.4 * math.sin(3.0 * th + self.ph2)
        rf = self.rbase * (1.0 + 0.10 * wob)
        return max(rf, self.r0 + 4.0 * self.t)

    def rend(self, th):
        """Radius where the canopy ends in direction th, the 'free' radius,
        and a label: -1 for the free edge, j when it meets tree j."""
        rf = self.rfree(th)
        vals = [rf]
        labels = [-1]
        for (j, phi, h, gap) in self.nb:
            cs = math.cos(th - phi)
            if cs > 0.02:
                vals.append((h - 0.5 * gap) / cs)
                labels.append(j)
        m = min(vals)
        lab = labels[vals.index(m)]
        tot = 0.0
        for v in vals:
            tot += math.exp(-(v - m) / self.ks)
        r = m - self.ks * math.log(tot)                 # smooth minimum
        r = max(r, self.r0 + 2.0 * self.t)
        r = min(r, rf)
        return r, rf, lab

    def smax(self, r, rf):
        x = (r - self.r0) / max(rf - self.r0, 1e-9)
        x = max(min(x, 1.0), 1e-6)
        return x ** (1.0 / PROFILE_A)

    def surf(self, th, s, rf):
        r = self.r0 + (rf - self.r0) * (s ** PROFILE_A)
        return (self.cx + r * math.cos(th),
                self.cy + r * math.sin(th),
                self.cz + self.H * (s ** PROFILE_B))

    def boundary_point(self, th):
        r, rf, lab = self.rend(th)
        return self.surf(th, self.smax(r, rf), rf), lab

    def rib_point(self, node, u):
        th = node.theta(u) + self.twist * u
        r, rf, _ = self.rend(th)
        s = u * self.smax(r, rf)
        return self.surf(th, s, rf)


def build(bases, diameter, thickness, webbiness, height, spread, seed):
    """All lengths in model units. diameter = outside edge of one base tube to
       the outside edge of the opposite one.
       Returns a dict with lists of polylines (lists of (x, y, z) tuples):
       ribs, rims (closed), rungs, stitches, plus some info."""
    rng = random.Random(int(seed) * 7919 + 13)
    t = max(float(thickness), 1e-6)
    r0 = max(0.5 * (float(diameter) - t), 0.75 * t)     # radius of the tube centre lines
    circumference = TWO_PI * r0
    web = int(round(min(10.0, max(1.0, float(webbiness)))))
    H = max(float(height), 6.0 * t)
    spread = max(float(spread), 0.2)

    levels = 0 if web <= 2 else (1 if web <= 5 else 2)  # times each rib forks
    n_trunks = int(round(circumference / (2.2 * t)))   # tubes that fit in the base ring
    n_trunks = max(4, min(14, n_trunks))
    fork_w = 0.15

    warnings = []
    merged = []
    for b in bases:                      # points on top of each other = one tree
        if all(math.hypot(b[0] - q[0], b[1] - q[1]) > 2.0 * t for q in merged):
            merged.append(tuple(b))
    if len(merged) < len(bases):
        warnings.append("Some points were on top of each other - they make one tree.")
    bases = merged
    n = len(bases)

    # --- how far each canopy must reach so all trees connect (minimum spanning tree)
    def dxy(a, b):
        return math.hypot(bases[a][0] - bases[b][0], bases[a][1] - bases[b][1])

    reach = [0.0] * n
    if n >= 2:
        in_tree = [False] * n
        in_tree[0] = True
        best = [(dxy(0, k), 0) for k in range(n)]
        for _ in range(n - 1):
            k_best = -1
            for k in range(n):
                if not in_tree[k] and (k_best < 0 or best[k][0] < best[k_best][0]):
                    k_best = k
            d, par = best[k_best]
            in_tree[k_best] = True
            reach[k_best] = max(reach[k_best], 0.5 * d)
            reach[par] = max(reach[par], 0.5 * d)
            for k in range(n):
                if not in_tree[k]:
                    dk = dxy(k_best, k)
                    if dk < best[k][0]:
                        best[k] = (dk, k_best)
    else:
        reach = [0.55 * H] * n

    trees = []
    for i in range(n):
        nbs = []
        for j in range(n):
            if j == i:
                continue
            d = dxy(i, j)
            if d < 2.0 * r0 + 2.0 * t and i < j:
                warnings.append("Trees %d and %d are closer than their bases are wide." % (i + 1, j + 1))
            phi = math.atan2(bases[j][1] - bases[i][1], bases[j][0] - bases[i][0])
            h = 0.5 * d
            gap = min(0.5 * h, max(3.5 * t, 0.05 * h))
            nbs.append((j, phi, h, gap))
        rb = spread * 1.25 * max(reach[i], r0 + 3.0 * t)
        rb = max(rb, r0 + 5.0 * t)
        trees.append(_Tree(i, bases[i], r0, H, rb, nbs, t, rng))

    ribs, rims, rungs, stitches = [], [], [], []

    for tr in trees:
        # ---------- branching ribs ----------
        W = TWO_PI / n_trunks
        cuts = [tr.rot + k * W + rng.uniform(-0.12, 0.12) * W for k in range(n_trunks)]
        cuts.append(cuts[0] + TWO_PI)

        def grow(node, depth):
            if depth >= levels:
                node.u1 = 1.0
                return
            uf = 0.30 + 0.45 * (depth + 0.5) / levels + rng.uniform(-0.04, 0.04)
            uf = min(max(uf, node.u0 + 0.10), 0.88)
            node.u1 = uf
            mid = node.center + rng.uniform(-0.12, 0.12) * (node.hi - node.lo)
            for (lo, hi) in ((node.lo, mid), (mid, node.hi)):
                child = _Branch(node, lo, hi, uf, fork_w)
                tr.nodes.append(child)
                grow(child, depth + 1)

        for k in range(n_trunks):
            trunk = _Branch(None, cuts[k], cuts[k + 1], 0.0, fork_w)
            tr.nodes.append(trunk)
            grow(trunk, 0)

        for nd in tr.nodes:
            steps = max(3, int(math.ceil((nd.u1 - nd.u0) * 48)))
            pts = [tr.rib_point(nd, nd.u0 + (nd.u1 - nd.u0) * q / float(steps))
                   for q in range(steps + 1)]
            ribs.append(pts)

        # ---------- rim (top edge) ----------
        n_samples = 180
        for q in range(n_samples):
            th = TWO_PI * q / float(n_samples)
            p, lab = tr.boundary_point(th)
            tr.rim.append((th, p, lab))
        rims.append([p for (_, p, _) in tr.rim])

        # ---------- cross pieces ("the web") ----------
        rows = int(round(3 + 1.5 * web))
        p_rung = 0.45 + 0.05 * web
        u_lo, u_hi = 0.16, 0.985
        row_h = (u_hi - u_lo) / rows
        order = sorted(tr.nodes, key=lambda nd: nd.center)
        for m in range(rows):
            u_row = u_lo + row_h * (m + 0.5)
            active = [nd for nd in order if nd.u0 <= u_row < nd.u1 or (nd.u1 >= 1.0 and nd.u0 <= u_row)]
            cnt = len(active)
            if cnt < 2:
                continue
            for q in range(cnt):
                a_nd = active[q]
                b_nd = active[(q + 1) % cnt]
                roll = rng.random()
                ja = rng.uniform(-0.45, 0.45) * row_h
                jb = rng.uniform(-0.45, 0.45) * row_h
                if roll > p_rung:
                    continue
                ua = min(max(u_row + ja, a_nd.u0 + 0.004), min(a_nd.u1, u_hi))
                ub = min(max(u_row + jb, b_nd.u0 + 0.004), min(b_nd.u1, u_hi))
                pa = tr.rib_point(a_nd, ua)
                pb = tr.rib_point(b_nd, ub)
                length = _dist(pa, pb)
                if length < 2.5 * t or length > 0.6 * H:
                    continue
                rungs.append([pa, pb])

    # ---------- stitch neighbouring canopies together ----------
    leaves = n_trunks * (2 ** levels)
    mean_rb = sum(tr.rbase for tr in trees) / float(max(1, n))
    cell = max(3.0 * t, min(H, 1.3 * TWO_PI * mean_rb / leaves))
    seams = 0
    for i in range(n):
        for j in range(i + 1, n):
            ti, tj = trees[i], trees[j]
            phi_ij = None
            for (jj, phi, h, gap) in ti.nb:
                if jj == j:
                    phi_ij = phi
            if phi_ij is None:
                continue
            si = [(th, p) for (th, p, lab) in ti.rim if lab == j]
            sj = [(th, p) for (th, p, lab) in tj.rim if lab == i]
            if len(si) < 2 or len(sj) < 2:
                continue
            nx, ny = math.cos(phi_ij), math.sin(phi_ij)
            mx = 0.5 * (ti.cx + tj.cx)
            my = 0.5 * (ti.cy + tj.cy)
            ex, ey = -ny, nx

            def tau(p):
                return (p[0] - mx) * ex + (p[1] - my) * ey

            lo = max(min(tau(p) for _, p in si), min(tau(p) for _, p in sj))
            hi = min(max(tau(p) for _, p in si), max(tau(p) for _, p in sj))
            if hi - lo < 0.25 * cell:
                continue

            def rim_at(tree, samples, phi, target):
                # samples sorted by angle around the seam direction
                ss = sorted([(_wrap(th - phi), tau(p)) for th, p in samples])
                best = None
                for q in range(len(ss) - 1):
                    a0, t0 = ss[q]
                    a1, t1 = ss[q + 1]
                    if (t0 - target) * (t1 - target) <= 0.0:
                        best = (a0, a1, t0)
                        break
                if best is None:
                    # nearest sample
                    a = min(ss, key=lambda e: abs(e[1] - target))[0]
                    return tree.boundary_point(phi + a)[0]
                a0, a1, t0 = best
                for _ in range(30):
                    am = 0.5 * (a0 + a1)
                    tm = tau(tree.boundary_point(phi + am)[0])
                    if (t0 - target) * (tm - target) <= 0.0:
                        a1 = am
                    else:
                        a0, t0 = am, tm
                return tree.boundary_point(phi + 0.5 * (a0 + a1))[0]

            K = max(1, int(round((hi - lo) / cell)))
            step = (hi - lo) / K
            A = [rim_at(ti, si, phi_ij, lo + step * k) for k in range(K + 1)]
            B = [rim_at(tj, sj, phi_ij + math.pi, lo + step * (k + 0.5)) for k in range(K)]
            for k in range(K):
                for seg in ((A[k], B[k]), (B[k], A[k + 1])):
                    if _dist(seg[0], seg[1]) > 0.5 * t:
                        stitches.append([seg[0], seg[1]])
            seams += 1

    if n >= 2 and seams < n - 1:
        warnings.append("Some canopies do not touch. Turn 'Canopy spread' up a bit.")

    info = {
        "trees": n,
        "trunk_tubes": n_trunks,
        "tips_per_tree": leaves,
        "rungs": len(rungs),
        "seams": seams,
        "warnings": warnings,
    }
    return {"ribs": ribs, "rims": rims, "rungs": rungs, "stitches": stitches, "info": info}


# ---------------------------------------------------------------------------
#  GRASSHOPPER PART
# ---------------------------------------------------------------------------

ROLE_ORDER = ["points", "diameter", "thickness", "webbiness", "height", "spread", "seed"]
ROLE_KEYS = {
    "points": ["point", "pts", "location", "bases"],
    "diameter": ["diam", "circ", "girth", "trunk"],
    "thickness": ["thick", "tube", "pipe"],
    "webbiness": ["web", "dens"],
    "height": ["height", "tall"],
    "spread": ["spread", "canopy", "reach"],
    "seed": ["seed", "random", "vari"],
}


def _norm(name):
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def _find_inputs(comp):
    """Match component inputs to roles by name, otherwise by position."""
    params = list(comp.Params.Input)
    found = {}
    claimed = set()
    for role in ROLE_ORDER:
        for idx, p in enumerate(params):
            if idx in claimed:
                continue
            nm = _norm(p.NickName)
            if any(key in nm for key in ROLE_KEYS[role]):
                found[role] = p
                claimed.add(idx)
                break
    for pos, role in enumerate(ROLE_ORDER):
        if role in found or pos >= len(params) or pos in claimed:
            continue
        nm = _norm(params[pos].NickName)
        if any(any(key in nm for key in ROLE_KEYS[r]) for r in ROLE_ORDER):
            continue   # this input clearly belongs to something else
        found[role] = params[pos]
        claimed.add(pos)
    return found


def _values(param):
    out = []
    if param is None:
        return out
    try:
        for goo in param.VolatileData.AllData(True):
            if goo is None:
                continue
            try:
                out.append(goo.ScriptVariable())
            except Exception:
                out.append(goo)
    except Exception:
        pass
    return out


def _to_point(v):
    import Rhino
    if v is None:
        return None
    if hasattr(v, "Location"):              # Rhino point object
        v = v.Location
    if hasattr(v, "X") and hasattr(v, "Y") and hasattr(v, "Z"):
        return (float(v.X), float(v.Y), float(v.Z))
    try:                                    # a Rhino object id
        obj = Rhino.RhinoDoc.ActiveDoc.Objects.FindId(v)
        if obj is not None and hasattr(obj.Geometry, "Location"):
            loc = obj.Geometry.Location
            return (loc.X, loc.Y, loc.Z)
    except Exception:
        pass
    return None


def _unit_scale(from_unit):
    """How many file units in one 'Inches' / 'Feet' / 'Meters'."""
    try:
        import Rhino
        return Rhino.RhinoMath.UnitScale(getattr(Rhino.UnitSystem, from_unit),
                                         Rhino.RhinoDoc.ActiveDoc.ModelUnitSystem)
    except Exception:
        return 1.0


def _unit_abbrev():
    try:
        import Rhino
        name = str(Rhino.RhinoDoc.ActiveDoc.ModelUnitSystem)
    except Exception:
        return ""
    return {"Inches": "in", "Feet": "ft", "Millimeters": "mm",
            "Centimeters": "cm", "Meters": "m"}.get(name.split(".")[-1], "")


def _scaled(setting, scale):
    """Slider min, default, max and decimals in the units the slider shows."""
    name, mn, val, mx, dec, is_int, units = setting
    if units != "model" or abs(scale - 1.0) < 1e-9:
        return mn, val, mx, dec, is_int
    mn, val, mx = mn * scale, val * scale, mx * scale
    # enough decimals for about 100 steps across the slider
    dec = int(math.ceil(-math.log10((mx - mn) / 100.0)))
    dec = max(0, min(4, dec))
    return round(mn, dec), round(val, dec), round(mx, dec), dec, False


def _label(role):
    label = SLIDER_LABELS[role]
    if role in ("diameter", "thickness") and _unit_abbrev():
        label += " (%s)" % _unit_abbrev()
    return label


def _auto_setup(comp, inputs, scale):
    """Once per input: add a slider (or a points box) to every empty input."""
    import System
    try:
        import clr
        clr.AddReference("System.Drawing")
    except Exception:
        pass
    import System.Drawing
    import Grasshopper
    import scriptcontext as sc

    todo = []       # (role, param, old slider to replace or None)
    for role, param in inputs.items():
        key = "bougainvillea_setup_v2_" + str(param.InstanceGuid)
        if sc.sticky.get(key):
            continue
        sc.sticky[key] = True
        if param.SourceCount == 0:
            todo.append((role, param, None))
        elif role in OLD_SLIDER_LABELS and param.SourceCount == 1:
            src = param.Sources[0]
            if (src.GetType().Name == "GH_NumberSlider"
                    and str(src.NickName) == OLD_SLIDER_LABELS[role]):
                todo.append((role, param, src))
    if not todo:
        return
    gh_doc = comp.OnPingDocument()
    if gh_doc is None:
        return
    settings = dict((s[0], s) for s in SETTINGS)

    def callback(doc):
        try:
            for role, param, old in todo:
                grip = param.Attributes.InputGrip
                spot = (float(grip.X) - 260.0, float(grip.Y) - 10.0)
                if old is not None:
                    spot = (float(old.Attributes.Pivot.X), float(old.Attributes.Pivot.Y))
                    param.RemoveSource(old)
                    doc.RemoveObject(old, False)
                elif param.SourceCount > 0:
                    continue
                if role == "points":
                    obj = Grasshopper.Kernel.Parameters.Param_Geometry()
                    obj.NickName = "Tree bases"
                    obj.CreateAttributes()
                    obj.Attributes.Pivot = System.Drawing.PointF(float(grip.X) - 140.0, float(grip.Y) - 10.0)
                else:
                    mn, val, mx, dec, is_int = _scaled(settings[role], scale)
                    obj = Grasshopper.Kernel.Special.GH_NumberSlider()
                    obj.CreateAttributes()
                    obj.NickName = _label(role)
                    if is_int:
                        obj.Slider.Type = Grasshopper.GUI.Base.GH_SliderAccuracy.Integer
                    obj.Slider.DecimalPlaces = int(dec)
                    obj.Slider.Minimum = System.Decimal(float(mn))
                    obj.Slider.Maximum = System.Decimal(float(mx))
                    obj.SetSliderValue(System.Decimal(float(val)))
                    obj.Attributes.Pivot = System.Drawing.PointF(spot[0], spot[1])
                doc.AddObject(obj, False)
                param.AddSource(obj)
            comp.ExpireSolution(False)
        except Exception as ex:
            print("Automatic slider setup skipped: %s" % ex)

    gh_doc.ScheduleSolution(10, Grasshopper.Kernel.GH_Document.GH_ScheduleDelegate(callback))


def _to_rhino(result, thickness):
    import System
    import Rhino.Geometry as rg
    from System.Collections.Generic import List

    def plist(pts):
        lst = List[rg.Point3d]()
        for p in pts:
            lst.Add(rg.Point3d(p[0], p[1], p[2]))
        return lst

    curves = []      # (curve, radius, accuracy)
    rad = 0.5 * thickness
    for pts in result["ribs"]:
        crv = rg.Curve.CreateInterpolatedCurve(plist(pts), 3)
        if crv is not None:
            curves.append((crv, rad, 10))
    for pts in result["rims"]:
        crv = rg.NurbsCurve.Create(True, 3, plist(pts))
        if crv is not None:
            curves.append((crv, rad, 10))
    for seg in result["rungs"] + result["stitches"]:
        a, b = seg
        crv = rg.LineCurve(rg.Point3d(a[0], a[1], a[2]), rg.Point3d(b[0], b[1], b[2]))
        curves.append((crv, 0.8 * rad, 1))

    centerlines = [c for c, _, _ in curves]
    if not hasattr(rg.Mesh, "CreateFromCurvePipe"):     # Rhino 6 and older
        return None, centerlines
    mesh = rg.Mesh()
    for crv, r, acc in curves:
        try:
            m = rg.Mesh.CreateFromCurvePipe(crv, r, 8, acc, rg.MeshPipeCapStyle.Flat, False, None)
        except Exception:
            m = None
        if m is not None:
            mesh.Append(m)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh, centerlines


def _run_in_grasshopper():
    comp = ghenv.Component  # noqa: F821  (provided by Grasshopper)
    try:
        if comp.RunCount > 1:
            return [], []   # points arrived one at a time: the first run already did everything
    except Exception:
        pass

    scale = _unit_scale("Inches")       # file units per inch
    feet = _unit_scale("Feet")          # file units per foot
    inputs = _find_inputs(comp)

    try:
        _auto_setup(comp, inputs, scale)
    except Exception as ex:
        print("Automatic slider setup skipped: %s" % ex)

    vals = {}
    for s in SETTINGS:
        role = s[0]
        default = _scaled(s, scale)[1]
        got = _values(inputs.get(role))
        try:
            vals[role] = float(got[0]) if got else float(default)
        except Exception:
            vals[role] = float(default)

    pts = [p for p in (_to_point(v) for v in _values(inputs.get("points"))) if p is not None]
    if not pts:
        side = 236.0 * scale            # about 20 ft apart
        rad = side / math.sqrt(3.0)
        pts = [(rad * math.cos(a), rad * math.sin(a), 0.0)
               for a in (math.pi / 2, math.pi / 2 + TWO_PI / 3, math.pi / 2 + 2 * TWO_PI / 3)]
        print("No points yet - showing a demo layout at the origin.")
        print("Right-click 'Tree bases' > Set Multiple Geometries > pick your points in Rhino.")

    result = build(pts, vals["diameter"], vals["thickness"], vals["webbiness"],
                   vals["height"] * feet, vals["spread"], vals["seed"])
    mesh, curves = _to_rhino(result, vals["thickness"])

    info = result["info"]
    print("%d trees | %d tubes in each base ring | %d branch tips per tree | %d cross pieces | %d connections between canopies"
          % (info["trees"], info["trunk_tubes"], info["tips_per_tree"], info["rungs"], info["seams"]))
    for w in sorted(set(info["warnings"])):
        print("NOTE: " + w)
    if mesh is None:
        print("This Rhino version can't make mesh pipes: use output b with a Pipe component.")
        return curves, curves
    return [mesh], curves


if "ghenv" in globals():
    a, b = _run_in_grasshopper()
    tubes, centerlines = a, b
