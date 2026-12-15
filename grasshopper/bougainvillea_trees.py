# -*- coding: utf-8 -*-
"""
BOUGAINVILLEA TREES  -  Grasshopper Python script
==================================================
Makes web-like "trees" of steel tubes (like the trellises at Soundscape Park,
Miami Beach). Each tree is a bundle of tubes that rises from the ground and
spreads out in one smooth curve, forks into more branches and is tied together
with short cross pieces.

All trees are IDENTICAL copies of one design. Seen from above each canopy is
a rounded triangle: a round outer edge plus two flat sides. Each copy is turned
so its flat sides face the other two trees, so 3 copies fit together. The web that ties
neighbouring trees together is a separate output.

HOW TO USE (short version, see the README for the full steps):
  1. Put a Python script component on the Grasshopper canvas
     (Rhino 7: "GhPython Script" / Rhino 8: "Python 3 Script").
  2. Zoom in on it. Click the small (+) on the LEFT until it has 10 inputs,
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
  7  flare      how suddenly the tubes spread out: 1 = gradual, 10 = sudden
  8  spacing    tree spacing in FEET, used when no points are connected
  9  top        distance around the big top ring of ONE tree, in FEET

OUTPUTS (in this order):
  tree1, tree2, tree3   each tree on its own (one mesh each, ready to bake)
  web                   the pieces that tie the trees together
  lines                 centre lines of everything (for the "Pipe" component)
  more outputs          tree4, tree5 ... if you place more points

Points are optional. With nothing in "Tree bases", 3 trees are placed in a
perfect equal-sided triangle at the origin, "Tree spacing" apart. With points,
the spacing comes from the points (best as an equal-sided triangle).
Works in Rhino 7 and Rhino 8 (IronPython 2 or Python 3).
"""

import math
import random

TWO_PI = 2.0 * math.pi


def _flare_power(flare):
    """Flare slider 1..10 -> curve power. The tubes go up in one smooth curve
    and their distance from the centre grows like u^power (u = 0 at the ground,
    1 at the top ring). 1 = a straight cone (gradual); higher = they stay close
    together longer and then spread out suddenly, like a trumpet."""
    f = max(1.0, min(10.0, float(flare)))
    return 1.0 + 0.5 * (f - 1.0)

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
    ("flare",     1.0,  3.0,     10.0,  1,        False,    "none"),
    ("spacing",   8.0,  20.0,    50.0,  1,        False,    "feet"),
    ("top",       20.0, 76.0,    300.0, 1,        False,    "feet"),
]

