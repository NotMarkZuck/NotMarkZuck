# -*- coding: utf-8 -*-
"""
BOUGAINVILLEA TREES  -  Grasshopper Python script
==================================================
Makes web-like "trees" of steel tubes (like the trellises at Soundscape Park,
Miami Beach). Each tree is a straight bundle of tubes that, from the "flare
start" height up, spreads out, forks into more branches and is tied together
with short cross pieces.

All trees are IDENTICAL copies of one design. The canopy is a rounded hexagon,
so copies set side by side in a triangle fit edge to edge. The web that ties
neighbouring trees together is a separate output.

HOW TO USE (short version, see the README for the full steps):
  1. Put a Python script component on the Grasshopper canvas
     (Rhino 7: "GhPython Script" / Rhino 8: "Python 3 Script").
  2. Zoom in on it. Click the small (+) on the LEFT until it has 8 inputs,
     and the (+) on the RIGHT until it has 5 outputs (plus "out").
  3. Double-click it, delete what is there, paste this whole file, close.
  4. Sliders appear by themselves. Right-click the "Tree bases" box, choose
     "Set Multiple Geometries", pick your 3 points in Rhino, press Enter.

INPUTS (in this order; names are optional, the order is what counts):
  0  points     where the trees go (pick points in Rhino)
  1  diameter   width of the tube ring at the ground, outside edge of one tube
                to the outside edge of the opposite tube (file units, e.g. in)
  2  thickness  tube diameter (file units, e.g. in)
  3  webbiness  1 = a few simple ribs ... 10 = a dense web
  4  height     total height, in FEET
  5  arch       how far the middle of each canopy edge dips, in FEET
  6  seed       change it to get a different random variation
  7  flare      height where the tubes start to spread out, in FEET

OUTPUTS (in this order):
  tree1, tree2, tree3   each tree on its own (one mesh each, ready to bake)
  web                   the pieces that tie the trees together
  lines                 centre lines of everything (for the "Pipe" component)
  more outputs          tree4, tree5 ... if you place more points

The tree spacing comes from your points. For a perfect fit, place them as an
equal-sided triangle; the "out" output says the spacing.
Works in Rhino 7 and Rhino 8 (IronPython 2 or Python 3).
"""

import math
import random

TWO_PI = 2.0 * math.pi

# Above the flare start the tubes spread out like a cone that curves a little:
# radius grows like v^FLARE_P (v = 0 at the flare start, 1 at the canopy edge).
# 1.0 would be a straight cone with a kink; higher = more trumpet-like.
FLARE_P = 1.35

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
    ("arch",      0.0,  2.0,     8.0,   1,        False,    "feet"),
    ("seed",      0,    7,       100,   0,        True,     "none"),
    ("flare",     0.0,  6.0,     30.0,  1,        False,    "feet"),
]

SLIDER_LABELS = {
    "diameter": "Base diameter",
    "thickness": "Tube thickness",
    "webbiness": "Webbiness (1-10)",
    "height": "Height (ft)",
    "arch": "Arch depth (ft)",
    "seed": "Variation (seed)",
    "flare": "Flare start (ft)",
}
# Sliders made by earlier versions of this script: replaced automatically
OLD_SLIDER_LABELS = {"diameter": "Base circumference", "height": "Height", "arch": "Canopy spread"}

