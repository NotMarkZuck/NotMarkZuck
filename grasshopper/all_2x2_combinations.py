"""
All 2x2 combinations of the Arc + Line modules  (GhPython / Py3 component, Rhino 7 or 8)

Lays out every 2x2 block that can be made from the 6 tile states (6^4 = 1296),
with a gap between blocks, like the gallery on the web explorer.

INPUTS (zoom in on the component and use + to add them, then right-click to rename):
    ArcModule       : List Access  - your arc tile pieces
    LineModule      : List Access  - your line tile pieces
    CellSize        : float  - size of one tile (default 1.0)
    Gap             : float  - space between 2x2 blocks (default 0.5)
    Columns         : int    - blocks per row (default 48, giving a 48 x 27 rectangle)
    ConnectedOnly   : bool   - False = all 1296, True = only the 82 where every band connects
    ArcCorner       : int    - corner your arc curves around: 0 top-left, 1 top-right, 2 bottom-right, 3 bottom-left
    LinesHorizontal : bool   - True if your line module runs left-right

OUTPUTS (keep the first output named "out" for messages, then add these):
    Tiles      : tile geometry, one branch per 2x2 block (so you can colour or pick blocks)
    States     : the 4 tile states of each block, one branch per block (0-3 arcs, 4 lines -, 5 lines |)
    Connected  : True/False per block, whether all bands join up inside the block
    Frames     : outline of each 2x2 block
"""
import System
import Rhino
import Rhino.Geometry as rg
from Grasshopper import DataTree
from Grasshopper.Kernel.Data import GH_Path

# ---- defaults ----
try: CellSize
except NameError: CellSize = None
if CellSize is None or CellSize <= 0: CellSize = 1.0
try: Gap
except NameError: Gap = None
if Gap is None or Gap < 0: Gap = 0.5
try: Columns
except NameError: Columns = None
if Columns is None or Columns < 1: Columns = 48
try: ConnectedOnly
except NameError: ConnectedOnly = None
if ConnectedOnly is None: ConnectedOnly = False
try: ArcCorner
except NameError: ArcCorner = None
if ArcCorner is None: ArcCorner = 1
try: LinesHorizontal
except NameError: LinesHorizontal = None
if LinesHorizontal is None: LinesHorizontal = True

s = float(CellSize)
g = float(Gap)
cols = int(Columns)

# open edges [top, right, bottom, left] for the 6 states
OPEN = [[1, 0, 0, 1], [1, 1, 0, 0], [0, 1, 1, 0], [0, 0, 1, 1], [0, 1, 0, 1], [1, 0, 1, 0]]


def coerce(item):
    if item is None: return None
    if isinstance(item, System.Guid):
        obj = Rhino.RhinoDoc.ActiveDoc.Objects.FindId(item)
        return obj.Geometry if obj else None
    if hasattr(item, "Value") and not isinstance(item, rg.GeometryBase): item = item.Value
    if hasattr(item, "Geometry") and not isinstance(item, rg.GeometryBase): item = item.Geometry
    return item if isinstance(item, rg.GeometryBase) else None


def as_list(x):
    if x is None: return []
    if isinstance(x, (list, tuple)): return list(x)
    if isinstance(x, (rg.GeometryBase, System.Guid)): return [x]
    try: return list(x)
    except TypeError: return [x]


def to_unit_cell(items):
    geos = [c for c in (coerce(i) for i in as_list(items)) if c is not None]
    if not geos: return []
    bb = rg.BoundingBox.Empty
    for x in geos: bb.Union(x.GetBoundingBox(True))
    mv = rg.Transform.Translation(-bb.Min.X, -bb.Min.Y, -bb.Min.Z)
    out = []
    for x in geos:
        d = x.Duplicate(); d.Transform(mv); out.append(d)
    return out


arc_base = to_unit_cell(ArcModule)
line_base = to_unit_cell(LineModule)
print("Arc pieces read: %d   Line pieces read: %d" % (len(arc_base), len(line_base)))

center = rg.Point3d(s / 2.0, s / 2.0, 0)
variants = []
for st in range(6):
    if st < 4:
        k = (ArcCorner - st) % 4; src = arc_base
    else:
        k = 0 if (st == 4) == bool(LinesHorizontal) else 1; src = line_base
    xf = rg.Transform.Rotation(k * 1.5707963267948966, rg.Vector3d.ZAxis, center)
    geos = []
    for x in src:
        d = x.Duplicate(); d.Transform(xf); geos.append(d)
    variants.append(geos)


def connected(a, b, c, d):
    # a b   (top row)
    # c d   (bottom row)
    return (OPEN[a][1] == OPEN[b][3] and OPEN[c][1] == OPEN[d][3] and
            OPEN[a][2] == OPEN[c][0] and OPEN[b][2] == OPEN[d][0])


Tiles, States, Frames, Connected = DataTree[object](), DataTree[object](), [], []
step = 2 * s + g
i = 0
for a in range(6):
    for b in range(6):
        for c in range(6):
            for d in range(6):
                ok = connected(a, b, c, d)
                if ConnectedOnly and not ok:
                    continue
                ox = (i % cols) * step
                oy = -(i // cols) * step          # rows go downward
                path = GH_Path(i)
                # top-left, top-right, bottom-left, bottom-right
                for st, (cx, cy) in zip((a, b, c, d), ((0, 1), (1, 1), (0, 0), (1, 0))):
                    mv = rg.Transform.Translation(ox + cx * s, oy + cy * s, 0)
                    for x in variants[st]:
                        dup = x.Duplicate(); dup.Transform(mv); Tiles.Add(dup, path)
                    States.Add(st, path)
                Connected.append(ok)
                Frames.append(rg.Rectangle3d(rg.Plane(rg.Point3d(ox, oy, 0), rg.Vector3d.ZAxis), 2 * s, 2 * s).ToNurbsCurve())
                i += 1

print("Blocks placed: %d   (of which connected: %d)" % (i, sum(1 for v in Connected if v)))