SLIDER_LABELS = {
    "diameter": "Base diameter",
    "thickness": "Tube thickness",
    "webbiness": "Webbiness (1-10)",
    "height": "Height (ft)",
    "arch": "Arch depth (ft)",
    "seed": "Variation (seed)",
    "flare": "Flare (1-10)",
    "spacing": "Tree spacing (ft)",
    "top": "Top ring circumference (ft)",
}
# Sliders made by earlier versions of this script: replaced automatically
OLD_SLIDER_LABELS = {"diameter": "Base circumference", "height": "Height", "arch": "Canopy spread",
                     "flare": "Flare start (ft)"}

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
    """The one tree design, built once at the origin and copied to every point.
    Seen from above it is a rounded triangle: a round outer edge and two flat
    sides that face the two neighbouring trees. In this 'local' drawing the
    flat sides face -30 and +30 degrees; each copy is turned so they face its
    neighbours, so three copies in an equal-sided triangle fit together."""

    SIDES = (-math.pi / 6.0, math.pi / 6.0)

    def __init__(self, r0, height, apothem, rbase, dip, thickness, power, rng):
        self.r0 = r0
        self.H = height
        self.power = power              # how suddenly the tubes spread (see _flare_power)
        self.a = apothem                # centre to a flat side
        self.rbase = rbase              # radius of the round outer edge
        self.dip = dip                  # how far the middle of a flat side sags
        self.t = thickness
        self.ph1 = rng.uniform(0.0, TWO_PI)
        self.ph2 = rng.uniform(0.0, TWO_PI)
        self.twist = rng.uniform(-0.3, 0.3)
        self.rot = rng.uniform(0.0, TWO_PI)
        self.nodes = []
        self.rim = []                   # list of (theta, point, label)
        self.set_size(rbase)

    def set_size(self, rbase, apothem=None):
        if apothem is not None:
            self.a = apothem
        self.rbase = rbase
        self.ks = 0.07 * rbase                              # how rounded the corners are
        self.rc = max(0.92 * rbase, 1.02 * self.a + self.t)  # where the sag starts

    def perimeter(self, steps=360):
        """Distance around the top ring, measured in plan."""
        pts = []
        for q in range(steps):
            th = TWO_PI * q / float(steps)
            r = self.rend(th)[0]
            pts.append((r * math.cos(th), r * math.sin(th)))
        return sum(math.hypot(pts[q][0] - pts[q - 1][0], pts[q][1] - pts[q - 1][1])
                   for q in range(steps))

    def rfree(self, th):
        wob = 0.6 * math.sin(2.0 * th + self.ph1) + 0.4 * math.sin(3.0 * th + self.ph2)
        return self.rbase * (1.0 + 0.08 * wob)

    def rend(self, th):
        """Distance from the centre to the canopy edge in direction th, and a
        label: -1 for the round edge, 0 or 1 for the two flat sides."""
        vals = [self.rfree(th)]
        labels = [-1]
        for k, side in enumerate(self.SIDES):
            cs = math.cos(th - side)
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
        """The round edge is at full height, the middle of each flat side sags by 'dip'."""
        f = (self.rc - r) / (self.rc - self.a)
        f = max(0.0, min(1.0, f))
        return self.H - self.dip * f

    def boundary_point(self, th):
        r, lab = self.rend(th)
        return (r * math.cos(th), r * math.sin(th), self.zrim(r)), lab

    def rib_point(self, node, u):
        th = node.theta(u) + self.twist * u
        r_end, _ = self.rend(th)
        r = self.r0 + (r_end - self.r0) * (u ** self.power)   # one smooth curve
        z = self.zrim(r_end) * u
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