# Outputs, by position (the "out" text output is skipped)
OUTPUT_NAMES = ["tree1", "tree2", "tree3", "web", "lines"]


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
    """The one tree design. It is built once at the origin and copied to every
    point. Its canopy is a rounded hexagon, so copies fit side by side."""

    def __init__(self, r0, height, apothem, psi, dip, thickness, zf, uf, rng):
        self.r0 = r0
        self.H = height
        self.zf = zf                    # height where the tubes start to spread
        self.uf = uf                    # same point, as a share of a rib's length
        self.a = apothem                # centre to the middle of a flat side
        self.psi = psi                  # direction the first flat side faces
        self.dip = dip                  # how far the middle of a side sags
        self.t = thickness
        self.ks = 0.06 * apothem        # how rounded the corners are
        self.twist = rng.uniform(-0.3, 0.3)
        self.rot = rng.uniform(0.0, TWO_PI)
        self.nodes = []
        self.rim = []                   # list of (theta, point, side number)
        self.rc = max(self.rend(psi + math.pi / 6.0)[0], 1.0001 * apothem)

    def rend(self, th):
        """Distance from the centre to the canopy edge in direction th,
        and which of the 6 sides that is."""
        vals = []
        labels = []
        for k in range(6):
            cs = math.cos(th - self.psi - k * math.pi / 3.0)
            if cs > 0.02:
                vals.append(self.a / cs)
                labels.append(k)
        m = min(vals)
        lab = labels[vals.index(m)]
        tot = 0.0
        for v in vals:
            tot += math.exp(-(v - m) / self.ks)
        r = m - self.ks * math.log(tot)                 # smooth minimum
        return max(r, self.r0 + 2.0 * self.t), lab

    def zrim(self, r):
        """Corners are at full height, the middle of each side sags by 'dip'."""
        f = (self.rc - r) / (self.rc - self.a)
        f = max(0.0, min(1.0, f))
        return self.H - self.dip * f

    def boundary_point(self, th):
        r, lab = self.rend(th)
        return (r * math.cos(th), r * math.sin(th), self.zrim(r)), lab

    def rib_point(self, node, u):
        th = node.theta(u) + self.twist * u
        if self.uf > 0.0 and u <= self.uf:     # straight trunk
            z = self.zf * u / self.uf
            return (self.r0 * math.cos(th), self.r0 * math.sin(th), z)
        r_end, _ = self.rend(th)
        v = (u - self.uf) / (1.0 - self.uf)
        r = self.r0 + (r_end - self.r0) * (v ** FLARE_P)
        z = self.zf + (self.zrim(r_end) - self.zf) * v
        return (r * math.cos(th), r * math.sin(th), z)


def _mst(bases):
    """Shortest set of links that joins all points: list of (i, j, distance)."""
    n = len(bases)

    def dxy(a, b):
        return math.hypot(bases[a][0] - bases[b][0], bases[a][1] - bases[b][1])

    edges = []
    if n < 2:
        return edges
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
        edges.append((par, k_best, d))
        for k in range(n):
            if not in_tree[k]:
                dk = dxy(k_best, k)
                if dk < best[k][0]:
                    best[k] = (dk, k_best)
    return edges


