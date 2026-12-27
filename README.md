# 3Dn00b

Software for people getting into 3D printing and want to start with something easier than CAD software. The goal is to have everyone interested in starting 3D printing in focus, not advanced designers. The program is vibe-coded, so if that's not your thing you can look elsewhere.

![3Dn00b showing a Raspberry Pi case with posts, openings and a lid](docs/screenshot.png)

**3Dn00b is deliberately *not* a CAD program.** You pick a shape, type the
sizes in millimetres, add holes and a lid, and export files your slicer can
print. No sketches, no constraints, no feature trees.

## What it can do (version 0.34.0)

- **Templates** to start from, already sized to fit. Pick one under **What are you making?**
  in the Shape step, then change anything you like; Undo takes you back.
  Choosing **Box** or **Round container** after a template starts over with a
  plain one (for your own designs, those buttons just change the shape).
  **Save as my template…** keeps your own design in the list (under *My
  templates*), to start new designs from it; rename or remove them from the
  same list.
  - *Cases for boards* (posts, openings for the sockets, a lid): Raspberry Pi
    3 / 4 / 5 (also with a 30 mm fan or a GPIO ribbon-cable slot in the lid),
    Pi 5 with an M.2 HAT+ or AI HAT+, Pi 3 A+, Pi Zero / Zero 2 W, two Pi Zero 2 W
    stacked crosswise, Pi Pico / Pico 2 (also W), Arduino Uno R3 / R4, Mega 2560
    and Nano (Nano, Nano Every, Nano ESP32), ESP32-S3-DevKitC-1, 30-pin ESP32
    DevKit, Orange Pi Zero 3, a half-size
    breadboard box, and a project box for your own board. Every board's holes and
    sockets are checked against the maker's official drawings, except the 30-pin
    ESP32 and the Orange Pi Zero 3, whose makers publish none: measure your board
    and set its hole spacing in the Posts step.
  - *Storage*: storage box, parts tray, screw sorter, 4 × 4 parts box, 3 × 3
    craft box, AA battery box, weekly pill box, business card box, dice box,
    guitar pick box, small screw-top tin, money box.
  - *Around the house*: desk organiser, remote control holder, charging box, tea
    bag box, plant pot with drainage holes, pencil cup, toothbrush cup, soap
    dish, key tray, jar with a screw-on lid, pencil box.
- **Box** (with rounded corners) or **round container**.
- Sizes as **outside size** or **inside space**, with a single switch.
  The other measurement is always shown.
- Wall and bottom thickness.
- **Stronger inside corners**: keep them sharp (90°), or make them rounded or
  angled (45°), where the walls meet the floor and each other, and where
  dividers meet the floor, the walls and each other. That spreads the load where
  printed boxes usually crack, and makes the inside easier to clean.
- **Easy opening** for push-on and snap-on lids: a tab that sticks out of the lid
  so you can push it up with your thumb, and/or a finger notch in the top of a
  wall, on the side you choose (front, back, left or right). Both work without prying at the lid, so nothing
  breaks.
- **Compartments**: split a box into compartments (for example 3 × 2), full
  height or lower. They're the same size unless you tick **Set each width** or
  **Set each depth** and type the sizes: the last compartment gets the rest of
  the room, so short and long screws can each have a compartment that fits. With a lid, the dividers are notched
  automatically so the lid still fits. **New ▸ Shallow tray with compartments**
  starts a ready-made organiser tray.
- **Round and rectangular holes** on any wall, the bottom or the lid. Rectangles
  are for USB ports, switches and small displays, with common sizes built in.
  Their corners can be rounded (cracks start in sharp corners), and a hole in a
  wall can get a **thicker frame on the inside**, so a plug pushed in at an angle
  doesn't break a thin wall. The frame's sides slope at 45°, so it prints
  without support, and the app checks that boards and the lid keep clear of it.
- **Air vents**: set the vent's size, slot width and gap, and the app fits as
  many evenly spaced slots as possible. It warns if the strips between slots
  are thin enough to break. Double-click a wall
  in the 3D view to put a hole there, or use **Add hole**. **Drag a hole** to
  move it: it slides along its own wall, snaps to the centre lines and lines up
  with other holes, and always keeps a safe distance from the edges. Common
  sizes are built in (M3/M4 screws, cables).