def build(bases, diameter, thickness, webbiness, height, arch, seed, flare, top=None):
    """All lengths in model units. diameter = outside edge of one base tube to
       the outside edge of the opposite one. arch = how far the middle of each
       flat side sags. flare = 1 (gradual) .. 10 (sudden). top = distance
       around the top ring of one tree (None = automatic).
       Returns a dict:
         tree   one tree at the origin: ribs, rim, rungs (lists of polylines)
         bases  where the copies go
         turns  how far each copy is turned (radians, around its base point)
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

    # --- spacing of the layout and which way each copy is turned
    edges = _mst(bases)
    if edges:
        W = sum(e[2] for e in edges) / float(len(edges))
    else:
        W = 1.1 * H
    gap = min(0.25 * W, max(3.5 * t, 0.025 * W))
    apothem = 0.5 * (W - gap)
    if apothem < r0 + 4.0 * t:
        warnings.append("The points are too close together for trees this wide at the base.")
        apothem = r0 + 4.0 * t
    rbase = max(1.3 * 0.5 * W, apothem + 2.0 * t)      # changed below to match 'top'

    # the flat sides face the middle of the group
    if n >= 3:
        gx = sum(b[0] for b in bases) / float(n)
        gy = sum(b[1] for b in bases) / float(n)
        turns = [math.atan2(gy - b[1], gx - b[0]) for b in bases]
    elif n == 2:
        phi = math.atan2(bases[1][1] - bases[0][1], bases[1][0] - bases[0][0])
        turns = [phi + _Tree.SIDES[1], phi + math.pi + _Tree.SIDES[1]]
    else:
        turns = [0.0] * n

    def facing_side(i, phi):
        """Which flat side of tree i faces direction phi, and how far off it is."""
        best = None
        for k, side in enumerate(_Tree.SIDES):
            off = abs(_wrap(phi - turns[i] - side))
            if best is None or off < best[1]:
                best = (k, off)
        return best

    fits = True
    if n > 3:
        fits = False
        warnings.append("These trees are made to fit in groups of 3 (each has 2 flat sides).")
    for (i, j, d) in edges:
        phi = math.atan2(bases[j][1] - bases[i][1], bases[j][0] - bases[i][0])
        if (abs(d - W) > 0.03 * W or facing_side(i, phi)[1] > math.radians(3.0)
                or facing_side(j, phi + math.pi)[1] > math.radians(3.0)):
            fits = False
    if n == 3 and fits:
        d3 = math.hypot(bases[0][0] - bases[2][0], bases[0][1] - bases[2][1])
        d3 = min(d3, math.hypot(bases[1][0] - bases[2][0], bases[1][1] - bases[2][1]),
                 math.hypot(bases[0][0] - bases[1][0], bases[0][1] - bases[1][1]))
        fits = abs(d3 - W) < 0.03 * W
    if not fits and n <= 3:
        warnings.append("The points are not an even triangle, so the copies don't line up exactly. "
                        "For a perfect fit, put each point %.1f apart (equal-sided triangle)." % W)

    # --- how suddenly the tubes spread out
    power = _flare_power(flare)
    fork_w = 0.25

    # --- the one tree, built at the origin
    tr = _Tree(r0, H, apothem, rbase, dip, t, power, rng)
    ribs, rungs = [], []

    # --- size of the top ring: find the round edge that gives the asked circumference
    r_min = apothem / 0.9 + t            # smaller than this and the flat sides disappear
    r_max = 6.0 * apothem + 10.0 * t
    tr.set_size(r_min)
    c_min = tr.perimeter()
    tr.set_size(r_max)
    c_max = tr.perimeter()
    if top is None or float(top) <= 0.0:
        tr.set_size(rbase)
    elif float(top) < c_min:
        # smaller than the trees' meeting size: shrink the whole outline,
        # so the trees no longer touch and the web stretches across the gap
        k_lo = min(1.0, (r0 + 3.0 * t) / apothem)
        tr.set_size(r_min * k_lo, apothem * k_lo)
        if tr.perimeter() >= float(top):
            warnings.append("Top ring circumference is limited by the base of the tree "
                            "(see 'Top ring' above).")
        else:
            lo_k, hi_k = k_lo, 1.0
            for _ in range(40):
                mid_k = 0.5 * (lo_k + hi_k)
                tr.set_size(r_min * mid_k, apothem * mid_k)
                if tr.perimeter() < float(top):
                    lo_k = mid_k
                else:
                    hi_k = mid_k
            k = 0.5 * (lo_k + hi_k)
            tr.set_size(r_min * k, apothem * k)
        apothem = tr.a
    elif float(top) >= c_max:
        tr.set_size(r_max)
        warnings.append("Top ring circumference is limited to about 6 times the tree spacing.")
    else:
        lo_r, hi_r = r_min, r_max
        for _ in range(40):
            mid_r = 0.5 * (lo_r + hi_r)
            tr.set_size(mid_r)
            if tr.perimeter() < float(top):
                lo_r = mid_r
            else:
                hi_r = mid_r
        tr.set_size(0.5 * (lo_r + hi_r))
    rbase = tr.rbase
    top_circ = tr.perimeter()

    S = TWO_PI / n_trunks
    cuts = [tr.rot + k * S + rng.uniform(-0.12, 0.12) * S for k in range(n_trunks)]
    cuts.append(cuts[0] + TWO_PI)

    def grow(node, depth):
        if depth >= levels:
            node.u1 = 1.0
            return
        # forks happen once the tubes have started to spread out
        frac = 0.08 + 0.55 * (depth + 0.5) / levels + rng.uniform(-0.04, 0.04)
        u_fork = max(frac, 0.01) ** (1.0 / power)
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
    u_lo = max(0.16, 0.06 ** (1.0 / power))   # the tight bottom part has no cross pieces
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

    def place(p, i):
        """Point of the local tree -> where it sits in copy i."""
        c, sn = math.cos(turns[i]), math.sin(turns[i])
        b = bases[i]
        return (b[0] + c * p[0] - sn * p[1], b[1] + sn * p[0] + c * p[1], b[2] + p[2])

    for i in range(n):
        for j in range(i + 1, n):
            bi, bj = bases[i], bases[j]
            d = math.hypot(bj[0] - bi[0], bj[1] - bi[1])
            phi = math.atan2(bj[1] - bi[1], bj[0] - bi[0])
            ki, offi = facing_side(i, phi)
            kj, offj = facing_side(j, phi + math.pi)
            if not (0.7 * W < d < 1.35 * W) or offi > math.radians(15.0) or offj > math.radians(15.0):
                continue                     # not next to each other
            # rim samples on the facing sides, as (angle in the world, point in the world)
            si = [(th + turns[i], place(p, i)) for (th, p, lab) in tr.rim if lab == ki]
            sj = [(th + turns[j], place(p, j)) for (th, p, lab) in tr.rim if lab == kj]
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

            def rim_at(idx, samples, phi_side, target):
                def world(angle):
                    return place(tr.boundary_point(angle - turns[idx])[0], idx)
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
                    return world(phi_side + a)
                a0, a1, t0 = best
                for _ in range(30):
                    am = 0.5 * (a0 + a1)
                    tm = tau(world(phi_side + am))
                    if (t0 - target) * (tm - target) <= 0.0:
                        a1 = am
                    else:
                        a0, t0 = am, tm
                return world(phi_side + 0.5 * (a0 + a1))

            K = max(1, int(round((hi - lo) / cell)))
            step = (hi - lo) / K
            A = [rim_at(i, si, phi, lo + step * k) for k in range(K + 1)]
            B = [rim_at(j, sj, phi + math.pi, lo + step * (k + 0.5)) for k in range(K)]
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
        "flare_power": power,
        "top_circumference": top_circ,
        "fits": fits,
        "warnings": warnings,
    }
    return {"tree": {"ribs": ribs, "rim": rim, "rungs": rungs},
            "bases": bases, "turns": turns, "web": stitches, "info": info}


# ---------------------------------------------------------------------------
#  GRASSHOPPER PART
# ---------------------------------------------------------------------------

ROLE_ORDER = ["points", "diameter", "thickness", "webbiness", "height", "arch", "seed", "flare", "spacing",
              "top"]
ROLE_KEYS = {
    "points": ["point", "pts", "location", "bases"],
    "diameter": ["diam", "girth", "trunk", "basecirc"],
    "thickness": ["thick", "tube", "pipe"],
    "webbiness": ["web", "dens"],
    "height": ["height", "tall"],
    "arch": ["arch", "dip", "sag", "spread", "canopy"],
    "seed": ["seed", "random", "vari"],
    "flare": ["flare"],
    "spacing": ["spac", "apart", "distance"],
    "top": ["top", "ring", "outer"],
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
        key = "bougainvillea_setup_v4_" + str(param.InstanceGuid)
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
    for b, turn in zip(result["bases"], result["turns"]):
        move = rg.Vector3d(b[0], b[1], b[2])
        tl = []
        for c, _, _ in tree_curves:
            cc = c.DuplicateCurve()
            cc.Rotate(turn, rg.Vector3d.ZAxis, rg.Point3d.Origin)
            cc.Translate(move)
            tl.append(cc)
        lines.extend(tl)
        if tree_mesh is not None:
            m = tree_mesh.DuplicateMesh()
            m.Rotate(turn, rg.Vector3d.ZAxis, rg.Point3d.Origin)
            m.Translate(move)
            trees.append(m)
        else:                                   # no tubes: at least show the centre lines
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


def _watch_doc_points(comp, active):
    """An older version followed the model's points live; this keeps that
    switched off (it is only called with active=False now)."""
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
    try:
        _watch_doc_points(comp, False)      # switch off point-following from an older version
    except Exception:
        pass
    if pts:
        print("Trees placed on the %d point(s) in 'Tree bases' (the spacing slider is not used)." % len(pts))
    else:
        # no points: 3 trees in an equal-sided triangle, so they fit perfectly
        side = vals["spacing"] * feet
        pts = [(0.0, 0.0, 0.0), (side, 0.0, 0.0), (0.5 * side, side * math.sqrt(3.0) / 2.0, 0.0)]
        print("No points used - 3 trees in a perfect triangle, %g ft apart, starting at the origin (0,0,0)."
              % vals["spacing"])

    result = build(pts, vals["diameter"], vals["thickness"], vals["webbiness"],
                   vals["height"] * feet, vals["arch"] * feet, vals["seed"], vals["flare"],
                   vals["top"] * feet)
    trees, web, lines = _to_rhino(result, vals["thickness"])

    info = result["info"]
    print("%d identical trees | %d tubes in each base ring | %d branch tips | %d cross pieces per tree"
          % (info["trees"], info["trunk_tubes"], info["tips_per_tree"], info["rungs"]))
    print("Tree spacing (centre to centre): %.1f %s = %.2f ft | %d connections between trees"
          % (info["spacing"], _unit_abbrev(), info["spacing"] / feet, info["seams"]))
    print("Top ring of each tree: %.1f ft around" % (info["top_circumference"] / feet))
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