def build(bases, diameter, thickness, webbiness, height, arch, seed, flare):
    """All lengths in model units. diameter = outside edge of one base tube to
       the outside edge of the opposite one. arch = how far the middle of each
       canopy side sags below the corners. flare = height where the tubes
       start to spread out.
       Returns a dict:
         tree   one tree at the origin: ribs, rim, rungs (lists of polylines)
         bases  where the copies go
         web    the pieces that connect neighbouring trees (world coordinates)
         info   numbers and notes"""
    rng = random.Random(int(seed) * 7919 + 13)
    t = max(float(thickness), 1e-6)
    r0 = max(0.5 * (float(diameter) - t), 0.75 * t)     # radius of the tube centre lines
    circumference = TWO_PI * r0
    web = int(round(min(10.0, max(1.0, float(webbiness)))))
    H = max(float(height), 6.0 * t)
    dip = max(0.0, min(float(arch), 0.6 * H))

    levels = 0 if web <= 2 else (1 if web <= 5 else 2)  # times each rib forks
    n_trunks = int(round(circumference / (2.2 * t)))   # tubes that fit in the base ring
    crowded = n_trunks < 4
    n_trunks = max(4, min(14, n_trunks))

    warnings = []
    if crowded:
        warnings.append("Only a few tubes fit in the base ring - make Base diameter bigger "
                        "or Tube thickness smaller for a fuller trunk.")
    merged = []
    for b in bases:                      # points on top of each other = one tree
        if all(math.hypot(b[0] - q[0], b[1] - q[1]) > 2.0 * t for q in merged):
            merged.append(tuple(float(c) for c in b))
    if len(merged) < len(bases):
        warnings.append("Some points were on top of each other - they make one tree.")
    bases = merged
    n = len(bases)

    # --- spacing and direction of the layout -> size and turn of the hexagon
    edges = _mst(bases)
    if edges:
        W = sum(e[2] for e in edges) / float(len(edges))
        sx = sy = 0.0
        for (i, j, d) in edges:
            phi = math.atan2(bases[j][1] - bases[i][1], bases[j][0] - bases[i][0])
            sx += math.cos(6.0 * phi)
            sy += math.sin(6.0 * phi)
        psi = math.atan2(sy, sx) / 6.0
    else:
        W = 1.1 * H
        psi = 0.0
    gap = min(0.25 * W, max(3.5 * t, 0.025 * W))
    apothem = 0.5 * (W - gap)
    if apothem < r0 + 4.0 * t:
        warnings.append("The points are too close together for trees this wide at the base.")
        apothem = r0 + 4.0 * t

    fits = True
    for (i, j, d) in edges:
        phi = math.atan2(bases[j][1] - bases[i][1], bases[j][0] - bases[i][0])
        off = abs(_wrap(6.0 * (phi - psi))) / 6.0
        if abs(d - W) > 0.03 * W or off > math.radians(3.0):
            fits = False
    if not fits:
        warnings.append("The points are not an even triangle, so the copies don't line up exactly. "
                        "For a perfect fit, put each point %.1f apart (equal-sided triangle)." % W)

    # --- where the trunk stops and the spreading starts
    zf = max(0.0, min(float(flare), 0.85 * (H - dip)))
    if float(flare) > zf + 1e-9:
        warnings.append("Flare start is limited to just below the top of the canopy.")
    spread_len = 1.03 * math.hypot(H - 0.5 * dip - zf, 1.05 * apothem - r0)
    uf = zf / (zf + spread_len)          # trunk's share of each rib (0 = spreads from the ground)
    fork_w = max(0.04, 0.25 * (1.0 - uf))

    # --- the one tree, built at the origin
    tr = _Tree(r0, H, apothem, psi, dip, t, zf, uf, rng)
    ribs, rungs = [], []

    S = TWO_PI / n_trunks
    cuts = [tr.rot + k * S + rng.uniform(-0.12, 0.12) * S for k in range(n_trunks)]
    cuts.append(cuts[0] + TWO_PI)

    def grow(node, depth):
        if depth >= levels:
            node.u1 = 1.0
            return
        # forks happen in the spreading part, not in the straight trunk
        frac = 0.08 + 0.55 * (depth + 0.5) / levels + rng.uniform(-0.04, 0.04)
        u_fork = uf + (1.0 - uf) * frac
        u_fork = min(max(u_fork, node.u0 + 0.4 * fork_w), 0.92)
        node.u1 = u_fork
        mid = node.center + rng.uniform(-0.12, 0.12) * (node.hi - node.lo)
        for (lo, hi) in ((node.lo, mid), (mid, node.hi)):
            child = _Branch(node, lo, hi, u_fork, fork_w)
            tr.nodes.append(child)
            grow(child, depth + 1)

    for k in range(n_trunks):
        trunk = _Branch(None, cuts[k], cuts[k + 1], 0.0, fork_w)
        tr.nodes.append(trunk)
        grow(trunk, 0)

    for nd in tr.nodes:
        steps = max(3, int(math.ceil((nd.u1 - nd.u0) * 48)))
        ribs.append([tr.rib_point(nd, nd.u0 + (nd.u1 - nd.u0) * q / float(steps))
                     for q in range(steps + 1)])

    n_samples = 240
    for q in range(n_samples):
        th = TWO_PI * q / float(n_samples)
        p, lab = tr.boundary_point(th)
        tr.rim.append((th, p, lab))
    rim = [p for (_, p, _) in tr.rim]

    rows = int(round(3 + 1.5 * web))
    p_rung = 0.45 + 0.05 * web
    u_lo = uf + 0.03 if uf > 0.0 else 0.16     # the straight trunk is too tight for cross pieces
    u_hi = 0.985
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

    # --- the web that ties neighbouring trees together (kept separate)
    leaves = n_trunks * (2 ** levels)
    cell = max(3.0 * t, min(H, 1.3 * TWO_PI * apothem / leaves))
    stitches = []
    seams = 0

    def moved(p, base):
        return (p[0] + base[0], p[1] + base[1], p[2] + base[2])

    for i in range(n):
        for j in range(i + 1, n):
            bi, bj = bases[i], bases[j]
            d = math.hypot(bj[0] - bi[0], bj[1] - bi[1])
            phi = math.atan2(bj[1] - bi[1], bj[0] - bi[0])
            side = int(round((phi - psi) / (math.pi / 3.0))) % 6
            phi_i = psi + side * math.pi / 3.0
            if not (0.7 * W < d < 1.35 * W) or abs(_wrap(phi - phi_i)) > math.radians(15.0):
                continue                     # not next to each other
            side_j = (side + 3) % 6
            si = [(th, moved(p, bi)) for (th, p, lab) in tr.rim if lab == side]
            sj = [(th, moved(p, bj)) for (th, p, lab) in tr.rim if lab == side_j]
            if len(si) < 2 or len(sj) < 2:
                continue
            mx = 0.5 * (bi[0] + bj[0])
            my = 0.5 * (bi[1] + bj[1])
            ex, ey = -math.sin(phi), math.cos(phi)

            def tau(p):
                return (p[0] - mx) * ex + (p[1] - my) * ey

            lo = max(min(tau(p) for _, p in si), min(tau(p) for _, p in sj))
            hi = min(max(tau(p) for _, p in si), max(tau(p) for _, p in sj))
            if hi - lo < 0.25 * cell:
                continue

            def rim_at(base, samples, phi_side, target):
                ss = sorted([(_wrap(th - phi_side), tau(p)) for th, p in samples])
                best = None
                for q in range(len(ss) - 1):
                    a0, t0 = ss[q]
                    a1, t1 = ss[q + 1]
                    if (t0 - target) * (t1 - target) <= 0.0:
                        best = (a0, a1, t0)
                        break
                if best is None:
                    a = min(ss, key=lambda e: abs(e[1] - target))[0]
                    return moved(tr.boundary_point(phi_side + a)[0], base)
                a0, a1, t0 = best
                for _ in range(30):
                    am = 0.5 * (a0 + a1)
                    tm = tau(moved(tr.boundary_point(phi_side + am)[0], base))
                    if (t0 - target) * (tm - target) <= 0.0:
                        a1 = am
                    else:
                        a0, t0 = am, tm
                return moved(tr.boundary_point(phi_side + 0.5 * (a0 + a1))[0], base)

            K = max(1, int(round((hi - lo) / cell)))
            step = (hi - lo) / K
            A = [rim_at(bi, si, phi_i, lo + step * k) for k in range(K + 1)]
            B = [rim_at(bj, sj, phi_i + math.pi, lo + step * (k + 0.5)) for k in range(K)]
            for k in range(K):
                for seg in ((A[k], B[k]), (B[k], A[k + 1])):
                    if _dist(seg[0], seg[1]) > 0.5 * t:
                        stitches.append([seg[0], seg[1]])
            seams += 1

    if n >= 2 and seams < n - 1:
        warnings.append("Some trees are too far apart (or too close) to be tied together.")

    info = {
        "trees": n,
        "trunk_tubes": n_trunks,
        "tips_per_tree": leaves,
        "rungs": len(rungs),
        "seams": seams,
        "spacing": W,
        "flare_start": zf,
        "fits": fits,
        "warnings": warnings,
    }
    return {"tree": {"ribs": ribs, "rim": rim, "rungs": rungs},
            "bases": bases, "web": stitches, "info": info}


