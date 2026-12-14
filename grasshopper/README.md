# Bougainvillea Trees: Grasshopper script

This script makes steel-tube "trees" like the bougainvillea trellises at Soundscape
Park in Miami Beach. Each tree starts as a ring of tubes at the ground. The tubes
rise, fork, and flare out like a vase, with short cross pieces between them. At
the top, the canopies of neighbouring trees are stitched together, so the webs
connect.

![preview](preview.png)

Everything lives in one file: **`bougainvillea_trees.py`**.

---

## One-time setup (about 5 minutes)

1. **In Rhino, place 3 points** where you want the trees. Use the `Point` command.
2. **Open Grasshopper.** Type `Grasshopper` in Rhino's command line.
3. **Add a Python component.** Double-click on the empty grey canvas and type `python`:
   - Rhino 8: pick **Python 3 Script**
   - Rhino 7: pick **GhPython Script**
4. **Give it 7 inputs.** Zoom in on the component with the scroll wheel until you see small
   **⊕ / ⊖** signs on its left side. Click **⊕** until it has 7 inputs. It starts with 2.
   *(Optional: click ⊕ on the right side once too, which adds output `b`, the centre lines.)*
5. **Paste the code.** Double-click the component to open the editor. Press Ctrl+A, delete,
   and paste the whole contents of `bougainvillea_trees.py`.
   - Rhino 7: click **OK**.
   - Rhino 8: click the **Run** button (▶), then close the editor.
6. **Wait a second.** Six sliders and a box called **"Tree bases"** appear on their own and
   wire themselves in. A demo of 3 trees shows up at the origin.
7. **Use your own points.** Right-click the **"Tree bases"** box, choose
   **Set Multiple Geometries**, click your 3 points in Rhino, and press **Enter**.
   The trees jump to your points. If you move the points in Rhino later, the trees follow.

## The sliders

| Slider | What it does |
|---|---|
| **Base diameter** | Width of the ring of tubes at the ground, measured from the **outside edge of one tube to the outside edge of the opposite tube**. Bigger = fatter trunk with more tubes. In your file's units (e.g. inches). |
| **Tube thickness** | Diameter of the steel tubes. In your file's units (e.g. inches). |
| **Webbiness (1-10)** | 1 = a few plain ribs. Around 3 the ribs start to fork. Higher = more forks and more cross pieces. 10 = a dense web. |
| Height (ft) | Total height of the trees. **Always in feet**, whatever units your file uses. |
| Canopy spread | Canopy size. 1 = canopies meet. More = bigger canopies with deeper arches where they meet. |
| Variation (seed) | Change it for a different random version of the same design. |

Base diameter and tube thickness use your Rhino file's units (the slider names show which).
Height is always in feet. In an inch file the defaults are a 34 in base, 4.5 in tubes and
18 ft height.

**Updating from the first version?** Just paste the new code into the same component.
The old "Base circumference" and "Height" sliders are swapped for the new ones by themselves.

## Getting the geometry into Rhino

- Right-click output **`a`** and choose **Bake**. That gives you the tubes as one mesh.
- For smooth NURBS tubes instead: connect output **`b`** (centre lines) to Grasshopper's
  **Pipe** component, set its radius to half the tube thickness, then bake that.
  It's slower, so do this last.

## If something looks off

- **Sliders didn't appear on their own.** Make them by hand. Double-click the canvas and
  type `8<34<80` (that means min<value<max), press Enter, and wire it to the 2nd input.
  Do the same for the other inputs, in this order (values for an inch file):
  1. points: a **Geometry** box (double-click the canvas, type `geometry`)
  2. base diameter (in): `8<34<80`
  3. thickness (in): `1<4.5<16`
  4. webbiness: `1<6<10`
  5. height (ft): `6<18<40`
  6. spread: `0.5<1<2`
  7. seed: `0<7<100`
- **The trees don't touch at the top.** Turn **Canopy spread** up. The component's `out`
  output also prints a note when this happens.
- **Everything is far too big or too small.** Check your Rhino units (`Units` command).
- **It feels slow while dragging sliders.** Keep webbiness low while you play with the
  layout, then turn it up at the end.

You can rename the inputs if you like (right-click an input, then type in the top box).
The script goes by their **order**, so renaming is optional.
