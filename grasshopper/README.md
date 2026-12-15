# Bougainvillea Trees: Grasshopper script

This script makes steel-tube "trees" like the bougainvillea trellises at Soundscape
Park in Miami Beach. Each tree is a bundle of tubes that rises from the ground
and spreads out in one smooth curve. The tubes fork and are tied together with
short cross pieces.

- **Every tree is an identical copy** of one design.
- **Seen from above, each canopy is a rounded triangle:** a round outer edge plus two flat
  sides. Each tree is turned so its flat sides face the other two, so 3 trees fit together.
- **Each tree has its own output,** and so does the web that ties the trees together.
  You can preview or bake each one on its own.

![preview](preview.png)

Everything lives in one file: **`bougainvillea_trees.py`**.

---

## One-time setup (about 5 minutes)

1. **In Rhino, place 3 points** where you want the trees. Use the `Point` command.
   For a perfect fit, make them an **equal-sided triangle**. About 20 ft apart is a good start.
2. **Open Grasshopper.** Type `Grasshopper` in Rhino's command line.
3. **Add a Python component.** Double-click on the empty grey canvas and type `python`:
   - Rhino 8: pick **Python 3 Script**
   - Rhino 7: pick **GhPython Script**
4. **Give it 10 inputs and 5 outputs.** Zoom in on the component with the scroll wheel until
   you see small **⊕ / ⊖** signs.
   - Click **⊕** on the **left** side until there are **10 inputs**.
   - Click **⊕** on the **right** side until there are **5 outputs** (not counting `out`).
5. **Paste the code.** Double-click the component to open the editor. Press Ctrl+A, delete,
   and paste the whole contents of `bougainvillea_trees.py`.
   - Rhino 7: click **OK**.
   - Rhino 8: click the **Run** button (▶), then close the editor.
6. **Wait a second.** The sliders and a **"Tree bases"** box appear and wire themselves in.
   The outputs rename themselves to **tree1, tree2, tree3, web, lines**.
7. **Done.** Three trees appear in a perfect triangle starting at the origin (0,0,0).
   Use the **Tree spacing (ft)** slider to set how far apart they are.
   - **Want them at specific spots instead?** Place points in Rhino, right-click the
     **"Tree bases"** box, choose **Set Multiple Geometries**, select the points and press
     **Enter**. With points connected, the spacing slider is ignored.

The trees in the viewport are a Grasshopper **preview**. You can't click them in Rhino.
To turn a tree into a real Rhino object, right-click its output and choose **Bake**.

**Already set up from an earlier version?** Paste the new code into the same component,
then add the missing inputs and outputs with ⊕: 10 inputs, 5 outputs. The new sliders appear
on their own. Old sliders are swapped for new ones: "Canopy spread" becomes "Arch depth",
and "Flare start (ft)" becomes "Flare (1-10)".

## The sliders

| Slider | Units | What it does |
|---|---|---|
| **Base diameter** | file units (in) | Width of the tube ring at the ground, from the **outside edge of one tube to the outside edge of the opposite tube**. |
| **Tube thickness** | file units (in) | Diameter of the steel tubes. |
| **Webbiness (1-10)** | – | 1 = a few plain ribs. Around 3 the ribs start to fork. Higher = more forks and cross pieces. |
| **Height** | feet | Total height of the trees (to the highest points of the canopy). |
| **Arch depth** | feet | How far the middle of each flat side dips below the round outer edge. 0 = flat top. |
| **Variation (seed)** | – | A different random version of the same design. All trees still match. |
| **Tree spacing** | feet | Centre-to-centre distance between trees when no points are connected. The canopies resize so they always meet. |
| **Flare (1-10)** | – | How suddenly the tubes spread out. The curve is always smooth from the ground up. 1 = gradual, like a cone. 10 = the tubes stay close together most of the way up, then spread out suddenly, like a trumpet. |
| **Top ring circumference** | feet | Distance around the big top ring of one tree. Bigger = the round outer edge reaches further out. Below the size where the trees meet (about 80 ft at 20 ft spacing), the trees shrink apart and the web stretches across the gap. |

## The outputs

| Output | What it holds |
|---|---|
| **tree1**, **tree2**, **tree3** | Each tree on its own, without the connecting web. |
| **web** | Only the zig-zag pieces that tie neighbouring trees together. |
| **lines** | Centre lines of everything, for smooth NURBS tubes (see below). |

- **To see one tree:** click its output node. Its tree lights up green in Rhino.
- **To get it into Rhino:** right-click the output and choose **Bake**. Each tree comes out
  as one mesh, so you can select, copy, and move it as a single piece.
- **For smooth NURBS tubes:** connect `lines` to Grasshopper's **Pipe** component,
  with the radius set to half the tube thickness. It's slower, so do this last.
- **With more than 3 points:** add more outputs and they become tree4, tree5 and so on.

## Making copies by hand

The trees fit together when their centres are an **equal-sided triangle**, spaced exactly the
**tree spacing**. The component's `out` output prints the spacing, for example
`Tree spacing (centre to centre): 236.0 in = 19.67 ft`.

Each tree's flat sides face the centre of the triangle. To make a copy by hand, use Rhino's
**Rotate** with **Copy=Yes**, turning the baked tree by **120°** around the centre of the
triangle. Do it twice and you have all 3 trees, fitting together like the generated ones.

## If something looks off

- **I don't see anything.** Look at the `out` output of the component and check:
  - **Tree locations:** where the trees were placed. Zoom there in Rhino.
  - **Outputs:** what each output received. Each tree should be a mesh with thousands of faces.
  - Also check that the component isn't greyed out and that Grasshopper's preview is on.
    The preview buttons are in Grasshopper's top toolbar.

- **The `out` output says the points are not an even triangle.** The trees will overlap a
  little or leave gaps. Move your points so all three distances match the spacing it suggests.
- **Sliders didn't appear on their own.** Make them by hand. Double-click the canvas and
  type `min<value<max`, for example `8<34<80`, then press Enter. Wire each slider to the
  inputs in this order (inch file):
  1. points: a **Geometry** box (double-click the canvas, type `geometry`)
  2. base diameter (in): `8<34<80`
  3. thickness (in): `1<4.5<16`
  4. webbiness: `1<6<10`
  5. height (ft): `6<18<40`
  6. arch depth (ft): `0<2<8`
  7. seed: `0<7<100`
  8. flare (1-10): `1<3<10`
  9. tree spacing (ft): `8<20<50`
  10. top ring circumference (ft): `20<76<300`
- **Outputs didn't rename.** That's fine: they still work by order (1st = tree1,
  2nd = tree2, 3rd = tree3, 4th = web, 5th = lines). You can rename them yourself by
  right-clicking an output and typing in the top box.
- **It feels slow while dragging sliders.** Keep webbiness low while you play, then turn it up.