- **Cable notches**: a notch down from the top of a wall, round at the bottom, so a
  cable can come out with the lid on. A push-on or snap-on lid gets a matching notch
  in its lip; screwed-down lids and boxes without a lid work too. Common cable sizes
  are built in. A notch can also go in a **divider**, so a cable runs from one
  compartment to the next: a circuit board in one and its power supply in another,
  or a light kept apart from a camera.
- **Fix it in place** (Shape step): **screw tabs** at the bottom to screw it down,
  and/or **keyhole slots** in the back to hang it on two screws in a wall. Pick the
  screw size; the keyholes go as far apart as fits, or as far apart as the screws
  already in your wall. The checks tell you how far apart to put the screws.
- **Screw posts for circuit boards, cameras and fans**: pick the kind, then what you have,
  and all its posts appear in the right pattern, **in the box, under the lid or on top of
  the lid**:
  - *Circuit boards*: Raspberry Pi Zero / Zero 2 W, 3 / 4 / 5, 3 A+, Pico / Pico 2,
    Arduino Uno R3 / R4, Mega 2560 / Giga R1, Nano, ESP32-S3-DevKitC-1.
  - *Cameras*: Raspberry Pi Camera Module 1, 2 and 3, AI Camera, HQ Camera and Global
    Shutter Camera; Adafruit's OV5640 camera, PiCowbell Camera, MEMENTO, and MLX90640 and
    AMG8833 thermal cameras. Their posts are tall enough for the cable socket and other
    parts on the back (change it under "Parts underneath").
  - *Fans*: 17, 25, 30, 40, 50, 60, 80, 92 and 120 mm, or another size with your own hole
    distance. A fan gets a round opening to blow through, in the floor or the lid.
  - *Single posts*, or your own board with 1, 2 or 4 holes.

  Posts on the lid are printed with it, and the checks make sure that a board under the
  lid clears the lid's lip, the corner columns, and whatever is on the floor below.
  A lid with posts on top is exported the right way up; that prints best with a flat lid
  (screwed down, magnets or sliding), as other lids then need supports. A board with no screw holes (the ESP32-S3-DevKitC-1)
  rests on supports instead, with a guide at each corner that stops it sliding. Choose the screw size (M1 to M4) and how tall the
  posts are; the screw cuts its own thread into the post, or tick **Heat-set
  inserts** for brass threads you melt in with a soldering iron (M2 to M4; the
  posts get a little wider). Drag the board's green
  outline to move all its posts together, or turn it in 90° steps. The app checks
  that the board fits, doesn't touch the walls or the lid, and doesn't stick out.
  Boards can be **stacked**: one may overlap another if its posts are tall enough
  to leave room for the lower board's parts (set under "Parts on top").
- A **push-on lid** with a lip and a Tight / Normal / Loose fit (or a custom
  gap). It resizes itself with the box.
- Or a **snap-on lid**: like the push-on lid, but small ridges on its lip click
  into grooves inside the walls.