# ---------------------------------------------------------------------------
#  GRASSHOPPER PART
# ---------------------------------------------------------------------------

ROLE_ORDER = ["points", "diameter", "thickness", "webbiness", "height", "arch", "seed", "flare"]
ROLE_KEYS = {
    "points": ["point", "pts", "location", "bases"],
    "diameter": ["diam", "circ", "girth", "trunk"],
    "thickness": ["thick", "tube", "pipe"],
    "webbiness": ["web", "dens"],
    "height": ["height", "tall"],
    "arch": ["arch", "dip", "sag", "spread", "canopy"],
    "seed": ["seed", "random", "vari"],
    "flare": ["flare"],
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


def _output_name(pos):
    if pos < len(OUTPUT_NAMES):
        return OUTPUT_NAMES[pos]
    return "tree%d" % (pos - len(OUTPUT_NAMES) + 4)


def _auto_setup(comp, inputs, scale):
    """Once per input: add a slider (or a points box) to every empty input,
    and give the outputs clear names (tree1, tree2, tree3, web, lines)."""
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
        key = "bougainvillea_setup_v3_" + str(param.InstanceGuid)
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
    renames = []    # outputs still called a, b, c ... get proper names
    for pos, param in enumerate(_output_slots(comp)):
        key = "bougainvillea_out_v3_" + str(param.InstanceGuid)
        if sc.sticky.get(key):
            continue
        sc.sticky[key] = True
        old_name = str(param.NickName)
        if len(old_name) <= 1:
            renames.append((param, old_name, _output_name(pos)))
    if not todo and not renames:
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
        except Exception as ex:
            print("Automatic slider setup skipped: %s" % ex)
        try:
            for param, old_name, new_name in renames:
                sc.sticky["bougainvillea_alias_" + str(param.InstanceGuid)] = old_name
                param.NickName = new_name
                param.Name = new_name
        except Exception as ex:
            print("Output renaming skipped: %s" % ex)
        comp.ExpireSolution(False)

    gh_doc.ScheduleSolution(10, Grasshopper.Kernel.GH_Document.GH_ScheduleDelegate(callback))


def _to_rhino(result, thickness):
    """Pipe the one tree once, then copy it to every point.
    Returns (one mesh per tree, mesh of the connecting web, all centre lines)."""
    import Rhino.Geometry as rg
    from System.Collections.Generic import List

    def plist(pts):
        lst = List[rg.Point3d]()
        for p in pts:
            lst.Add(rg.Point3d(p[0], p[1], p[2]))
        return lst

    def line(seg):
        a, b = seg
        return rg.LineCurve(rg.Point3d(a[0], a[1], a[2]), rg.Point3d(b[0], b[1], b[2]))

    rad = 0.5 * thickness
    tree = result["tree"]
    tree_curves = []     # (curve, radius, accuracy)
    for pts in tree["ribs"]:
        crv = rg.Curve.CreateInterpolatedCurve(plist(pts), 3)
        if crv is not None:
            tree_curves.append((crv, rad, 10))
    crv = rg.NurbsCurve.Create(True, 3, plist(tree["rim"]))
    if crv is not None:
        tree_curves.append((crv, rad, 10))
    for seg in tree["rungs"]:
        tree_curves.append((line(seg), 0.8 * rad, 1))
    web_curves = [(line(seg), 0.8 * rad, 1) for seg in result["web"]]

    problems = []

    def quick_pipe(c, r, acc):
        # fast mesh tube (Rhino 7 and newer)
        try:
            return rg.Mesh.CreateFromCurvePipe(c, r, 8, acc, rg.MeshPipeCapStyle.Flat, False, None)
        except Exception as ex:
            problems.append("fast tubes: %s" % ex)
        try:
            return rg.Mesh.CreateFromCurvePipe(c, r, 8, acc, rg.MeshPipeCapStyle.Flat, False)
        except Exception:
            return None

    def slow_pipe(c, r):
        # backup: a NURBS pipe turned into a mesh
        try:
            import Rhino
            doc = Rhino.RhinoDoc.ActiveDoc
            breps = rg.Brep.CreatePipe(c, r, False, rg.PipeCapMode.Flat, True,
                                       doc.ModelAbsoluteTolerance, doc.ModelAngleToleranceRadians)
        except Exception as ex:
            problems.append("backup tubes: %s" % ex)
            return []
        out = []
        for b in breps or []:
            try:
                ms = rg.Mesh.CreateFromBrep(b, rg.MeshingParameters.FastRenderMesh)
            except Exception:
                ms = rg.Mesh.CreateFromBrep(b)
            out.extend(m for m in (ms or []) if m is not None)
        return out

    def pipe(curves):
        mesh = rg.Mesh()
        for c, r, acc in curves:
            m = quick_pipe(c, r, acc)
            if m is not None and m.Faces.Count > 0:
                mesh.Append(m)
        if mesh.Faces.Count == 0 and curves:
            for c, r, acc in curves:
                for m in slow_pipe(c, r):
                    mesh.Append(m)
        mesh.Normals.ComputeNormals()
        mesh.Compact()
        return mesh

    tree_mesh = pipe(tree_curves)
    web_mesh = pipe(web_curves)
    if tree_mesh.Faces.Count == 0:
        tree_mesh = None
        for msg in sorted(set(problems))[:3]:
            print("PROBLEM making tubes: " + msg)
    if web_mesh.Faces.Count == 0:
        web_mesh = None

    trees, lines = [], []
    for b in result["bases"]:
        move = rg.Vector3d(b[0], b[1], b[2])
        for c, _, _ in tree_curves:
            cc = c.DuplicateCurve()
            cc.Translate(move)
            lines.append(cc)
        if tree_mesh is not None:
            m = tree_mesh.DuplicateMesh()
            m.Translate(move)
            trees.append(m)
        else:                                   # no tubes: at least show the centre lines
            tl = []
            for c, _, _ in tree_curves:
                cc = c.DuplicateCurve()
                cc.Translate(move)
                tl.append(cc)
            trees.append(tl)
    lines.extend(c for c, _, _ in web_curves)
    if web_mesh is None and web_curves:
        web_mesh = [c for c, _, _ in web_curves]
    return trees, web_mesh, lines


def _output_slots(comp):
    return [p for p in comp.Params.Output if str(p.NickName).lower() != "out"]


def _publish(comp, trees, web, lines):
    """Send each tree, the web and the centre lines to their own output.
    Output order: tree1, tree2, tree3, web, lines, then tree4, tree5 ..."""
    slots = _output_slots(comp)
    k = len(slots)
    data = [[] for _ in range(k)]
    if k:
        tree_slots = [i for i in range(k) if i < 3 or i >= 5]
        def add(slot, item):
            if isinstance(item, list):
                data[slot].extend(item)
            else:
                data[slot].append(item)

        for idx, item in enumerate(trees):
            if item is None:
                continue
            add(tree_slots[idx] if idx < len(tree_slots) else tree_slots[-1], item)
        if web is not None:
            add(3 if k > 3 else k - 1, web)
        if k > 4:
            data[4] = list(lines)
        if len(trees) > len(tree_slots) or k < 4:
            print("TIP: zoom in and click (+) on the right side of the component until it has "
                  "%d outputs, so every tree and the web get their own." % max(5, len(trees) + 2))
    g = globals()
    try:
        import scriptcontext as sc
        sticky = sc.sticky
    except Exception:
        sticky = {}
    report = []
    for param, d in zip(slots, data):
        g[str(param.NickName)] = d
        alias = sticky.get("bougainvillea_alias_" + str(param.InstanceGuid))
        if alias:
            g[alias] = d
        faces = 0
        for item in d:
            try:
                faces += item.Faces.Count
            except Exception:
                pass
        if faces:
            report.append("%s: %d mesh (%d faces)" % (param.NickName, len(d), faces))
        else:
            report.append("%s: %d items" % (param.NickName, len(d)))
    return report


def _doc_points():
    """Visible point objects in the Rhino model."""
    import Rhino
    pts = []
    doc = Rhino.RhinoDoc.ActiveDoc
    for obj in doc.Objects.FindByObjectType(Rhino.DocObjects.ObjectType.Point):
        try:
            if obj.IsDeleted or not obj.Visible:
                continue
            loc = obj.Geometry.Location
            pts.append((loc.X, loc.Y, loc.Z))
        except Exception:
            pass
    return pts


def _watch_doc_points(comp, active):
    """While the trees follow the model's points, recompute when a point is
    added, moved or deleted in Rhino."""
    import Rhino
    import Grasshopper
    import scriptcontext as sc
    state = sc.sticky.get("bougainvillea_watch")
    if state is None:
        state = {"comp": None, "active": False}

        def changed(sender, e):
            try:
                obj = getattr(e, "TheObject", None) or getattr(e, "NewRhinoObject", None)
                if obj is None or obj.ObjectType != Rhino.DocObjects.ObjectType.Point:
                    return
                c = state["comp"]
                if not state["active"] or c is None:
                    return
                gh_doc = c.OnPingDocument()
                if gh_doc is None:
                    return

                def again(d):
                    c.ExpireSolution(False)
                gh_doc.ScheduleSolution(200, Grasshopper.Kernel.GH_Document.GH_ScheduleDelegate(again))
            except Exception:
                pass

        state["handler"] = changed
        sc.sticky["bougainvillea_watch"] = state     # stored first: never hooked up twice
        Rhino.RhinoDoc.AddRhinoObject += changed
        Rhino.RhinoDoc.DeleteRhinoObject += changed
        Rhino.RhinoDoc.ReplaceRhinoObject += changed
    state["comp"] = comp
    state["active"] = active


def _run_in_grasshopper():
    comp = ghenv.Component  # noqa: F821  (provided by Grasshopper)
    try:
        if comp.RunCount > 1:
            _publish(comp, [], None, [])   # points arrived one at a time: the first run did everything
            return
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
    used = []
    for s in SETTINGS:
        role = s[0]
        default = _scaled(s, scale)[1]
        param = inputs.get(role)
        got = _values(param)
        try:
            vals[role] = float(got[0]) if got else float(default)
        except Exception:
            vals[role] = float(default)
        src = ("input '%s'" % param.NickName) if (param is not None and got) else "default"
        try:
            if param is not None and param.SourceCount > 1:
                print("NOTE: input '%s' has %d wires going into it - only the first is used. "
                      "Delete the extra slider (it may be hidden behind another one)."
                      % (param.NickName, param.SourceCount))
        except Exception:
            pass
        used.append("%s %g (%s)" % (_label(role), vals[role], src))

    pts = [p for p in (_to_point(v) for v in _values(inputs.get("points"))) if p is not None]
    following_model = False
    if not pts:
        try:
            model_pts = _doc_points()
        except Exception:
            model_pts = []
        if 1 <= len(model_pts) <= 12:
            pts = model_pts
            following_model = True
            print("Using the %d point(s) in your Rhino model as tree bases." % len(pts))
        elif len(model_pts) > 12:
            print("Your Rhino model has %d points - too many to guess which are tree bases." % len(model_pts))
    try:
        _watch_doc_points(comp, following_model)
    except Exception:
        pass
    if not pts:
        side = 236.0 * scale            # about 20 ft apart
        rad = side / math.sqrt(3.0)
        pts = [(rad * math.cos(a), rad * math.sin(a), 0.0)
               for a in (math.pi / 2, math.pi / 2 + TWO_PI / 3, math.pi / 2 + 2 * TWO_PI / 3)]
        print("No points found - showing demo trees around the origin (0,0,0).")
        print("Place points in Rhino (Point command) and the trees move to them.")

    result = build(pts, vals["diameter"], vals["thickness"], vals["webbiness"],
                   vals["height"] * feet, vals["arch"] * feet, vals["seed"], vals["flare"] * feet)
    trees, web, lines = _to_rhino(result, vals["thickness"])

    info = result["info"]
    print("%d identical trees | %d tubes in each base ring | %d branch tips | %d cross pieces per tree"
          % (info["trees"], info["trunk_tubes"], info["tips_per_tree"], info["rungs"]))
    print("Tree spacing (centre to centre): %.1f %s = %.2f ft | %d connections between trees"
          % (info["spacing"], _unit_abbrev(), info["spacing"] / feet, info["seams"]))
    for w in sorted(set(info["warnings"])):
        print("NOTE: " + w)
    report = _publish(comp, trees, web, lines)
    print("")
    print("Tree locations: " + ", ".join("(%.0f, %.0f, %.0f)" % b for b in result["bases"]))
    print("Outputs: " + " | ".join(report))
    print("Values used: " + "; ".join(used))
    print("(This is a preview. Right-click an output > Bake to make real Rhino objects.)")


if "ghenv" in globals():
    _run_in_grasshopper()
