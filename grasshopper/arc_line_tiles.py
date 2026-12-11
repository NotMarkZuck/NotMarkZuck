"""
Arc + Line tile grid  (GhPython component, Rhino 7 or 8)

INPUTS (right-click each input on the component to set the type hint):
    ArcModule    : Geometry, List Access   - your arc tile (the 3 curved bands)
    LineModule   : Geometry, List Access   - your line tile (the 3 straight bands)
    Width        : int,   Item Access      - number of tiles across (slider, e.g. 1 to 100)
    Height       : int,   Item Access      - number of tiles up (slider, e.g. 1 to 100)
    (an older 'Size' input still works: it is used for whichever of Width/Height is missing)
    Seed         : int,   Item Access      - change it for a new random pattern
    ArcMix       : float, Item Access      - 0 = all lines, 1 = all arcs (slider 0.00-1.00, try 0.65)
    Connected    : bool,  Item Access      - True = bands never break (snake pattern)
    CellSize     : float, Item Access      - size of one cell (1.0 for 1 inch)
    ArcCorner    : int,   Item Access      - which corner your arc module curves around
                                             0 = top-left, 1 = top-right, 2 = bottom-right, 3 = bottom-left
    LinesHorizontal : bool, Item Access    - True if your line module's bands run left-right

OUTPUTS:
    Tiles   : all placed tile geometry
    States  : the state of each cell (0-3 = arc rotated, 4 = lines horizontal, 5 = lines vertical)
    Cells   : the outline of each grid cell (handy for checking)
"""
import random
import Rhino.Geometry as rg

# ---- defaults so the component works even with empty inputs ----
def _get(name):
    try:
        return globals()[name]
    except KeyError:
        return None

_size = _get('Size')
if _size is None or _size < 1: _size = 10
Width, Height = _get('Width'), _get('Height')
if Width is None or Width < 1: Width = _size
if Height is None or Height < 1: Height = _size
if Seed is None: Seed = 1
if ArcMix is None: ArcMix = 0.65
if Connected is None: Connected = True
if CellSize is None or CellSize <= 0: CellSize = 1.0
if ArcCorner is None: ArcCorner = 1          # matches the screenshot: arcs curve around the top-right corner
if LinesHorizontal is None: LinesHorizontal = True

NX, NY = int(Width), int(Height)
s = float(CellSize)

# Which edges each state has bands touching: [top, right, bottom, left]
# States 0-3: arc curving around corner 0=TL, 1=TR, 2=BR, 3=BL.  4: lines horizontal.  5: lines vertical.
OPEN = [
    [1, 0, 0, 1],
    [1, 1, 0, 0],
    [0, 1, 1, 0],
    [0, 0, 1, 1],
    [0, 1, 0, 1],
    [1, 0, 1, 0],
]


import System
import Rhino


def coerce(item):
    """Turn whatever Grasshopper hands us (geometry, a Rhino object id, a goo wrapper) into geometry."""
    if item is None:
        return None
    if isinstance(item, System.Guid):
        obj = Rhino.RhinoDoc.ActiveDoc.Objects.FindId(item)
        return obj.Geometry if obj else None
    if hasattr(item, "Value") and not isinstance(item, rg.GeometryBase):
        item = item.Value  # unwrap Grasshopper goo
    if hasattr(item, "Geometry") and not isinstance(item, rg.GeometryBase):
        item = item.Geometry  # Rhino object
    return item if isinstance(item, rg.GeometryBase) else None


def as_list(x):
    if x is None:
        return []
    if isinstance(x, (list, tuple)):
        return list(x)
    try:
        if not isinstance(x, rg.GeometryBase) and not isinstance(x, System.Guid):
            return list(x)
    except TypeError:
        pass
    return [x]


def to_unit_cell(geo_list):
    """Copy the module and move it so its bounding box starts at (0,0,0)."""
    geo_list = [g for g in (coerce(i) for i in as_list(geo_list)) if g is not None]
    out = []
    bbox = rg.BoundingBox.Empty
    if not geo_list:
        return out
    for g in geo_list:
        bbox.Union(g.GetBoundingBox(True))
    move = rg.Transform.Translation(-bbox.Min.X, -bbox.Min.Y, -bbox.Min.Z)
    for g in geo_list:
        if g is None: continue
        d = g.Duplicate()
        d.Transform(move)
        out.append(d)
    return out


arc_base = to_unit_cell(ArcModule)
line_base = to_unit_cell(LineModule)
print("Arc pieces read: %d   Line pieces read: %d" % (len(arc_base), len(line_base)))
if not arc_base or not line_base:
    print("A module is empty. Right-click ArcModule/LineModule: set List Access, and Type hint = No Type Hint or GeometryBase.")
center = rg.Point3d(s / 2.0, s / 2.0, 0)


def rotate_ccw(quarters):
    return rg.Transform.Rotation(quarters * 1.5707963267948966, rg.Vector3d.ZAxis, center)


# Build the 6 oriented versions of the modules once.
# A counter-clockwise quarter turn moves the arc's corner TL->BL->BR->TR, i.e. corner c -> (c - 1) mod 4.
variants = []
for state in range(6):
    if state < 4:
        k = (ArcCorner - state) % 4
        src = arc_base
    else:
        want_horizontal = (state == 4)
        k = 0 if want_horizontal == bool(LinesHorizontal) else 1
        src = line_base
    xf = rotate_ccw(k)
    geos = []
    for g in src:
        d = g.Duplicate()
        d.Transform(xf)
        geos.append(d)
    variants.append(geos)


def pick(options, rnd):
    weights = [ArcMix if o < 4 else (1.0 - ArcMix) for o in options]
    total = sum(weights)
    if total <= 0:
        return rnd.choice(options)
    r = rnd.random() * total
    for o, w in zip(options, weights):
        r -= w
        if r <= 0:
            return o
    return options[-1]


# ---- fill the grid row by row ----
rnd = random.Random(Seed)
grid = [[0] * NX for _ in range(NY)]
for y in range(NY):
    for x in range(NX):
        options = range(6)
        if Connected:
            options = [o for o in options
                       if (y == 0 or OPEN[o][2] == OPEN[grid[y - 1][x]][0])   # match the tile below
                       and (x == 0 or OPEN[o][3] == OPEN[grid[y][x - 1]][1])]  # match the tile to the left
        grid[y][x] = pick(list(options), rnd)

# ---- place geometry ----
Tiles, States, Cells = [], [], []
for y in range(NY):
    for x in range(NX):
        st = grid[y][x]
        States.append(st)
        move = rg.Transform.Translation(x * s, y * s, 0)
        for g in variants[st]:
            d = g.Duplicate()
            d.Transform(move)
            Tiles.append(d)
        Cells.append(rg.Rectangle3d(rg.Plane(rg.Point3d(x * s, y * s, 0), rg.Vector3d.ZAxis), s, s).ToNurbsCurve())

print("Tiles placed: %d" % len(Tiles))