- Or a **weather lid** for damp or outdoor places: wider than the box, it reaches down the
  outside of the walls and clicks on there, with a lip down the inside too. The gap points
  down instead of up or sideways, so rain and splashes run off past it. (It keeps splashes
  out; it isn't watertight.)
- Or a **sliding lid** (boxes): a flat panel that slides in along grooves in the
  walls, from the side you choose (front, back, left or right), so the box gets
  no taller.
- Or a **threaded lid** (round containers): screws on like a jar. The top of the
  container becomes a neck with a thread that prints without supports.
- Or a **screwed-down lid**: a flat lid held by a screw in each corner (M2 to M4).
  The box gets a column in each corner for the screws to cut their own thread
  into (or for heat-set inserts), and the app tells you how many screws you need
  and how long they can be.
- Or a **lid held by magnets**: a flat lid that closes with a click, held by small
  round magnets (5 × 2 to 12 × 3 mm) glued into pockets in a column in each corner
  of the box and in the lid. The app makes the lid thick enough to cover them and
  tells you how to put them in so every pair pulls together. It can have a tab or
  a finger notch to lift it.
- **Text**: names and labels on any wall, the bottom or the lid, **raised** (it
  stands out), **engraved** (cut in) or **cut through** (a hole in the shape of
  the letters, like a stencil: letters such as O and A keep their middle with thin
  bridges), in the size you choose. Text on a round
  container wraps around it. Letters from all European languages work (æ, ø, å,
  ä, ö, ü, é, ł, ž …). Drag text in the 3D view to move it. The app warns about
  text that's too small to print clearly, raised text on the lid or the bottom
  (it would need supports; one click engraves it instead) and engraving so deep
  it weakens the wall.
- **Checks in plain language**, for example a hole running off the edge of a
  wall, a hole hidden behind the lid's lip, holes that overlap, walls that are
  too thin, or a lid that won't fit. Many come with a one-click **Fix** that
  you can undo.
- **Your printer and filament** (in the Export step, remembered for all your
  designs): pick your printer (Prusa, Bambu Lab, Creality, Anycubic, Elegoo,
  Sovol …) or type its build size, plus the nozzle, the filament and what a spool
  costs. The app then checks that every part fits on the plate (and whether box
  and lid fit at the same time), and that walls and dividers are a whole number
  of lines for your nozzle, with a one-click fix.
- **Plastic estimate**: about how many grams each part takes and what it costs.
- **Fit test print**: before printing the whole thing, print just the parts that
  have to fit: the top of the box with the edge of the lid, and the walls with
  the openings (with the screw posts on an open floor, so you can screw the
  board on and try the plugs). It takes a fraction of the plastic and time.
- **Measurements in the 3D view** (the **Sizes** button, Ctrl+M): the outside
  size, the height with the lid on, and how far the selected hole is from the
  edges of its wall (or from the left and the front, on the bottom and the lid).
  The size lines move to the sides facing you as you turn the view.
- **Undo / redo** for every change.
- **Save and reopen** editable projects (`.3dn00b` files, plain JSON). The arrow
  next to **Open** lists your recent designs.
- **Automatic backup**: while a design has unsaved changes, a copy is kept every
  few seconds. If 3Dn00b or the computer stops unexpectedly, the next start
  offers to bring your design back.
- **Export for printing** as **STL** (one file per part) or **3MF** (all parts in
  one file, laid out side by side, with the size in millimetres). Parts are flat
  side down and ready for your slicer (the lid comes out upside down, which is how
  it prints best). Every exported part is guaranteed to be watertight.
- **Open in my slicer**: when PrusaSlicer, OrcaSlicer, Bambu Studio, UltiMaker Cura,
  SuperSlicer or Creality Print is installed (as a package, Flatpak, Snap or
  AppImage), the message after exporting has a button that opens the files in it.
  Choose which one under Export; the choice is remembered.

## Install

Download the file for your system from the
[Releases page](https://github.com/githak/3Dn00b/releases). Each one carries the
libraries 3Dn00b needs; nothing is downloaded while installing.

### Debian, Ubuntu, Linux Mint (PC): the .deb

```bash
sudo apt install ./3dn00b_0.34.0-1_amd64.deb
```

3Dn00b appears in your applications menu, `.3dn00b` project files open in it, and
the examples are in `/usr/share/3dn00b/examples/`. apt adds the few system libraries
it needs. To remove it: `sudo apt remove 3dn00b`.

### Raspberry Pi 4 and 5, other ARM computers: the arm64 .deb

```bash
sudo apt install ./3dn00b_0.34.0-1_arm64.deb
```

For Raspberry Pi OS Trixie (the current one, since late 2025), Debian 13 and Ubuntu
24.04 or newer. The older Raspberry Pi OS Bookworm is too old for the Qt libraries
3Dn00b uses on ARM; use a newer Raspberry Pi OS. A Raspberry Pi 4 or 5 is fast
enough; the 3D view uses the Pi's graphics chip.

### Fedora (and other RPM systems): the .rpm

```bash
sudo dnf install ./3dn00b-0.34.0-1.x86_64.rpm
```

For Fedora 40 or newer and openSUSE Tumbleweed (use `sudo zypper install` there).

### Any other Linux: the AppImage

One file that runs without installing, on most Linux systems from the last few years
(glibc 2.34 or newer: Ubuntu 22.04, Debian 12, Fedora 35, Linux Mint 21, openSUSE Leap
16, Arch, Manjaro…). It brings its own Python too.

```bash
chmod +x 3Dn00b-0.34.0-x86_64.AppImage
./3Dn00b-0.34.0-x86_64.AppImage
```

Or right-click it in your file manager, allow it to run as a program, and
double-click it. (Some systems need `libfuse2` for AppImages; without it, run it with
`--appimage-extract-and-run`.)

| Package | Works on | Tested automatically |
| --- | --- | --- |
| .deb (amd64) | Debian 12 and 13, Ubuntu 22.04 to 26.10, Mint 21 and 22, Pop!_OS, Zorin | Debian 12 and 13, Ubuntu 22.04, 24.04 and 26.04 |
| .deb (arm64) | Raspberry Pi OS Trixie, Debian 13, Ubuntu 24.04 and newer | Debian 13, Ubuntu 24.04 and 26.04 (ARM, emulated) |
| .rpm | Fedora 40 and newer, openSUSE Tumbleweed | Fedora 42 and 43 |
| AppImage | most Linux systems with glibc 2.34 or newer | Debian 12 and 13, Ubuntu 22.04, 24.04 and 26.04, Fedora 42 and 43, each with only desktop basics (no Python) |

Each test installs the package (or runs the AppImage) on a clean system, starts 3Dn00b
on a virtual screen, builds and exports a design, and removes it again.

The .deb and .rpm contain their own copies of the libraries the distributions don't
provide, for each Python version they use (3.10 to 3.14); a future Linux release with
a newer Python needs a new package version. The AppImage has its own Python.

To build them yourself (they download the libraries from PyPI):

| Command | Writes |
| --- | --- |
| `python3 packaging/build_deb.py` | `dist/3dn00b_<version>-1_amd64.deb` |
| `python3 packaging/build_deb.py --arch arm64` | `dist/3dn00b_<version>-1_arm64.deb` |
| `python3 packaging/build_rpm.py` | `dist/3dn00b-<version>-1.x86_64.rpm` (needs `rpmbuild`) |
| `python3 packaging/build_appimage.py` | `dist/3Dn00b-<version>-x86_64.AppImage` (needs Docker) |

`packaging/test_deb.sh`, `test_rpm.sh` and `test_appimage.sh` install or run them in
clean containers (Docker) and run a smoke test; testing the arm64 package on a PC
needs `qemu-user-static`.

## Run from source (any Linux)

You need Python 3.10 or newer and a working OpenGL driver (any normal
desktop, including integrated graphics).

First install the system packages Qt needs to open a window:

```bash
sudo apt install python3-venv libxcb-cursor0     # Debian / Ubuntu / Mint
sudo dnf install xcb-util-cursor                 # Fedora
sudo pacman -S xcb-util-cursor                   # Arch / Manjaro
```

Then:

```bash
git clone https://github.com/githak/3Dn00b.git
cd 3Dn00b
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/3dn00b                      # or: .venv/bin/3dn00b examples/screw-box.3dn00b
```

To get a menu entry, copy `data/3dn00b.desktop` to `~/.local/share/applications/`
and make sure `3dn00b` is on your `PATH` (for example by symlinking
`.venv/bin/3dn00b` into `~/.local/bin/`).

### Updating

After `git pull`, run `.venv/bin/pip install -e .` again so the right library
versions are installed. (For example, PySide6 6.12.0 has a bug that crashes the
app on Python 3.11, and 3Dn00b now avoids that version.)

## How to use it

The first time you start 3Dn00b, a **welcome tour** explains what it is (and
isn't) and shows each part of the window on a highlighted screenshot. It takes
about a minute. Open it again any time from the **?** button at the top right, or
press F1; tick *Show this welcome when 3Dn00b starts* if you'd like it every time.

The window has three parts: the **steps** down the left side, the settings for
the step you're on, and the 3D preview. Work through the steps from top to
bottom (or jump with Ctrl+1 to Ctrl+6):

1. **Shape**: choose Box or Round container, or start from a template, then type
   the sizes and, for a box, choose how many compartments you want.
2. **Holes**: click **Round**, **Rectangle** or **Air vent** (or double-click a
   wall in the 3D view), then pick where it goes, how big it is and where on
   that surface it sits. Positions
   are measured from the middle of the surface, so `0` means centred.
3. **Posts** (optional): add screw posts for a circuit board, a camera or a fan.
4. **Lid**: switch on **Add a lid** and choose its type: push-on, snap-on, weather,
   sliding, screwed down, held by magnets or threaded.
5. **Text** (optional): click **Add text**, type it and choose where it goes,
   raised or engraved, and how big.
6. **Export**: read the checks, fix anything marked in red, pick the file type
   and click **Export for printing**, then **Open in** your slicer. To try the fit
   first, export a **fit test**.
   Set **your printer and filament** once to check the size and see how much
   plastic it takes.

The coloured status in the bottom right corner always says whether the design is
ready to print; click it to see the checks. The Export step's icon turns amber
for warnings and red for problems.

In the 3D view: drag a hole, a board or text to move it, drag anywhere else to turn the view,
scroll or right-drag to zoom, middle-drag to pan, and double-click a wall to
add a hole. Each drag is one step for Undo. The buttons in its top right corner
show it from the front, the top or the side (Ctrl+0 for the normal view), hide or
show the lid (Ctrl+L), turn on **See-through** (Ctrl+T): the walls and the lid
become transparent and the outlines of holes and boards show on top, so you can
check where everything sits against the walls, and show or hide the **Sizes**
(Ctrl+M). With **Top** you look straight down into the box.

Your own templates and the automatic backups are kept in `~/.local/share/3dn00b/`.
Templates there are ordinary project files, so you can copy them to another computer.

## Examples

The `examples/` folder has a Raspberry Pi box, a Pi Zero box with a screwed-down lid, a screw box with a snap-on lid, a pencil box with a sliding lid, a spice jar with a threaded lid, a screw tray with six compartments,
a pencil cup and a small sensor enclosure with a USB-C opening and an air vent
in the lid.

## Development

```bash
.venv/bin/pip install -e ".[test]"
.venv/bin/python -m pytest              # core tests
xvfb-run -a .venv/bin/python -m pytest  # also runs the GUI tests without a screen
```

If PrusaSlicer is installed (`sudo apt install prusa-slicer`), the tests also
slice every example to G-code to make sure the exported files work in a real
slicer.

The code is split so each part can be tested on its own:

| Module | Job |
| --- | --- |
| `threedn00b/model.py` | The editable design: shape, sizes, holes, lid, and the rules for where holes can go |
| `threedn00b/geometry.py` | Turns the design into solid parts (via [Manifold](https://github.com/elalish/manifold)) |
| `threedn00b/validation.py` | Plain-language checks and suggested fixes |
| `threedn00b/project_io.py` | Project files (versioned JSON), STL and 3MF export |
| `threedn00b/printers.py` | Printer build sizes, nozzles, filament densities |
| `threedn00b/text.py` | Reads letter shapes from the bundled font (DejaVu Sans Bold) for text |
| `threedn00b/picking.py` | Works out which wall or hole is under the mouse, and where a dragged hole goes |
| `threedn00b/measure.py` | The measurements shown in the 3D view |
| `threedn00b/userdata.py` | Your own templates (and where backups go) |
| `threedn00b/slicers.py` | Finds the slicers installed on the computer and opens files in them |
| `threedn00b/gui/` | The Qt (PySide6) window and the 3D preview (pyqtgraph) |

See [docs/PRODUCT.md](docs/PRODUCT.md) for the product scope, the decisions
behind it and what is planned next.

## License

GPL-3.0. See [LICENSE](LICENSE).

The text uses a cut-down copy of DejaVu Sans Bold, under its own free licence:
see [threedn00b/fonts/LICENSE](threedn00b/fonts/LICENSE).
