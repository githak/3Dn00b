import math
from pathlib import Path

import numpy as np
import pytest

from threedn00b import geometry, project_io, validation
from threedn00b.model import (BACK, BOTTOM, BOX, CYLINDER, FRONT, INSIDE, LEFT, LID,
                              OUTSIDE, RIGHT, SIDE, Hole, Project, clamp_hole,
                              default_project, hole_edge_clearance, wall_limits)


def box_with_lid(**kw):
    p = default_project(BOX)
    p.lid.enabled = True
    for k, v in kw.items():
        setattr(p, k, v)
    return p


def levels(issues):
    return [i.level for i in issues]


def messages(issues):
    return " | ".join(i.message for i in issues)


# ---- model ---------------------------------------------------------------

def test_inside_mode_adds_walls():
    p = Project(width=50, depth=40, height=30, wall=2, bottom=3, size_mode=INSIDE)
    assert (p.outer_width, p.outer_depth, p.outer_height) == (54, 44, 33)
    assert (p.inner_width, p.inner_depth, p.inner_height) == (50, 40, 30)


def test_switching_size_mode_keeps_object_unchanged():
    p = Project(width=80, depth=60, height=40, wall=2, bottom=2)
    p.set_size_mode(INSIDE)
    assert (p.width, p.depth, p.height) == (76, 56, 38)
    assert (p.outer_width, p.outer_depth, p.outer_height) == (80, 60, 40)
    p.set_size_mode(OUTSIDE)
    assert (p.width, p.depth, p.height) == (80, 60, 40)


def test_switching_shape_moves_wall_holes():
    p = default_project(BOX)
    p.holes = [Hole(RIGHT, 6, 5, 1), Hole(BOTTOM, 4, 3, 3)]
    p.set_shape(CYLINDER)
    assert p.holes[0].surface == SIDE
    assert p.holes[0].u == pytest.approx(90 + math.degrees(5 / 30), abs=0.1)
    assert p.holes[1].surface == BOTTOM
    p.set_shape(BOX)
    assert p.holes[0].surface == RIGHT


def test_wall_limits_respect_lid_lip():
    p = default_project(BOX)
    no_lid = wall_limits(p, FRONT, 8)
    p.lid.enabled = True
    with_lid = wall_limits(p, FRONT, 8)
    assert with_lid[3] == pytest.approx(no_lid[3] - p.lid.lip_height)


def test_huge_hole_does_not_fit():
    p = default_project(BOX)
    assert wall_limits(p, FRONT, 60) is None


def test_clamp_brings_hole_back_onto_surface():
    p = default_project(BOX)
    h = Hole(BOTTOM, 10, 100, 100)
    u, v = clamp_hole(p, h)
    h.u, h.v = u, v
    assert hole_edge_clearance(p, h) >= 2 - 1e-3   # comfortable margin = wall


# ---- geometry ------------------------------------------------------------

def _edges_shared_twice(solid):
    _, tris = geometry.mesh_arrays(solid)
    edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    edges.sort(axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    return np.all(counts == 2)


@pytest.mark.parametrize("shape", [BOX, CYLINDER])
def test_parts_are_watertight_single_solids(shape):
    p = default_project(shape)
    p.lid.enabled = True
    wall = FRONT if shape == BOX else SIDE
    p.holes = [Hole(wall, 8, 0, 0), Hole(BOTTOM, 5, 5, 5), Hole(LID, 6, 0, 0)]
    parts = geometry.build_parts(p)
    for solid in (parts.body, parts.lid):
        assert geometry.is_valid_solid(solid)
        assert geometry.piece_count(solid) == 1
        assert _edges_shared_twice(solid)


def test_plain_box_volume_matches_hand_calculation():
    p = Project(width=50, depth=40, height=30, wall=2, bottom=2, corner_radius=0)
    body = geometry.build_body(p)
    expected = 50 * 40 * 30 - 46 * 36 * 28
    assert body.volume() == pytest.approx(expected, rel=1e-6)


def test_hole_removes_expected_material():
    p = Project(corner_radius=0)
    before = geometry.build_body(p).volume()
    p.holes.append(Hole(FRONT, 10, 0, 0))
    after = geometry.build_body(p).volume()
    assert before - after == pytest.approx(math.pi * 25 * p.wall, rel=0.02)


@pytest.mark.parametrize("fit", ["tight", "normal", "loose"])
def test_lid_does_not_collide_with_body(fit):
    p = box_with_lid()
    p.lid.fit = fit
    parts = geometry.build_parts(p)
    assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6


def test_lid_lip_gap_matches_fit():
    p = Project(width=50, depth=40, wall=2, corner_radius=0)
    p.lid.enabled = True
    lid = geometry.build_lid(p)
    lo = lid.bounding_box()
    # The lip is below the top of the body; its width = inner - 2 * gap.
    lip = lid.trim_by_plane([0, 0, -1], -(p.outer_height - 0.5))
    bb = lip.bounding_box()
    assert bb[3] - bb[0] == pytest.approx(p.inner_width - 2 * p.lid.gap, abs=1e-6)
    assert lo[5] == pytest.approx(p.outer_height + p.lid.thickness)


def test_printable_parts_sit_on_the_plate():
    p = box_with_lid()
    for solid in geometry.build_parts(p).printable().values():
        assert solid.bounding_box()[2] == pytest.approx(0.0, abs=1e-9)


# ---- validation ----------------------------------------------------------

def test_default_box_has_no_problems():
    issues = validation.check(box_with_lid(holes=[Hole(FRONT, 8, 0, -5)]))
    assert not validation.has_errors(issues), messages(issues)
    assert "warning" not in levels(issues), messages(issues)


def test_walls_too_thick_is_an_error():
    issues = validation.check(Project(width=12, depth=12, wall=6, corner_radius=0))
    assert validation.has_errors(issues)


def test_thin_walls_warn():
    issues = validation.check(Project(wall=0.8))
    assert any("thin" in i.message for i in issues)


def test_hole_off_the_edge_is_error_with_fix():
    p = default_project(BOX)
    p.holes = [Hole(FRONT, 8, 39, 0)]
    issues = [i for i in validation.check(p) if i.hole_id]
    assert issues[0].level == "error"
    assert issues[0].fix is not None
    p.holes[0].u, p.holes[0].v = issues[0].fix
    assert not validation.has_errors(validation.check(p))


def test_hole_behind_lid_lip_is_detected():
    p = box_with_lid()
    p.holes = [Hole(FRONT, 6, 0, 16)]
    issues = validation.check(p)
    assert any("lip" in i.message and i.level == "error" for i in issues)


def test_overlapping_holes_warn():
    p = default_project(BOX)
    p.holes = [Hole(FRONT, 8, 0, 0), Hole(FRONT, 8, 5, 0)]
    assert any("overlap" in i.message for i in validation.check(p))


def test_close_holes_on_round_wall_use_arc_distance():
    p = default_project(CYLINDER)
    p.holes = [Hole(SIDE, 8, 179, 0), Hole(SIDE, 8, -179, 0)]
    assert any("overlap" in i.message for i in validation.check(p))


def test_lid_hole_without_lid_is_error():
    p = default_project(BOX)
    p.holes = [Hole(LID, 5, 0, 0)]
    assert validation.has_errors(validation.check(p))


def test_lip_deeper_than_box_is_error():
    p = box_with_lid(height=10)
    p.lid.lip_height = 20
    assert validation.has_errors(validation.check(p))


def test_cut_into_pieces_is_detected():
    p = Project(width=30, depth=30, height=12, corner_radius=0)
    p.holes = [Hole(FRONT, 30, 0, 0), Hole(BACK, 30, 0, 0),
               Hole(LEFT, 30, 0, 0), Hole(RIGHT, 30, 0, 0)]
    # These holes are far too big for their walls, so they are rejected early.
    assert validation.has_errors(validation.check(p))


# ---- persistence and export ----------------------------------------------

def test_project_round_trip(tmp_path):
    p = box_with_lid(name="Screws", size_mode=INSIDE)
    p.lid.fit = "custom"
    p.lid.custom_gap = 0.3
    p.holes = [Hole(FRONT, 7.5, 3, -2), Hole(LID, 5, 0, 0)]
    path = tmp_path / "screws.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p


def test_newer_file_version_is_rejected(tmp_path):
    data = project_io.to_dict(default_project())
    data["version"] = 99
    with pytest.raises(project_io.ProjectFileError, match="newer"):
        project_io.from_dict(data)


def test_damaged_file_is_rejected(tmp_path):
    data = project_io.to_dict(default_project())
    data["project"]["width"] = "wide"
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)
    path = tmp_path / "bad.3dn00b"
    path.write_text("{not json")
    with pytest.raises(project_io.ProjectFileError):
        project_io.load_project(path)


def test_stl_export_writes_each_part(tmp_path):
    p = box_with_lid(name="Tool box!")
    p.holes = [Hole(FRONT, 8, 0, 0)]
    files = project_io.export_stl_files(p, tmp_path)
    assert [f.name for f in files] == ["tool-box-body.stl", "tool-box-lid.stl"]
    tris = project_io.read_stl(files[0])
    assert len(tris) > 12
    assert tris[..., 2].min() == pytest.approx(0, abs=1e-5)
    assert tris[..., 0].max() - tris[..., 0].min() == pytest.approx(p.outer_width, abs=1e-3)


def test_shape_switch_keeps_sideways_offset():
    p = default_project(BOX)
    p.holes = [Hole(FRONT, 6, 10, 0)]
    p.set_shape(CYLINDER)
    assert p.holes[0].u == pytest.approx(math.degrees(10 / 30), abs=0.1)
    p.set_shape(BOX)
    assert p.holes[0].surface == FRONT
    assert p.holes[0].u == pytest.approx(10, abs=0.1)


# ---- picking -------------------------------------------------------------

from threedn00b import picking  # noqa: E402


def test_pick_box_walls_from_outside_and_inside():
    p = default_project(BOX)   # 80 x 60 x 40
    assert picking.surface_at(p, (5, -30, 25), (0, -1, 0), "body") == (FRONT, 5, 5)
    # Inside face of the front wall, seen from above.
    assert picking.surface_at(p, (5, -28, 25), (0, 1, 0), "body")[0] == FRONT
    assert picking.surface_at(p, (40, 7, 20), (1, 0, 0), "body") == (RIGHT, 7, 0)
    assert picking.surface_at(p, (-40, 7, 20), (-1, 0, 0), "body") == (LEFT, -7, 0)
    assert picking.surface_at(p, (3, 4, 2), (0, 0, 1), "body") == (BOTTOM, 3, 4)
    assert picking.surface_at(p, (0, -29, 40), (0, 0, 1), "body") is None   # rim


def test_pick_round_wall_angle():
    p = default_project(CYLINDER)
    surface, u, v = picking.surface_at(p, (30, 0, 50), (1, 0, 0), "body")
    assert surface == SIDE and u == pytest.approx(90)


def test_find_and_snap():
    p = default_project(BOX)
    p.holes = [Hole(FRONT, 8, 10, 0)]
    assert picking.find_hole(p, FRONT, 12, 1) is p.holes[0]
    assert picking.find_hole(p, FRONT, 30, 0) is None
    assert picking.snap(FRONT, 2.4, -1.0) == (0.0, 0.0)
    assert picking.snap(SIDE, 87, 10) == (90.0, 10)


@pytest.mark.parametrize("path", sorted((__import__("pathlib").Path(__file__).parent.parent
                                         / "examples").glob("*.3dn00b")))
def test_examples_open_without_problems(path):
    p = project_io.load_project(path)
    assert not validation.has_errors(validation.check(p))


def test_missing_xcb_cursor_gives_friendly_message(monkeypatch):
    from threedn00b import app
    monkeypatch.setattr(app.sys, "platform", "linux")
    monkeypatch.setattr(app.ctypes.util, "find_library", lambda name: None)

    def cannot_load(name, *args, **kwargs):
        raise OSError(name)
    monkeypatch.setattr(app.ctypes, "CDLL", cannot_load)
    env = {}
    monkeypatch.setattr(app.os, "environ", env)   # keep the real environment untouched
    assert "sudo apt install libxcb-cursor0" in app.check_display_libraries()
    # On Wayland the app switches to Qt's Wayland backend instead.
    env["WAYLAND_DISPLAY"] = "wayland-0"
    assert app.check_display_libraries() is None
    assert env["QT_QPA_PLATFORM"] == "wayland"
    del env["QT_QPA_PLATFORM"]
    # With the library present nothing changes.
    monkeypatch.setattr(app.ctypes.util, "find_library", lambda name: "libxcb-cursor.so.0")
    assert app.check_display_libraries() is None


def test_library_that_comes_with_the_app_counts(monkeypatch):
    """An AppImage brings libxcb-cursor along (found through LD_LIBRARY_PATH, which
    find_library ignores): loading it works, so there's no complaint."""
    from threedn00b import app
    monkeypatch.setattr(app.sys, "platform", "linux")
    monkeypatch.setattr(app.os, "environ", {})
    monkeypatch.setattr(app.ctypes.util, "find_library", lambda name: None)
    loaded = []
    monkeypatch.setattr(app.ctypes, "CDLL", lambda name, *a, **k: loaded.append(name))
    assert app.check_display_libraries() is None
    assert loaded == ["libxcb-cursor.so.0"]


# ---- dragging ------------------------------------------------------------

def test_ray_meets_front_wall():
    p = default_project(BOX)   # front wall at y = -30, height 40
    t, u, v, exact = picking.surface_hit(p, FRONT, (5, -100, 25), (0, 1, 0))
    assert exact and t == pytest.approx(70) and (u, v) == pytest.approx((5, 5))
    assert picking.surface_hit(p, FRONT, (5, -100, 25), (0, -1, 0)) is None   # behind


def test_ray_meets_round_wall_and_handles_misses():
    p = default_project(CYLINDER)   # radius 30
    t, u, v, exact = picking.surface_hit(p, SIDE, (100, 0, 40), (-1, 0, 0))
    assert exact and t == pytest.approx(70) and u == pytest.approx(90)
    *_, exact = picking.surface_hit(p, SIDE, (100, 50, 40), (-1, 0, 0))
    assert not exact      # missed, but still gives a usable position for dragging


def test_hole_under_ray_ignores_hidden_holes():
    p = default_project(BOX)
    front, back = Hole(FRONT, 8, 0, 0), Hole(BACK, 8, 0, 0)
    p.holes = [back, front]
    origin, direction = (0, -100, 20), (0, 1, 0)
    assert picking.hole_under_ray(p, origin, direction, mesh_distance=None) is front
    p.holes = [back]
    # The ray hits the front wall 70 mm away; the back hole is hidden behind it.
    assert picking.hole_under_ray(p, origin, direction, mesh_distance=70.0) is None
    assert picking.hole_under_ray(p, (30, -100, 20), direction, None) is None   # off to the side


def test_drag_snaps_to_centre_and_other_holes():
    p = default_project(BOX)
    a, b = Hole(FRONT, 6, -20, 5), Hole(FRONT, 6, 10, 0)
    p.holes = [a, b]
    u, v, note = picking.snap_drag(p, b, 1.5, 4.0)
    assert (u, v) == (0.0, 5.0) and "centre" in note and "Hole 1" in note
    assert picking.snap_drag(p, b, 12.0, -10.0)[:2] == (12.0, -10.0)
    side = default_project(CYLINDER)
    h = Hole(SIDE, 6, 0, 0)
    side.holes = [h]
    assert abs(picking.snap_drag(side, h, 178.0, 20.0)[0]) == 180.0   # straight at the back


def test_broken_pyside_version_is_reported(monkeypatch):
    import PySide6
    from threedn00b import app
    monkeypatch.setattr(app.sys, "version_info", (3, 11, 9))
    monkeypatch.setattr(PySide6, "__version__", "6.12.0")
    assert "pip install -e ." in app.check_pyside_version()
    monkeypatch.setattr(PySide6, "__version__", "6.11.2")
    assert app.check_pyside_version() is None
    monkeypatch.setattr(app.sys, "version_info", (3, 13, 0))
    monkeypatch.setattr(PySide6, "__version__", "6.12.0")
    assert app.check_pyside_version() is None


# ---- rectangular holes -----------------------------------------------------

from threedn00b.model import RECT, opening_gap, surface_frame  # noqa: E402


def _wall_is_open(solid, project, surface, u, v):
    """Shoot a ray straight at the surface at (u, v); True if it passes through that wall."""
    c, n, right, up = surface_frame(project, surface)
    p = np.array(c) + np.array(right) * u + np.array(up) * v
    hits = solid.ray_cast(list(p + np.array(n) * 5), list(p - np.array(n) * 0.5))
    return not hits


@pytest.mark.parametrize("surface", [FRONT, BACK, LEFT, RIGHT, BOTTOM, LID])
def test_rectangle_is_oriented_along_its_surface(surface):
    p = box_with_lid(corner_radius=0)
    hole = Hole(surface, kind=RECT, width=20, height=6, u=4, v=-2)
    p.holes = [hole]
    parts = geometry.build_parts(p)
    solid = parts.lid if surface == LID else parts.body
    assert _wall_is_open(solid, p, surface, 4 + 9, -2)        # near the end of the long side
    assert _wall_is_open(solid, p, surface, 4 - 9, -2 + 2.5)
    assert not _wall_is_open(solid, p, surface, 4, -2 + 4)    # just past the short side
    assert not _wall_is_open(solid, p, surface, 4 + 11, -2)   # just past the long side
    assert geometry.piece_count(solid) == 1 and _edges_shared_twice(solid)


def test_rectangle_on_round_wall():
    p = default_project(CYLINDER)
    p.holes = [Hole(SIDE, kind=RECT, width=12, height=5, u=90, v=0)]
    body = geometry.build_body(p)
    assert body.ray_cast([60, 0, 40], [-60, 0, 40])[0].position[0] < 0   # passes into the far wall
    assert body.ray_cast([60, 0, 44], [-60, 0, 44])[0].position[0] > 0   # above the slot: solid
    assert not validation.has_errors(validation.check(p))


def test_rectangle_limits_and_clamp():
    p = default_project(BOX)    # inner 76 wide, 38 tall walls
    hole = Hole(FRONT, kind=RECT, width=30, height=10, u=40, v=0)
    p.holes = [hole]
    issues = validation.check(p)
    assert validation.has_errors(issues)
    fix = next(i.fix for i in issues if i.fix)
    hole.u, hole.v = fix
    assert not validation.has_errors(validation.check(p))
    assert hole.u + 15 <= 76 / 2 - 2 + 1e-6      # keeps the comfortable margin
    p.holes = [Hole(FRONT, kind=RECT, width=80, height=5)]
    assert any("too big" in i.message for i in validation.check(p))


def test_rectangle_in_rounded_corner_of_bottom_is_detected():
    p = Project(corner_radius=20)                 # inner corner radius 18
    hole = Hole(BOTTOM, kind=RECT, width=10, height=10, u=31, v=21)
    p.holes = [hole]
    assert validation.has_errors(validation.check(p))


def test_gaps_between_mixed_shapes():
    p = default_project(BOX)
    rect = Hole(FRONT, kind=RECT, width=10, height=4, u=0, v=0)
    near = Hole(FRONT, diameter=4, u=9, v=0)        # circle edge 2 mm from the rectangle
    corner = Hole(FRONT, diameter=2, u=8, v=5)     # diagonal from the corner
    other = Hole(FRONT, kind=RECT, width=4, height=4, u=0, v=6)
    assert opening_gap(p, rect, near) == pytest.approx(2.0)
    assert opening_gap(p, rect, corner) == pytest.approx(math.hypot(3, 3) - 1)
    assert opening_gap(p, rect, other) == pytest.approx(2.0)
    assert opening_gap(p, rect, Hole(FRONT, diameter=2, u=1, v=1)) < 0


def test_rectangle_round_trip_and_old_files(tmp_path):
    p = box_with_lid()
    p.holes = [Hole(LEFT, kind=RECT, width=9.5, height=3.6, u=2, v=-4)]
    path = tmp_path / "usb.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    assert data["version"] == project_io.FORMAT_VERSION
    data["version"] = 1                        # files from 0.1/0.2 have no "kind"
    for h in data["project"]["holes"]:
        for key in ("kind", "width", "height"):
            del h[key]
    assert project_io.from_dict(data).holes[0].kind == "round"


# ---- air vents ---------------------------------------------------------------

from threedn00b.model import ALONG_U, VENT  # noqa: E402


def test_vent_fits_as_many_slots_as_possible():
    v = Hole(kind=VENT, width=30, height=15, slot=2, gap=2)
    assert v.slot_count == 8                      # 8 * 2 + 7 * 2 = 30
    v.width = 29.9
    assert v.slot_count == 7
    offsets = [du for du, *_ in Hole(kind=VENT, width=30, height=15).slot_rects()]
    assert offsets[0] == pytest.approx(-offsets[-1])   # centred
    v.slot_direction = ALONG_U
    assert v.slot_count == 4 and v.slot_rects()[0][2:] == (29.9, 2)


@pytest.mark.parametrize("surface", [FRONT, LEFT, BOTTOM, LID])
@pytest.mark.parametrize("direction", ["along_v", "along_u"])
def test_vent_slots_are_cut_where_expected(surface, direction):
    p = box_with_lid(corner_radius=0)
    vent = Hole(surface, kind=VENT, width=20, height=12, slot=2, gap=2, u=3, v=-1,
                slot_direction=direction)
    p.holes = [vent]
    parts = geometry.build_parts(p)
    solid = parts.lid if surface == LID else parts.body
    first, second = vent.slot_rects()[:2]
    # Centre of a slot is open; the strip between two slots is solid.
    assert _wall_is_open(solid, p, surface, 3 + first[0], -1 + first[1])
    between = ((first[0] + second[0]) / 2, (first[1] + second[1]) / 2)
    assert not _wall_is_open(solid, p, surface, 3 + between[0], -1 + between[1])
    assert geometry.piece_count(solid) == 1 and _edges_shared_twice(solid)


def test_vent_on_round_wall_follows_the_curve():
    p = default_project(CYLINDER)
    vent = Hole(SIDE, kind=VENT, width=40, height=20, u=0, v=0)
    p.holes = [vent]
    body = geometry.build_body(p)
    before = geometry.build_body(default_project(CYLINDER)).volume()
    # Every slot cuts all the way through the curved wall.
    assert before - body.volume() == pytest.approx(vent.slot_count * 2 * 20 * p.wall, rel=0.08)
    assert not validation.has_errors(validation.check(p))


def test_vent_checks():
    p = default_project(BOX)
    p.holes = [Hole(FRONT, kind=VENT, width=20, height=10, slot=1.0, gap=1.0)]
    messages_ = messages(validation.check(p))
    assert "may break" in messages_ and "close up" in messages_
    p.holes = [Hole(FRONT, kind=VENT, width=4, height=10, slot=6)]
    assert validation.has_errors(validation.check(p))
    p.holes = [Hole(FRONT, kind=VENT, width=80, height=10)]          # wall is 76 mm inside
    assert any("runs off" in i.message or "too big" in i.message for i in validation.check(p))


def test_vent_overlapping_a_hole_is_reported():
    p = default_project(BOX)
    p.holes = [Hole(FRONT, kind=VENT, width=30, height=15), Hole(FRONT, diameter=6, u=17, v=0)]
    assert any("overlap" in i.message for i in validation.check(p))


def test_vent_round_trip_and_unknown_kinds(tmp_path):
    p = box_with_lid()
    p.holes = [Hole(LID, kind=VENT, width=25, height=10, slot=1.6, gap=2.4,
                    slot_direction="along_u")]
    path = tmp_path / "vent.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    data["project"]["holes"][0]["kind"] = "hexagon"
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)


# ---- dividers --------------------------------------------------------------

from threedn00b.model import (Dividers, TRAY_TEMPLATE, compartment_size,  # noqa: E402
                              divider_positions, divider_top)


def test_compartments_are_evenly_sized():
    p = Project(width=100, depth=60, wall=2, corner_radius=0, dividers=Dividers(across=3, deep=2,
                                                                                 thickness=2))
    w, d = compartment_size(p)
    assert w == pytest.approx((96 - 2 * 2) / 3) and d == pytest.approx((56 - 2) / 2)
    xs, ys = divider_positions(p)
    edges = [-48] + [x for x in xs for x in (x - 1, x + 1)] + [48]
    widths = [b - a for a, b in zip(edges[::2], edges[1::2])]
    assert widths == pytest.approx([w] * 3) and ys == pytest.approx([0])


def test_dividers_add_the_expected_material():
    p = Project(width=100, depth=60, height=30, wall=2, bottom=2, corner_radius=0)
    plain = geometry.build_body(p).volume()
    p.dividers = Dividers(across=2, deep=1, thickness=2)
    body = geometry.build_body(p)
    assert body.volume() - plain == pytest.approx(2 * 56 * 28, rel=1e-6)
    assert geometry.piece_count(body) == 1 and _edges_shared_twice(body)


@pytest.mark.parametrize("fit", ["tight", "normal", "loose"])
@pytest.mark.parametrize("corner", [0.0, 4.0, 15.0])
def test_dividers_leave_room_for_the_lid(fit, corner):
    p = box_with_lid(corner_radius=corner, dividers=Dividers(across=3, deep=3))
    p.lid.fit = fit
    parts = geometry.build_parts(p)
    assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6
    assert geometry.piece_count(parts.body) == 1 and _edges_shared_twice(parts.body)
    assert not validation.has_errors(validation.check(p, parts))


def test_lower_dividers():
    p = default_project(BOX)
    p.dividers = Dividers(across=2, height=10)
    assert divider_top(p) == pytest.approx(p.bottom + 10)
    xs, _ = divider_positions(p)
    body = geometry.build_body(p)
    hits = body.ray_cast([xs[0], 0, 100], [xs[0], 0, 0])
    assert hits[0].position[2] == pytest.approx(p.bottom + 10)


def test_hole_where_divider_meets_wall_or_floor_is_reported():
    p = default_project(BOX)
    p.dividers = Dividers(across=2, deep=2)
    p.holes = [Hole(FRONT, 6, 0, 0), Hole(BOTTOM, 5, 10, 0), Hole(LEFT, 5, 10, 0)]
    blocked = {i.hole_id for i in validation.check(p) if "divider meets" in i.message}
    assert blocked == {p.holes[0].id, p.holes[1].id}
    p.dividers.height = 5                       # low dividers stay below the front hole
    blocked = {i.hole_id for i in validation.check(p) if "divider meets" in i.message}
    assert blocked == {p.holes[1].id}


def test_too_many_compartments_is_an_error():
    p = default_project(BOX)
    p.dividers = Dividers(across=12, thickness=5)
    issues = validation.check(p)
    assert validation.has_errors(issues) and validation.has_errors(validation.check_size(p))
    p.dividers = Dividers(across=6)
    assert any("hard to reach" in i.message for i in validation.check(p))


def test_round_containers_ignore_dividers():
    p = default_project(BOX)
    p.dividers = Dividers(across=3)
    p.set_shape(CYLINDER)
    assert geometry.build_dividers(p) is None
    assert any("only for boxes" in i.message for i in validation.check(p))


def test_tray_template_is_ready_to_print():
    p = default_project(TRAY_TEMPLATE)
    assert p.dividers.across * p.dividers.deep == 6
    issues = validation.check(p)
    assert not validation.has_errors(issues) and "warning" not in levels(issues)


def test_dividers_round_trip_and_type_checks(tmp_path):
    p = box_with_lid(dividers=Dividers(across=4, deep=2, thickness=1.2, height=12))
    path = tmp_path / "organiser.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    data["project"]["dividers"]["across"] = 2.5
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)
    del data["project"]["dividers"]           # files from before dividers existed
    assert project_io.from_dict(data).dividers == Dividers()


# ---- screw posts -------------------------------------------------------------

from threedn00b import mounts  # noqa: E402
from threedn00b.model import Mount  # noqa: E402


def _spacing(m):
    pts = mounts.post_positions(m)
    xs, ys = sorted({round(x, 2) for x, _ in pts}), sorted({round(y, 2) for _, y in pts})
    return round(xs[-1] - xs[0], 2), round(ys[-1] - ys[0], 2)


def test_board_hole_patterns_match_the_datasheets():
    assert _spacing(Mount(board="rpi-ab")) == (58.0, 49.0)
    assert _spacing(Mount(board="rpi-3a")) == (58.0, 49.0)
    assert _spacing(Mount(board="rpi-zero")) == (58.0, 23.0)
    assert _spacing(Mount(board="pico")) == (47.0, 11.4)
    assert _spacing(Mount(board="custom", spacing_x=50, spacing_y=30)) == (50.0, 30.0)
    for key, board in mounts.BOARDS.items():
        m = mounts.new_mount(Project(width=200, depth=200), key)   # with its starting sizes
        size = mounts.board_size(m)
        if size:   # every hole lies inside its board
            assert all(abs(x) < size[0] / 2 and abs(y) < size[1] / 2
                       for x, y in mounts.post_positions(m)), key


def test_turning_keeps_the_pattern():
    m = Mount(board="uno", u=5, v=-3)
    before = mounts.post_positions(m)
    m.rotation = 90
    after = mounts.post_positions(m)
    dist = lambda pts: sorted(round(math.dist(a, b), 6) for a in pts for b in pts)  # noqa: E731
    assert dist(before) == dist(after)
    assert mounts.half_extents(m) == pytest.approx((53.3 / 2, 68.6 / 2))


def test_posts_have_pilot_holes_that_stop_at_the_floor():
    p = Project(width=110, depth=80, height=40)
    m = mounts.new_mount(p, "rpi-ab")
    p.mounts = [m]
    body = geometry.build_body(p)
    assert geometry.piece_count(body) == 1 and _edges_shared_twice(body)
    x, y = mounts.post_positions(m)[0]
    pilot = mounts.SCREWS["M2.5"].pilot / 2
    assert body.ray_cast([x, y, 100], [x, y, -5])[0].position[2] == pytest.approx(p.bottom)
    assert body.ray_cast([x + pilot + 0.2, y, 100], [x + pilot + 0.2, y, -5])[0].position[2] == \
        pytest.approx(p.bottom + m.length)
    assert body.ray_cast([x, y, -5], [x, y, 100])[0].position[2] == pytest.approx(0)  # floor intact
    assert mounts.max_screw_length(m) == 7.0


def test_board_that_does_not_fit_is_an_error():
    p = default_project(BOX)                     # 76 x 56 inside: a Pi 4 (85 x 56) can't fit
    p.mounts = [mounts.new_mount(p, "rpi-ab")]
    assert validation.has_errors(validation.check(p))
    p.width = 110
    p.mounts = [mounts.new_mount(p, "rpi-ab")]
    assert not validation.has_errors(validation.check(p))


def test_board_near_a_wall_gets_a_fix():
    p = Project(width=110, depth=80, height=40)
    m = mounts.new_mount(p, "rpi-ab")
    m.u = 12
    p.mounts = [m]
    issue = next(i for i in validation.check(p) if i.mount_id)
    assert issue.level == "error" and issue.fix
    m.u, m.v = issue.fix
    assert not any(i.mount_id for i in validation.check(p) if i.level != "info")
    m.u += 1.0     # now only 0.5 mm from the wall
    assert any(i.level == "warning" and "touches the wall" in i.message for i in validation.check(p))


def test_board_too_high_or_hitting_the_lid_lip():
    p = Project(width=110, depth=80, height=30)
    p.lid.enabled = True
    m = mounts.new_mount(p, "rpi-zero")
    p.mounts = [m]
    m.length = 30
    assert any("stick out" in i.message for i in validation.check(p))
    m.length = 23                                # board top 26.6: level with the lid's lip
    lim = p.inner_width / 2 - 65 / 2
    m.u = lim - 1.5                              # 1.5 mm from the wall: fine without a lid
    assert any("lip" in i.message for i in validation.check(p))
    p.lid.enabled = False
    assert not any(i.mount_id for i in validation.check(p) if i.level != "info")


def test_posts_and_dividers_holes_and_other_boards():
    p = Project(width=150, depth=100, height=40, dividers=Dividers(across=2))
    pico = mounts.new_mount(p, "single")
    p.mounts = [pico]
    assert any("stands on a divider" in i.message for i in validation.check(p))
    zero = mounts.new_mount(p, "rpi-zero")
    p.mounts = [zero]
    assert any("rest on a divider" in i.message for i in validation.check(p))
    p.dividers.height = 3                        # low dividers stay under the board
    assert not any("divider" in i.message for i in validation.check(p))
    x, y = mounts.post_positions(zero)[0]
    p.holes = [Hole(BOTTOM, 3, x, y)]
    assert any("under a post" in i.message for i in validation.check(p))
    p.holes = []
    p.mounts = [zero, mounts.new_mount(p, "pico")]
    assert any("overlap" in i.message for i in validation.check(p))


def test_screw_warnings_and_custom_board_errors():
    p = Project(width=110, depth=80, height=60)
    single = mounts.new_mount(p, "single")
    single.screw, single.length = "M1", 30
    p.mounts = [single]
    msgs = messages(validation.check(p))
    assert "tiny" in msgs and "tall and thin" in msgs
    p.mounts = [Mount(board="custom", spacing_x=70, board_width=60)]
    assert validation.has_errors(validation.check(p))


def test_posts_in_round_container():
    p = default_project(CYLINDER)               # 56 mm across inside
    p.mounts = [mounts.new_mount(p, "pico")]
    assert not validation.has_errors(validation.check(p))
    p.mounts = [mounts.new_mount(p, "rpi-ab")]
    assert validation.has_errors(validation.check(p))


def test_posts_round_trip_and_bad_values(tmp_path):
    p = Project(width=110, depth=80, height=40)
    m = mounts.new_mount(p, "uno")
    m.rotation, m.length = 270, 8
    p.mounts = [m, Mount(board="custom", spacing_x=40, spacing_y=20, board_width=50, board_depth=30)]
    path = tmp_path / "board.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    for key, bad in (("board", "rpi-99"), ("screw", "M7"), ("rotation", 45)):
        data = project_io.to_dict(p)
        data["project"]["mounts"][0][key] = bad
        with pytest.raises(project_io.ProjectFileError):
            project_io.from_dict(data)


# ---- stacked boards ----------------------------------------------------------

def _stack(lower_board, upper_board, upper_length, turn=90, box=(110, 100, 45)):
    p = Project(width=box[0], depth=box[1], height=box[2])
    lower, upper = mounts.new_mount(p, lower_board), mounts.new_mount(p, upper_board)
    upper.rotation, upper.length = turn, upper_length
    p.mounts = [lower, upper]
    return p, [i for i in validation.check(p) if i.mount_id]


def test_flat_boards_can_cross_when_there_is_room():
    # Pi Zero on 6 mm posts: board top at 7.6 mm above the floor, needs 4 + 1 mm above it.
    _, issues = _stack("rpi-zero", "rpi-zero", 12.6)
    assert issues == []
    _, issues = _stack("rpi-zero", "rpi-zero", 12.0)
    assert issues[0].level == "error" and "0.6 mm taller" in issues[0].hint


def test_same_height_overlap_is_an_error():
    _, issues = _stack("rpi-zero", "rpi-zero", 6.0)
    assert issues[0].level == "error" and "same height" in issues[0].message


def _zero_reaching_over_pi4(length):
    # The Pi Zero's posts stand just behind the Pi 4 (their edges at y 3.25), while
    # its board reaches over the Pi 4's back edge (from y 2.75).
    p = Project(width=110, depth=140, height=60)
    pi4 = Mount(board="rpi-ab", v=-25)                       # spans y -53 .. 3
    zero = Mount(board="rpi-zero", v=17.75, length=length)   # posts at y 6.25 and 29.25
    p.mounts = [pi4, zero]
    return [i for i in validation.check(p) if i.mount_id]


def test_boards_with_tall_sockets_only_get_a_reminder():
    issues = _zero_reaching_over_pi4(30.0)
    assert [i.level for i in issues] == ["warning"]
    assert "USB and network sockets" in issues[0].message
    issues = _zero_reaching_over_pi4(15.0)                 # Pi 4 needs 17 mm above its top
    assert [i.level for i in issues] == ["error"]


def test_posts_may_not_go_through_the_lower_board():
    # Same direction, stacked straight above: the upper posts land on the lower board.
    _, issues = _stack("rpi-zero", "rpi-zero", 20.0, turn=0)
    assert issues[0].level == "error" and "go through" in issues[0].message


def test_parts_height_can_be_changed():
    p, _ = _stack("rpi-zero", "rpi-zero", 12.6)
    p.mounts[0].parts_height = 8.5               # GPIO header soldered on
    assert any("needs 9.5 mm" in i.message for i in validation.check(p))
    data = project_io.to_dict(p)
    del data["project"]["mounts"][0]["parts_height"]     # files from 0.6.0
    assert mounts.parts_height(project_io.from_dict(data).mounts[0]) == 4.0


# ---- screwed-down lid --------------------------------------------------------

from threedn00b.model import SCREWED, lid_column_positions  # noqa: E402


def screwed_box(**kw):
    p = box_with_lid(**kw)
    p.lid.style = SCREWED
    return p


def test_screw_columns_sit_in_the_corners():
    p = screwed_box(corner_radius=0)              # inside 76 x 56, M3 column radius 3.5
    assert sorted(lid_column_positions(p)) == [(-34.5, -24.5), (-34.5, 24.5), (34.5, -24.5), (34.5, 24.5)]
    p = screwed_box(corner_radius=15)             # inside corner radius 13: tangent to the curve
    x, y = lid_column_positions(p)[0]
    arc_centre = (-(38 - 13), -(28 - 13))
    assert math.dist((x, y), arc_centre) == pytest.approx(13 - 3.5)


@pytest.mark.parametrize("shape,corner", [(BOX, 0.0), (BOX, 4.0), (BOX, 20.0), (CYLINDER, 0.0)])
def test_screwed_lid_geometry(shape, corner):
    p = default_project(shape)
    p.corner_radius = corner
    p.lid.enabled, p.lid.style = True, SCREWED
    parts = geometry.build_parts(p)
    body, lid = parts.body, parts.lid
    for solid in (body, lid):
        assert geometry.piece_count(solid) == 1 and _edges_shared_twice(solid)
    assert body.bounding_box() == pytest.approx(geometry.build_body(default_project(shape)).bounding_box())
    assert lid.bounding_box()[2] == pytest.approx(p.outer_height)        # flat: no lip
    assert geometry.overlap_volume(body, lid) < 1e-6
    for x, y in lid_column_positions(p):
        # Pilot hole from the top, 16 mm deep; the lid's hole goes right through.
        assert body.ray_cast([x, y, 200], [x, y, -5])[0].position[2] == pytest.approx(p.outer_height - 16)
        assert not lid.ray_cast([x, y, 200], [x, y, p.outer_height - 0.5])
    assert not validation.has_errors(validation.check(p, parts))


def test_screwed_lid_checks():
    p = screwed_box(width=18, depth=18, corner_radius=0)       # 14 mm inside, columns need 16
    assert any("too small for the lid's screw columns" in i.message for i in validation.check(p))
    p = screwed_box(height=7)                                  # 4 mm for the screws to bite into
    assert any("only have" in i.message for i in validation.check(p))
    p = screwed_box()
    info = next(i for i in validation.check(p) if "screws, up to" in i.message)
    assert "4 M3 screws, up to 17.5 mm" in info.message


def test_wall_hole_near_a_screw_column():
    p = screwed_box(corner_radius=0)
    hole = Hole(FRONT, 6, 33, 0)                  # column covers 31 .. 38 along the front wall
    p.holes = [hole]
    issue = next(i for i in validation.check(p) if i.hole_id)
    assert issue.level == "error" and "screw column" in issue.message
    hole.u, hole.v = issue.fix
    assert not validation.has_errors(validation.check(p))
    hole.v = 14                     # high up is fine: a screwed lid has no lip
    assert not validation.has_errors(validation.check(p))
    hole.v = 18                     # off the top edge: not blamed on the column
    issue = next(i for i in validation.check(p) if i.hole_id)
    assert "runs off the edge" in issue.message


def test_round_wall_hole_between_columns():
    p = default_project(CYLINDER)
    p.lid.enabled, p.lid.style = True, SCREWED
    p.holes = [Hole(SIDE, 6, 45, 0)]
    assert any("screw columns" in i.message for i in validation.check(p))
    p.holes = [Hole(SIDE, 6, 0, 0)]               # columns are at 45°, 135° ...
    assert not validation.has_errors(validation.check(p))


def test_floor_and_lid_holes_near_columns():
    p = screwed_box(corner_radius=0)
    p.holes = [Hole(BOTTOM, 4, 34, 24), Hole(LID, 4, 32, 22)]
    msgs = messages(validation.check(p))
    assert "under one of the lid's screw columns" in msgs and "too close to a screw hole" in msgs


def test_board_hitting_a_screw_column_gets_a_fix():
    p = screwed_box(width=100, depth=74, height=40, corner_radius=0)
    m = mounts.new_mount(p, "rpi-ab")
    p.mounts = [m]
    assert not validation.has_errors(validation.check(p))   # placed clear of the columns
    m.u, m.v = 4, 4                 # still clear of the walls, but a corner hits a column
    issues = [i for i in validation.check(p) if i.mount_id]
    assert issues and "screw columns" in issues[0].message
    m.u, m.v = issues[0].fix
    assert not validation.has_errors(validation.check(p))


def test_screwed_lid_round_trip(tmp_path):
    p = screwed_box()
    p.lid.screw = "M2.5"
    path = tmp_path / "screwed.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    data["project"]["lid"]["style"] = "magnetic"
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)
    del data["project"]["lid"]["style"]           # older files: push-on lid
    assert project_io.from_dict(data).lid.style == "push"


# ---- snap-on and sliding lids ----------------------------------------------------

from threedn00b.model import SLIDING, SNAP, slide_groove  # noqa: E402


def lid_box(style, **kw):
    p = box_with_lid(**kw)
    p.lid.style = style
    return p


@pytest.mark.parametrize("fit", ["tight", "normal", "loose"])
@pytest.mark.parametrize("shape,corner", [(BOX, 0.0), (BOX, 4.0), (BOX, 20.0), (CYLINDER, 0.0)])
def test_snap_lid_fits_without_collision(fit, shape, corner):
    p = default_project(shape)
    p.corner_radius = corner
    p.lid.enabled, p.lid.style, p.lid.fit = True, SNAP, fit
    parts = geometry.build_parts(p)
    for solid in (parts.body, parts.lid):
        assert geometry.piece_count(solid) == 1 and _edges_shared_twice(solid)
    assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6
    assert not validation.has_errors(validation.check(p, parts))


def test_snap_ridges_sit_in_the_middle_of_each_side():
    p = lid_box(SNAP, corner_radius=0)          # lip outside face at y = -(30 - 2 - 0.25)
    lid, body = geometry.build_lid(p), geometry.build_body(p)
    z = p.outer_height - p.lid.lip_height + 1.6  # middle of the ridge
    lip_face = -(p.inner_depth / 2 - p.lid.gap)

    def lid_front(x):
        return lid.ray_cast([x, -100, z], [x, 0, z])[0].position[1]
    assert lid_front(0) == pytest.approx(lip_face - (0.5 - 0.0), abs=1e-6)   # ridge in the middle
    assert lid_front(30) == pytest.approx(lip_face, abs=1e-6)                # no ridge near corners
    # The matching groove is cut into the inside of the wall.
    inside = body.ray_cast([0, 0, z], [0, -100, z])[0].position[1]
    assert inside < -p.inner_depth / 2 - 0.2
    plain = body.ray_cast([30, 0, z], [30, -100, z])[0].position[1]
    assert plain == pytest.approx(-p.inner_depth / 2)


def test_snap_lid_checks():
    p = lid_box(SNAP)
    p.lid.lip_height = 2.5
    assert any("too short for the snap" in i.message for i in validation.check(p))
    p = lid_box(SNAP, wall=1.2)
    assert any("too thin for the snap" in i.message for i in validation.check(p))


@pytest.mark.parametrize("corner", [0.0, 4.0, 12.0])
def test_sliding_lid_slides_all_the_way_out(corner):
    p = lid_box(SLIDING, corner_radius=corner)
    parts = geometry.build_parts(p)
    assert geometry.piece_count(parts.body) == 1 and _edges_shared_twice(parts.body)
    assert p.closed_height == p.outer_height             # the lid sits inside the walls
    for dy in range(0, -int(p.outer_depth) - 2, -4):     # pull it out step by step
        assert geometry.overlap_volume(parts.body, parts.lid.translate([0, dy, 0])) < 1e-6
    # It can't come out upwards or sideways: the walls hold it.
    assert geometry.overlap_volume(parts.body, parts.lid.translate([0, 0, 1.0])) > 1
    assert geometry.overlap_volume(parts.body, parts.lid.translate([1.0, 0, 0])) > 1
    assert not validation.has_errors(validation.check(p, parts))


def test_sliding_lid_checks_and_limits():
    p = default_project(CYLINDER)
    p.lid.enabled, p.lid.style = True, SLIDING
    assert any("only work on boxes" in i.message for i in validation.check(p))
    p = lid_box(SLIDING, wall=1.2)
    assert any("too thin to hold a sliding lid" in i.message for i in validation.check(p))
    p = lid_box(SLIDING, height=8)
    assert any("too low for a sliding lid" in i.message for i in validation.check(p))
    p = lid_box(SLIDING)
    g0, _ = slide_groove(p)
    hole = Hole(FRONT, 6, 0, g0 - p.outer_height / 2)    # reaching into the groove
    p.holes = [hole]
    issue = next(i for i in validation.check(p) if i.hole_id)
    assert "sliding lid's groove" in issue.message
    hole.u, hole.v = issue.fix
    assert not validation.has_errors(validation.check(p))


def test_sliding_lid_keeps_dividers_and_boards_below_it():
    p = lid_box(SLIDING, width=110, depth=80, dividers=Dividers(across=2))
    g0, _ = slide_groove(p)
    assert divider_top(p) < g0
    parts = geometry.build_parts(p)
    assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6
    m = mounts.new_mount(p, "rpi-zero")
    m.u = 25
    m.length = g0 - p.bottom - 1.0
    p.mounts = [m]
    p.dividers = Dividers()
    assert any("stick out" in i.message for i in validation.check(p))


def test_new_lid_types_round_trip(tmp_path):
    for style in (SNAP, SLIDING):
        p = lid_box(style)
        path = tmp_path / f"{style}.3dn00b"
        project_io.save_project(p, path)
        assert project_io.load_project(path) == p


# ---- threaded lid ------------------------------------------------------------

from threedn00b.model import THREAD_DEPTH, THREAD_PITCH, THREADED, thread_sizes  # noqa: E402


def jar(diameter=60.0, height=80.0, fit="normal"):
    p = default_project(CYLINDER)
    p.diameter, p.height = diameter, height
    p.lid.enabled, p.lid.style, p.lid.fit = True, THREADED, fit
    return p


def test_thread_flanks_print_without_support():
    # The steepest part of the rounded thread rises pi * depth / pitch mm per mm.
    assert math.pi * THREAD_DEPTH / THREAD_PITCH <= 1.0


@pytest.mark.parametrize("fit", ["tight", "normal", "loose"])
@pytest.mark.parametrize("diameter", [40.0, 60.0, 100.0])
def test_threaded_lid_unscrews_without_collision(fit, diameter):
    p = jar(diameter, fit=fit)
    parts = geometry.build_parts(p)
    body, lid = parts.body, parts.lid
    for solid in (body, lid):
        assert geometry.is_valid_solid(solid) and geometry.piece_count(solid) == 1
    for deg in range(0, 721, 30):                       # two full turns, turning and lifting
        moved = lid.rotate([0, 0, deg]).translate([0, 0, THREAD_PITCH * deg / 360])
        assert geometry.overlap_volume(body, moved) < 0.05, deg
    # The thread holds: pulling straight up, or turning the wrong way, is blocked.
    assert geometry.overlap_volume(body, lid.translate([0, 0, 2])) > 10
    assert geometry.overlap_volume(body, lid.rotate([0, 0, -90]).translate([0, 0, 1])) > 10
    assert not validation.has_errors(validation.check(p, parts))


def test_threaded_lid_is_flush_and_prints_flat():
    p = jar()
    parts = geometry.build_parts(p)
    lo, hi = parts.lid.bounding_box()[:3], parts.lid.bounding_box()[3:]
    assert hi[0] - lo[0] == pytest.approx(p.outer_diameter, abs=0.01)   # same width as the jar
    assert parts.body.bounding_box()[3] == pytest.approx(p.outer_diameter / 2, abs=0.01)
    assert p.closed_height == pytest.approx(hi[2], abs=1e-6)
    lid_print = parts.printable()["lid"]
    assert lid_print.bounding_box()[2] == pytest.approx(0)
    t = thread_sizes(p)
    # Inside: full width low down, narrowing at 45 degrees to the neck's opening.
    body = parts.body
    assert body.ray_cast([0, 0, 10], [40, 0, 10])[0].position[0] == pytest.approx(30 - p.wall, abs=0.05)
    assert body.ray_cast([0, 0, p.outer_height - 1], [40, 0, p.outer_height - 1])[0].position[0] == \
        pytest.approx(t.opening, abs=0.05)


def test_threaded_lid_checks():
    p = jar()
    p.shape = BOX
    assert any("only work on round containers" in i.message for i in validation.check(p))
    assert geometry.build_lid(p) is None
    assert any("too narrow" in i.message for i in validation.check(jar(diameter=22)))
    assert any("too short" in i.message for i in validation.check(jar(height=15)))
    p = jar()
    hole = Hole(SIDE, 6, 0, 30)                         # up on the neck
    p.holes = [hole]
    issue = next(i for i in validation.check(p) if i.hole_id)
    assert "on the neck" in issue.message
    hole.u, hole.v = issue.fix
    assert not validation.has_errors(validation.check(p))


def test_holes_in_threaded_lid():
    p = jar()
    p.holes = [Hole(LID, 8, 0, 0)]
    parts = geometry.build_parts(p)
    assert not parts.lid.ray_cast([0, 0, 200], [0, 0, p.outer_height])
    assert not validation.has_errors(validation.check(p, parts))
    p.holes = [Hole(LID, 8, 26, 0)]                     # outside the opening
    assert validation.has_errors(validation.check(p))


def test_threaded_lid_round_trip(tmp_path):
    p = jar()
    path = tmp_path / "jar.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p


# ---- 3MF export --------------------------------------------------------------

def test_3mf_holds_every_part_exactly(tmp_path):
    p = box_with_lid(name="Tool box")
    p.holes = [Hole(FRONT, 8, 0, 0)]
    path = project_io.export_3mf_file(p, tmp_path)
    assert path.name == "tool-box.3mf"
    printable = geometry.build_parts(p).printable()
    parts = project_io.read_3mf(path)
    assert [q["name"] for q in parts] == ["Tool box body", "Tool box lid"]
    for q, solid in zip(parts, printable.values()):
        verts, tris = geometry.mesh_arrays(solid)
        assert q["unit"] == "millimeter"
        assert len(q["triangles"]) == len(tris)
        assert q["vertices"] == pytest.approx(verts, abs=1e-4)
        assert (q["triangles"] == tris).all()
        edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
        edges.sort(axis=1)
        assert (np.unique(edges, axis=0, return_counts=True)[1] == 2).all()   # watertight


def test_3mf_lays_parts_side_by_side(tmp_path):
    p = jar()
    parts = project_io.read_3mf(project_io.export_3mf_file(p, tmp_path))
    spans = []
    for q in parts:
        xs = q["vertices"][:, 0] + q["offset"][0]
        spans.append((xs.min(), xs.max()))
        assert q["vertices"][:, 2].min() == pytest.approx(0, abs=1e-4)         # on the plate
    (a0, a1), (b0, b1) = spans
    assert b0 - a1 == pytest.approx(project_io.PART_SPACING, abs=1e-3)     # 10 mm apart
    assert (a0 + b1) / 2 == pytest.approx(0, abs=1e-3)                      # centred


def test_3mf_with_one_part_and_awkward_names(tmp_path):
    import zipfile
    p = default_project(BOX)
    p.name = 'Tom & Jerry\'s "box" <1>'
    path = project_io.export_3mf_file(p, tmp_path)
    parts = project_io.read_3mf(path)
    assert [q["name"] for q in parts] == ['Tom & Jerry\'s "box" <1> body']
    assert parts[0]["offset"][0] == pytest.approx(0)
    with zipfile.ZipFile(path) as zf:
        assert {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"} <= set(zf.namelist())


# ---- custom boards with 1 or 2 holes -------------------------------------------

def test_two_hole_board_in_a_line_or_diagonal():
    p = Project(width=100, depth=70, height=35)
    m = mounts.new_mount(p, "custom2")
    assert (m.board_width, m.board_depth, m.spacing_x, m.spacing_y) == (30, 20, 24, 0)
    assert sorted(mounts.post_positions(m)) == [(-12.0, 0.0), (12.0, 0.0)]
    m.spacing_y = 10                                      # diagonal holes
    assert sorted(mounts.post_positions(m)) == [(-12.0, -5.0), (12.0, 5.0)]
    m.spacing_y = -10                                     # the other diagonal
    assert sorted(mounts.post_positions(m)) == [(-12.0, 5.0), (12.0, -5.0)]
    p.mounts = [m]
    body = geometry.build_body(p)
    assert geometry.piece_count(body) == 1
    for x, y in mounts.post_positions(m):                # a post with a pilot hole at each
        assert body.ray_cast([x, y, 100], [x, y, -5])[0].position[2] == pytest.approx(p.bottom)
    assert not validation.has_errors(validation.check(p))


def test_one_hole_board():
    p = Project(width=100, depth=70, height=35)
    m = mounts.new_mount(p, "custom1")
    assert mounts.post_positions(m) == [(0.0, 0.0)]
    m.spacing_x, m.spacing_y = 6, -4                      # hole off-centre on the board
    m.u, m.v = 10, 5
    assert mounts.post_positions(m) == [(16.0, 1.0)]
    m.rotation = 90
    assert mounts.post_positions(m)[0] == pytest.approx((14.0, 11.0))
    p.mounts = [m]
    assert not validation.has_errors(validation.check(p))
    assert mounts.board_corners(m)                        # the outline is still checked


def test_custom_board_hole_checks():
    p = Project(width=100, depth=70, height=35)
    two = mounts.new_mount(p, "custom2")
    two.spacing_x = 40                                    # wider than the 30 mm board
    p.mounts = [two]
    assert any("don't fit on the board" in i.message for i in validation.check(p))
    two.spacing_x = two.spacing_y = 0
    assert any("same place" in i.message for i in validation.check(p))
    one = mounts.new_mount(p, "custom1")
    one.spacing_y = 12                                    # beyond the 20 mm board's edge
    p.mounts = [one]
    assert any("hole is outside the board" in i.message for i in validation.check(p))


def test_custom_boards_round_trip(tmp_path):
    p = Project(width=100, depth=70, height=35)
    a, b = mounts.new_mount(p, "custom2"), mounts.new_mount(p, "custom1")
    a.spacing_y, b.spacing_x, a.u, b.u = -6, 3, -25, 25
    p.mounts = [a, b]
    path = tmp_path / "boards.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p


# ---- rounded / angled inside corners ---------------------------------------------

from threedn00b.model import inside_fillet  # noqa: E402


def corner_box(style, size, shape=BOX, **kw):
    p = default_project(shape)
    p.corner_radius = 0
    p.inside_corners, p.inside_corner_size = style, size
    for k, v in kw.items():
        setattr(p, k, v)
    return p


@pytest.mark.parametrize("shape", [BOX, CYLINDER])
def test_inside_corner_profiles(shape):
    for style, at_half, at_two in (("angled", 3.5, 2.0), ("rounded", 4 - math.sqrt(16 - 3.5 ** 2),
                                                          4 - math.sqrt(12))):
        p = corner_box(style, 4.0, shape)
        body = geometry.build_body(p)
        wall = p.inner_width / 2

        def inside_at(z):
            return body.ray_cast([0, 0, z], [100, 0, z])[0].position[0]
        # The curve is made of short straight steps: within 0.05 mm of a true circle.
        assert inside_at(p.bottom + 0.5) == pytest.approx(wall - at_half, abs=0.05)
        assert inside_at(p.bottom + 2) == pytest.approx(wall - at_two, abs=0.05)
        assert inside_at(p.bottom + 6) == pytest.approx(wall, abs=1e-6)       # normal wall above
        assert geometry.piece_count(body) == 1 and _edges_shared_twice(body)


def test_inside_corners_add_material_where_expected():
    sharp = geometry.build_body(corner_box("sharp", 3.0)).volume()
    angled = geometry.build_body(corner_box("angled", 3.0)).volume()
    rounded = geometry.build_body(corner_box("rounded", 3.0)).volume()
    p = corner_box("angled", 3.0)
    perimeter = 2 * (p.inner_width + p.inner_depth)
    # Roughly a 3 mm triangle (angled) or the area outside a quarter circle (rounded)
    # all along the floor edge, plus the rounded vertical corners.
    vertical = 4 * 9 * (1 - math.pi / 4) * (p.inner_height - 3)
    assert angled - sharp == pytest.approx(perimeter * 4.5 + vertical, rel=0.1)
    assert rounded - sharp == pytest.approx(perimeter * 9 * (1 - math.pi / 4) + vertical, rel=0.1)


def test_vertical_inside_corners_are_rounded_too():
    p = corner_box("rounded", 5.0)                     # outside corners sharp, inside 5 mm
    assert p.inner_corner_radius == 5.0
    body = geometry.build_body(p)
    z, d = 20.0, 100.0
    hit = body.ray_cast([0, 0, z], [d, d * p.inner_depth / p.inner_width, z])[0].position
    sharp_corner = math.hypot(p.inner_width / 2, p.inner_depth / 2)
    assert math.hypot(hit[0], hit[1]) < sharp_corner - 1.5        # the corner is filled in


def test_things_keep_clear_of_the_inside_corners():
    p = corner_box("rounded", 5.0)
    lim = wall_limits(p, FRONT, 6)
    assert lim[2] == pytest.approx(p.bottom + 5 + 3 + 0.4 - p.outer_height / 2)   # above the curve
    hole = Hole(BOTTOM, 6, 34, 0)                      # floor hole in the curved part
    p.holes = [hole]
    issue = next(i for i in validation.check(p) if i.hole_id)
    assert issue.level == "error"
    hole.u, hole.v = issue.fix
    assert not validation.has_errors(validation.check(p))
    p.holes = []
    m = mounts.new_mount(p, "single")
    m.u = 35
    p.mounts = [m]
    assert validation.has_errors(validation.check(p))  # the post would stand on the slope


@pytest.mark.parametrize("lid", ["push", "snap", "sliding", "screwed"])
def test_inside_corners_work_with_every_box_lid(lid):
    p = corner_box("rounded", 4.0, corner_radius=2.0, dividers=Dividers(across=2))
    p.lid.enabled, p.lid.style = True, lid
    parts = geometry.build_parts(p)
    assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6
    assert not validation.has_errors(validation.check(p, parts))


def test_inside_corners_with_threaded_lid_still_unscrew():
    p = corner_box("rounded", 3.0, CYLINDER)
    p.lid.enabled, p.lid.style = True, "threaded"
    parts = geometry.build_parts(p)
    for deg in range(0, 721, 60):
        moved = parts.lid.rotate([0, 0, deg]).translate([0, 0, THREAD_PITCH * deg / 360])
        assert geometry.overlap_volume(parts.body, moved) < 0.05
    assert not validation.has_errors(validation.check(p, parts))


def test_inside_corner_size_checks_and_saving(tmp_path):
    assert validation.has_errors(validation.check(corner_box("angled", 30.0)))   # 56 mm deep inside
    assert not validation.has_errors(validation.check(corner_box("angled", 20.0)))
    p = corner_box("angled", 2.5)
    assert inside_fillet(p) == 2.5 and inside_fillet(corner_box("sharp", 2.5)) == 0
    path = tmp_path / "corners.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    data["project"]["inside_corners"] = "wavy"
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)
    del data["project"]["inside_corners"]           # older files: sharp corners
    assert project_io.from_dict(data).inside_corners == "sharp"


# ---- rounded divider joints ------------------------------------------------------

from threedn00b.model import divider_fillet  # noqa: E402


def divider_box(style, size, **kw):
    p = corner_box(style, size, dividers=Dividers(across=2, deep=2), **kw)
    p.lid.enabled = False
    return p


@pytest.mark.parametrize("style", ["angled", "rounded"])
def test_divider_joints_follow_the_inside_corners(style):
    p = divider_box(style, 3.0)
    assert divider_fillet(p) == 3.0
    body = geometry.build_body(p)
    face = p.dividers.thickness / 2                  # the dividers are on the centre lines
    y = p.inner_depth / 4                            # in the middle of a compartment

    def reach(h):
        """How far the joint at the floor reaches out from the divider, h mm up."""
        z = p.bottom + h
        return body.ray_cast([20, y, z], [-20, y, z])[0].position[0] - face
    for h in (1.0, 2.0):
        expected = 3 - h if style == "angled" else 3 - math.sqrt(9 - (3 - h) ** 2)
        assert reach(h) == pytest.approx(expected, abs=0.05)
    assert reach(5.0) == pytest.approx(0, abs=1e-6)
    # Where a divider meets a wall, the joint is rounded too: a ray from inside a
    # compartment straight at that corner stops short of it.
    z = p.bottom + 10
    corner = np.array([face, -p.inner_depth / 2, z])
    start = corner + [8, 8, 0]
    pos = np.array(body.ray_cast(start.tolist(), corner.tolist())[0].position)
    assert np.linalg.norm(pos - corner) == pytest.approx(3 * (math.sqrt(2) - 1), abs=0.05)
    assert geometry.piece_count(body) == 1 and _edges_shared_twice(body)


def test_rounded_divider_joints_add_material():
    sharp = geometry.build_body(divider_box("sharp", 3.0)).volume()
    rounded = geometry.build_body(divider_box("rounded", 3.0)).volume()
    plain = geometry.build_body(corner_box("rounded", 3.0)).volume() - \
        geometry.build_body(corner_box("sharp", 3.0)).volume()
    p = divider_box("rounded", 3.0)
    # Both sides of both dividers along the floor, and 12 upright joints:
    # 8 where the dividers meet the walls and 4 where they cross.
    floor_joints = 2 * (p.inner_width + p.inner_depth) * 9 * (1 - math.pi / 4)
    upright = 12 * 9 * (1 - math.pi / 4) * (p.inner_height - 3)
    assert rounded - sharp == pytest.approx(plain + floor_joints + upright, rel=0.1)


@pytest.mark.parametrize("lid", ["push", "snap", "sliding", "screwed"])
def test_rounded_divider_joints_leave_room_for_every_lid(lid):
    p = divider_box("rounded", 4.0, corner_radius=3.0)
    p.lid.enabled, p.lid.style = True, lid
    parts = geometry.build_parts(p)
    assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6
    assert geometry.is_valid_solid(parts.body) and geometry.piece_count(parts.body) == 1
    assert not validation.has_errors(validation.check(p, parts))


@pytest.mark.parametrize("style", ["angled", "rounded"])
@pytest.mark.parametrize("lid", [False, True])
def test_rounded_dividers_make_a_clean_mesh(style, lid):
    """No zero-area triangles: some slicers report those as errors to repair."""
    p = default_project(TRAY_TEMPLATE)
    p.inside_corners, p.inside_corner_size, p.lid.enabled = style, 3.0, lid
    p.holes = [Hole(FRONT, kind=RECT, width=12, height=6, rounding=1, strengthen=True, u=30)]
    verts, tris = geometry.mesh_arrays(geometry.build_body(p))
    a, b, c = (verts[tris[:, i]] for i in range(3))
    assert np.linalg.norm(np.cross(b - a, c - a), axis=1).min() > 2e-6


def test_divider_joint_checks():
    p = divider_box("rounded", 3.0, height=60)
    p.dividers.height = 3.0                          # lower than the corners: stays sharp
    assert divider_fillet(p) == 0
    assert any("stays sharp" in i.message for i in validation.check(p))
    p.dividers.height = 0
    p.dividers.across = 6                            # narrow compartments: corners too big
    p.inside_corner_size = 8
    assert validation.has_errors(validation.check_size(p))
    p.dividers.across, p.inside_corner_size = 2, 3.0
    # A wall hole next to a divider is flagged when it reaches the rounded joint.
    face = p.dividers.thickness / 2
    p.holes = [Hole(FRONT, 4, face + 2 + 1.5, 0)]
    assert any("divider" in i.message for i in validation.check(p) if i.hole_id)
    p.holes[0].u = face + 3 + 2.5
    assert not any("divider" in i.message for i in validation.check(p) if i.hole_id)


# ---- rounded hole corners and strengthened hole edges -----------------------------

import copy  # noqa: E402

from threedn00b.model import FRAME_RIM, corner_rounding, frame_thickness, vent_openings  # noqa: E402


def test_rounded_rectangle_hole_corners():
    p = default_project(BOX)
    hole = Hole(FRONT, kind=RECT, width=12, height=6, rounding=2.0)
    cut = geometry._hole_cutter(p, hole)
    length = cut.bounding_box()[4] - cut.bounding_box()[1]
    assert cut.volume() / length == pytest.approx(72 - (4 - math.pi) * 4, rel=0.01)
    hole.rounding = 50                               # capped: a slot with round ends
    assert corner_rounding(hole) == 3.0
    assert geometry._hole_cutter(p, hole).volume() / length == pytest.approx(
        36 + math.pi * 9, rel=0.01)
    assert corner_rounding(Hole(FRONT, 8, rounding=2)) == 0          # round holes: no corners
    vent = Hole(FRONT, kind=VENT, width=20, height=10, slot=2, gap=2, rounding=1)
    p.holes = [vent]
    assert all(s.rounding == 1 for s in vent_openings(p, vent))
    assert not validation.has_errors(validation.check(p))


@pytest.mark.parametrize("shape,surfaces", [(BOX, [FRONT, BACK, LEFT, RIGHT]), (CYLINDER, [SIDE])])
def test_strengthening_frames(shape, surfaces):
    p = default_project(shape)
    p.lid.enabled = False
    p.holes = [Hole(s, kind=RECT, width=12, height=6, rounding=1, strengthen=True,
                    u=0 if shape == BOX else 90 * i, v=-5)
               for i, s in enumerate(surfaces)]
    body = geometry.build_body(p)
    plain = copy.deepcopy(p)
    for h in plain.holes:
        h.strengthen = False
    assert body.volume() > geometry.build_body(plain).volume() + 50 * len(surfaces)
    assert geometry.piece_count(body) == 1 and _edges_shared_twice(body)
    t = frame_thickness(p)
    z = p.outer_height / 2 - 5
    if shape == BOX:
        y_in = -p.inner_depth / 2
        # Straight through the openings and their frames (front and back): nothing in the way.
        assert not body.ray_cast([0, -60, z], [0, 60, z])
        # Next to the opening the frame stands out by its full thickness...
        beside = body.ray_cast([6 + FRAME_RIM / 2, 0, z], [6 + FRAME_RIM / 2, -60, z])[0]
        assert beside.position[1] == pytest.approx(y_in + t, abs=0.02)
        # ...then slopes back to the wall at 45°.
        slope = body.ray_cast([6 + FRAME_RIM + t / 2, 0, z], [6 + FRAME_RIM + t / 2, -60, z])[0]
        assert slope.position[1] == pytest.approx(y_in + t / 2, abs=0.05)
        far = body.ray_cast([6 + FRAME_RIM + t + 1, 0, z], [6 + FRAME_RIM + t + 1, -60, z])[0]
        assert far.position[1] == pytest.approx(y_in, abs=1e-6)
    else:
        d = np.array([0.0, -100.0, 0.0])
        assert not body.ray_cast([0, 0, z], (d + [0, 0, z]).tolist())    # the opening is clear
        assert body.ray_cast([7, 0, z], (d + [7, 0, z]).tolist())[0].position[1] == \
            pytest.approx(-(p.outer_diameter / 2 - p.wall) + t, abs=0.05)  # beside: the frame


def test_frames_keep_out_of_the_lids_way():
    for style in ("push", "snap", "sliding", "screwed"):
        p = default_project(BOX)
        p.lid.enabled, p.lid.style = True, style
        hole = Hole(FRONT, kind=RECT, width=12, height=6, strengthen=True)
        p.holes = [hole]
        hole.u, hole.v = clamp_hole(p, Hole(FRONT, kind=RECT, width=12, height=6, v=100))
        parts = geometry.build_parts(p)
        assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6, style
        assert not validation.has_errors(validation.check(p, parts)), style
    p = default_project(CYLINDER)
    p.lid.enabled, p.lid.style = True, "threaded"
    hole = Hole(SIDE, kind=RECT, width=10, height=6, strengthen=True)
    hole.u, hole.v = clamp_hole(p, Hole(SIDE, kind=RECT, width=10, height=6, v=100))
    p.holes = [hole]
    parts = geometry.build_parts(p)
    for deg in range(0, 721, 90):
        moved = parts.lid.rotate([0, 0, deg]).translate([0, 0, THREAD_PITCH * deg / 360])
        assert geometry.overlap_volume(parts.body, moved) < 0.05


def test_frames_only_on_walls_and_boards_keep_clear():
    p = default_project(BOX)
    p.holes = [Hole(BOTTOM, 8, strengthen=True)]
    plain = default_project(BOX)
    plain.holes = [Hole(BOTTOM, 8)]
    assert geometry.build_body(p).volume() == pytest.approx(geometry.build_body(plain).volume())
    hole = Hole(FRONT, kind=RECT, width=12, height=6, strengthen=True,
                v=-p.outer_height / 2 + p.bottom + 8)
    m = mounts.new_mount(p, "rpi-zero")
    m.length = 5
    p.holes, p.mounts = [hole], [m]
    assert not any("frame" in i.message for i in validation.check(p))
    m.v = -p.inner_depth / 2 + 1 + 15                # 1 mm from the wall: fine without a frame
    assert mounts.clearance(p, m) >= 1 - 1e-6
    issues = validation.check(p)
    assert any("frame" in i.message and i.level == "error" for i in issues)
    hole.strengthen = False
    assert not any("frame" in i.message for i in validation.check(p))


def test_hole_options_are_saved(tmp_path):
    p = default_project(BOX)
    p.holes = [Hole(FRONT, kind=RECT, rounding=1.5, strengthen=True)]
    path = tmp_path / "holes.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    for key in ("rounding", "strengthen"):            # older files: sharp, no frame
        del data["project"]["holes"][0][key]
    old = project_io.from_dict(data).holes[0]
    assert old.rounding == 0 and old.strengthen is False


# ---- compartments of different sizes ----------------------------------------------

from threedn00b.model import compartment_depths, compartment_widths, resized_sizes  # noqa: E402


def test_compartments_of_set_sizes():
    p = Project(width=100, depth=60, height=30, wall=2, bottom=2, corner_radius=0,
                dividers=Dividers(across=3, deep=2, thickness=2, widths=[20, 30], depths=[15]))
    assert compartment_widths(p) == pytest.approx([20, 30, 42])      # the last gets the rest
    assert compartment_depths(p) == pytest.approx([15, 39])
    assert compartment_size(p) == pytest.approx((20, 15))
    xs, ys = divider_positions(p)
    assert xs == pytest.approx([-27, 5]) and ys == pytest.approx([-12])
    body = geometry.build_body(p)
    # Walk along the floor from the left: walls of the compartments where expected.
    z = p.bottom + 5
    hit = body.ray_cast([-47, -20, z], [47, -20, z])[0].position
    assert hit[0] == pytest.approx(-28)
    assert body.ray_cast([0, 0, z], [0, -40, z])[0].position[1] == pytest.approx(-11)
    assert not validation.has_errors(validation.check(p))


def test_set_sizes_that_dont_fit():
    p = default_project(BOX)
    p.dividers = Dividers(across=3, widths=[40, 40])           # 76 mm inside: nothing left
    issues = validation.check_size(p)
    assert validation.has_errors(issues)
    assert "add up to more than fits" in issues[0].message
    p.dividers.widths = [2, 30]
    assert "too narrow to print" in validation.check_size(p)[0].message
    p.dividers.widths = [20, 30]
    assert not validation.has_errors(validation.check(p))
    p.dividers.across = 4                                         # sizes no longer match: equal
    assert compartment_widths(p) == pytest.approx([(p.inner_width - 3 * 1.6) / 4] * 4)


def test_changing_the_number_keeps_set_sizes():
    assert resized_sizes(96, 5, 2, [20, 30]) == pytest.approx([20, 30, 12.7, 12.7])
    assert resized_sizes(96, 2, 2, [20, 30]) == [20]
    assert resized_sizes(96, 1, 2, [20, 30]) == []
    assert resized_sizes(96, 3, 2, []) == pytest.approx([30.7, 30.7])


@pytest.mark.parametrize("lid", ["push", "snap", "sliding", "screwed"])
@pytest.mark.parametrize("style", ["sharp", "rounded"])
def test_set_sizes_with_every_lid(lid, style):
    p = default_project(TRAY_TEMPLATE)
    p.dividers.widths, p.dividers.depths = [20.0, 70.0], [30.0]
    p.inside_corners, p.inside_corner_size = style, 3.0
    p.wall = 2.4                                      # thick enough for a sliding lid
    p.lid.enabled, p.lid.style = True, lid
    parts = geometry.build_parts(p)
    assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6
    assert geometry.piece_count(parts.body) == 1 and _edges_shared_twice(parts.body)
    assert not validation.has_errors(validation.check(p, parts))


def test_set_sizes_are_saved(tmp_path):
    p = default_project(TRAY_TEMPLATE)
    p.dividers.widths = [20.0, 70.0]
    path = tmp_path / "sizes.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    data["project"]["dividers"]["widths"] = ["wide"]
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)
    del data["project"]["dividers"]["widths"]             # older files: all the same size
    assert project_io.from_dict(data).dividers.widths == []


# ---- easy-opening tab and finger notch ----------------------------------------------

from threedn00b.model import TAB_REACH, notch_size  # noqa: E402


@pytest.mark.parametrize("shape", [BOX, CYLINDER])
@pytest.mark.parametrize("style", ["push", "snap"])
def test_lid_tab_and_finger_notch(shape, style):
    p = default_project(shape)
    p.lid.enabled, p.lid.style, p.lid.opening = True, style, "both"
    plain = copy.deepcopy(p)
    plain.lid.opening = "none"
    parts, before = geometry.build_parts(p), geometry.build_parts(plain)
    front = p.outer_depth / 2 if shape == BOX else p.outer_diameter / 2
    # The tab sticks out at the front, flush with the top of the lid.
    lo, hi = geometry._bounds(parts.lid)
    assert lo[1] == pytest.approx(-front - TAB_REACH) and hi[1] == pytest.approx(front, abs=0.01)
    tab = parts.lid.volume() - before.lid.volume()
    assert tab == pytest.approx(20 * TAB_REACH * p.lid.thickness, rel=0.15)
    top = p.outer_height + p.lid.thickness
    assert parts.lid.ray_cast([0, -front - 3, top + 5], [0, -front - 3, 0])[0].position[2] == \
        pytest.approx(top)
    # The notch: the front wall stops lower in the middle.
    width, depth = notch_size(p)

    def wall_top(x):
        """Height of the front wall, x mm from the middle (measured mid-wall)."""
        y = -front + p.wall / 2 if shape == BOX else -math.sqrt((front - p.wall / 2) ** 2 - x * x)
        return parts.body.ray_cast([x, y, 100], [x, y, 0])[0].position[2]
    assert wall_top(0) == pytest.approx(p.outer_height - depth, abs=0.01)
    assert wall_top(width / 2 + 1) == pytest.approx(p.outer_height)
    assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6
    assert geometry.piece_count(parts.body) == 1 and geometry.piece_count(parts.lid) == 1
    assert _edges_shared_twice(parts.body) and _edges_shared_twice(parts.lid)
    assert not validation.has_errors(validation.check(p, parts))
    # Printed upside down, the tab lies on the plate with the rest of the top.
    assert geometry._bounds(parts.printable()["lid"])[0][2] == pytest.approx(0)


def test_opening_only_for_lids_with_a_lip(tmp_path):
    for style in ("sliding", "screwed"):
        p = default_project(BOX)
        p.wall = 2.4
        p.lid.enabled, p.lid.style, p.lid.opening = True, style, "both"
        plain = copy.deepcopy(p)
        plain.lid.opening = "none"
        assert geometry.build_body(p).volume() == pytest.approx(geometry.build_body(plain).volume())
        assert geometry.build_lid(p).volume() == pytest.approx(geometry.build_lid(plain).volume())
    p = default_project(BOX)
    p.lid.enabled, p.lid.opening = True, "tab"
    path = tmp_path / "tab.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    data["project"]["lid"]["opening"] = "lever"
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)
    del data["project"]["lid"]["opening"]                # older files: nothing extra
    assert project_io.from_dict(data).lid.opening == "none"


# ---- templates --------------------------------------------------------------------

from threedn00b import templates  # noqa: E402


@pytest.mark.parametrize("key", list(templates.TEMPLATES))
def test_templates_are_ready_to_print(key, tmp_path):
    p = templates.from_template(key)
    parts = geometry.build_parts(p)
    issues = validation.check(p, parts)
    assert [i.message for i in issues if i.level != "info"] == []
    assert geometry.piece_count(parts.body) == 1 and _edges_shared_twice(parts.body)
    if parts.lid is not None:
        assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6
    path = tmp_path / "t.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    assert templates.from_template(key) is not p      # a fresh copy every time


@pytest.mark.parametrize("key", [k for k in templates.ELECTRONICS
                                 if templates.from_template(k).mounts])   # boards on posts
def test_board_openings_face_the_sockets(key):
    """Every wall opening is next to a board edge and at the height of its sockets."""
    p = templates.from_template(key)
    walls = [h for h in p.holes if h.surface in (FRONT, BACK, LEFT, RIGHT)]
    assert walls
    for hole in walls:
        half = hole.half_extents[1]
        z0, z1 = p.outer_height / 2 + hole.v - half, p.outer_height / 2 + hole.v + half
        near = []
        for m in p.mounts:
            low = mounts.board_bottom(p, m)
            top = low + mounts.BOARD_THICKNESS
            xs = [c[0] for c in mounts.board_corners(m)]
            ys = [c[1] for c in mounts.board_corners(m)]
            # How far the board's nearest edge is from this wall.
            gap = {FRONT: min(ys) + p.inner_depth / 2, BACK: p.inner_depth / 2 - max(ys),
                   LEFT: min(xs) + p.inner_width / 2, RIGHT: p.inner_width / 2 - max(xs)}
            if z0 < top + 3 and z1 > low - 4:
                near.append(gap[hole.surface])
        assert near and min(near) <= 20.5, hole


def test_stacked_template_is_approved():
    p = templates.from_template("pi-zero-stack")
    lower, upper = sorted(p.mounts, key=lambda m: m.length)
    assert upper.rotation == 90 and upper.length > lower.length
    assert not any(i.mount_id for i in validation.check(p) if i.level != "info")


def test_fan_fits_under_the_lid():
    from manifold3d import Manifold
    p = templates.from_template("pi5-fan")
    fan = next(h for h in p.holes if h.surface == LID and h.diameter == 26)
    body = geometry.build_body(p)
    h = p.outer_height
    box = Manifold.cube([30, 30, 10], True).translate([fan.u, fan.v, h - 5])
    assert geometry.overlap_volume(body, box) == 0             # clear of the walls and lip
    # ...and of the tall USB and network sockets (from 64 mm along the board).
    m = p.mounts[0]
    usb_x = m.u - 42.5 + 64
    top = mounts.board_bottom(p, m) + mounts.BOARD_THICKNESS
    assert fan.u + 15 < usb_x or h - 10 > top + 16
    screws = [x for x in p.holes if x.surface == LID and x.diameter == 3.4]
    assert sorted({round(abs(s.u - fan.u), 6) for s in screws}) == [12.0]
    # Right over the Pi 5's processor (33.2 x 22.9 mm from the board's corner).
    x, y = templates._floor_point(m, 33.2, 22.9)
    assert (fan.u, fan.v) == pytest.approx((x, y))


def test_template_groups_list_every_template_once():
    listed = [key for _, keys in templates.GROUPS for key in keys]
    assert sorted(listed) == sorted(templates.TEMPLATES) and len(set(listed)) == len(listed)


def test_mega_has_six_posts_inside_the_board():
    p = templates.from_template("mega")
    m = p.mounts[0]
    posts = mounts.post_positions(m)
    corners = mounts.board_corners(m)
    assert len(posts) == 6
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    assert all(min(xs) < x < max(xs) and min(ys) < y < max(ys) for x, y in posts)


# ---- which side a lid slides in from, and where the tab and notch are -------------

SIDE_DIRECTIONS = {"front": (0, -1), "back": (0, 1), "left": (-1, 0), "right": (1, 0)}


@pytest.mark.parametrize("side", list(SIDE_DIRECTIONS))
@pytest.mark.parametrize("corner", [0.0, 6.0])
def test_sliding_lid_from_any_side(side, corner):
    p = lid_box(SLIDING, corner_radius=corner)
    p.width, p.depth = 90.0, 60.0                       # not square, so the sides differ
    p.lid.slide_from = side
    parts = geometry.build_parts(p)
    assert geometry.piece_count(parts.body) == 1 and _edges_shared_twice(parts.body)
    dx, dy = SIDE_DIRECTIONS[side]
    for step in range(0, int(max(p.outer_width, p.outer_depth)) + 2, 4):   # out that way
        moved = parts.lid.translate([dx * step, dy * step, 0])
        assert geometry.overlap_volume(parts.body, moved) < 1e-6
    # Held in every other direction.
    assert geometry.overlap_volume(parts.body, parts.lid.translate([0, 0, 1.0])) > 1
    for ox, oy in SIDE_DIRECTIONS.values():
        if (ox, oy) != (dx, dy):
            assert geometry.overlap_volume(parts.body, parts.lid.translate([ox, oy, 0])) > 1
    issues = validation.check(p, parts)
    assert not validation.has_errors(issues)
    assert any(f"from the {side}" in i.message for i in issues)


@pytest.mark.parametrize("shape", [BOX, CYLINDER])
@pytest.mark.parametrize("side", list(SIDE_DIRECTIONS))
def test_tab_and_notch_on_any_side(shape, side):
    p = default_project(shape)
    p.width, p.depth = 90.0, 60.0
    p.lid.enabled, p.lid.opening, p.lid.opening_side = True, "both", side
    parts = geometry.build_parts(p)
    dx, dy = SIDE_DIRECTIONS[side]
    lo, hi = geometry._bounds(parts.lid)
    half_x, half_y = p.outer_width / 2, p.outer_depth / 2
    if shape == CYLINDER:
        half_x = half_y = p.outer_diameter / 2
    # The tab sticks out on that side only.
    out = {"front": -lo[1] - half_y, "back": hi[1] - half_y,
           "left": -lo[0] - half_x, "right": hi[0] - half_x}
    for s, amount in out.items():
        assert amount == pytest.approx(TAB_REACH if s == side else 0, abs=0.01)
    # The notch is in that wall, in the middle.
    _, depth = notch_size(p)
    x, y = dx * (half_x - p.wall / 2), dy * (half_y - p.wall / 2)     # in the middle of the wall
    top = parts.body.ray_cast([x, y, 200], [x, y, 0])[0].position[2]
    assert top == pytest.approx(p.outer_height - depth, abs=0.01)
    assert geometry.overlap_volume(parts.body, parts.lid) < 1e-6
    assert not validation.has_errors(validation.check(p, parts))


def test_lid_sides_are_saved(tmp_path):
    p = default_project(BOX)
    p.lid.enabled, p.lid.slide_from, p.lid.opening_side = True, "left", "back"
    path = tmp_path / "sides.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    data["project"]["lid"]["slide_from"] = "top"
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)
    del data["project"]["lid"]["slide_from"], data["project"]["lid"]["opening_side"]
    old = project_io.from_dict(data).lid                    # older files: the front
    assert old.slide_from == old.opening_side == "front"


def test_templates_remember_where_they_came_from(tmp_path):
    p = templates.from_template("pi")
    assert p.template == "pi" and default_project(BOX).template == ""
    path = tmp_path / "pi.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path).template == "pi"
    data = project_io.to_dict(p)
    del data["project"]["template"]                       # older files: not from a template
    assert project_io.from_dict(data).template == ""


# ---- connector positions in the board templates ------------------------------------
#
# Where the sockets really are, measured from each board's lower-left corner (the edge
# with power/HDMI at the bottom, USB/network on the right), from the official mechanical
# drawings (datasheets.raspberrypi.com, the Pico datasheet and the Arduino Uno and Mega
# datasheets); how far each socket sticks out was measured on those drawings. Each
# socket: (edge, position along the edge, height of its centre above the board's top,
# plug width, plug height, how far it sticks out past the board edge). Plug sizes are the
# moulded part of common cables, which has to fit through the opening when the socket
# sits back from the wall.

PI3 = [("front", 10.6, 1.3, 10.5, 6.5, 1.3), ("front", 32.0, 3.25, 15.0, 8.0, 1.5),
       ("front", 53.5, 3.0, 7.0, 7.0, 2.6),
       ("right", 10.25, 6.75, 16.0, 13.5, 2.0), ("right", 29.0, 8.0, 15.0, 16.0, 2.0),
       ("right", 47.0, 8.0, 15.0, 16.0, 2.0)]
PI4 = [("front", 11.2, 1.6, 12.5, 6.5, 1.2), ("front", 26.0, 1.5, 11.0, 6.5, 1.4),
       ("front", 39.5, 1.5, 11.0, 6.5, 1.4), ("front", 54.0, 3.0, 7.0, 7.0, 2.5),
       ("right", 9.0, 8.0, 15.0, 16.0, 3.0), ("right", 27.0, 8.0, 15.0, 16.0, 3.0),
       ("right", 45.75, 6.75, 16.0, 13.5, 3.0)]
PI5 = [("front", 11.2, 1.6, 12.5, 6.5, 1.3), ("front", 25.8, 1.7, 11.0, 6.5, 1.6),
       ("front", 39.2, 1.7, 11.0, 6.5, 1.6),
       ("right", 10.2, 6.75, 16.5, 13.5, 3.0), ("right", 29.1, 8.0, 15.0, 16.5, 3.0),
       ("right", 47.0, 8.0, 15.0, 16.5, 3.0), ("left", 18.4, 1.85, 3.0, 3.0, 0.5)]
PI_SD = [("left", 28.0, -2.4, 12.0, 2.0, 2.5)]                   # under the board
PI3A = [("front", 10.6, 1.3, 10.5, 6.5, 1.3), ("front", 32.0, 3.25, 15.0, 8.0, 1.5),
        ("front", 53.5, 3.0, 7.0, 7.0, 2.5), ("right", 31.5, 3.5, 15.0, 8.0, 2.5)] + PI_SD
ZERO = [("front", 12.4, 1.6, 11.5, 6.5, 0.6), ("front", 41.4, 1.3, 10.5, 6.5, 1.35),
        ("front", 54.0, 1.3, 10.5, 6.5, 1.35), ("left", 16.7, 0.7, 12.0, 2.0, 1.0)]
ZERO_CAMERA = [("right", 15.0, 1.0, 12.0, 2.0, 0.0)]
PICO = [("left", 10.5, 1.3, 10.5, 6.5, 1.3)]
UNO = [("left", 37.78, 5.5, 12.0, 11.0, 6.4), ("left", 7.62, 6.5, 10.0, 10.0, 1.5)]
# Uno R4 Minima / WiFi drawings: USB-C at 37.7 (3 mm tall, 0.5 mm out), the jack at 7.8 (1.9 out).
UNO_R4 = [("left", 37.7, 1.6, 12.5, 6.5, 0.5), ("left", 7.8, 6.5, 10.0, 10.0, 1.9)]
# The Nano family's USB socket, in the middle of one end: the Nano's mini USB (3.75 mm tall,
# 1.9 mm out), the Nano Every's micro USB (1.6 mm out) and the Nano ESP32's USB-C.
NANO = [("left", 8.89, 1.9, 11.0, 7.0, 1.9)]
NANO_EVERY = [("left", 8.89, 1.3, 10.5, 6.5, 1.6)]
NANO_ESP32 = [("left", 8.89, 1.6, 12.5, 6.5, 1.5)]
MEGA = [("left", 38.6, 5.5, 12.0, 11.0, 6.4), ("left", 7.62, 6.5, 10.0, 10.0, 1.5)]
# ESP32-S3-DevKitC-1 (Espressif's DXF): two micro USB sockets at one end, 6.0 and 19.4 mm
# from the front edge, sticking out 0.87 mm.
ESP32_S3 = [("left", 6.0, 1.3, 10.5, 6.5, 0.87), ("left", 19.4, 1.3, 10.5, 6.5, 0.87)]

BOARD_SOCKETS = {
    "pi": [PI3 + PI_SD, PI4 + PI_SD, PI5 + PI_SD], "pi-gpio": [PI3 + PI_SD, PI4 + PI_SD, PI5 + PI_SD],
    "pi5-fan": [PI5 + PI_SD], "pi-3a": [PI3A], "pi-zero": [ZERO + ZERO_CAMERA],
    "pi-zero-stack": [ZERO], "pico": [PICO], "arduino": [UNO, UNO_R4], "mega": [MEGA],
    "pi5-hat": [PI5 + PI_SD], "nano": [NANO, NANO_EVERY, NANO_ESP32], "esp32-s3": [ESP32_S3],
}


def _socket_on_wall(p, m, edge, along, height, width, tall):
    """The socket's plug as (wall, u, v, half width, half height) in hole coordinates."""
    from threedn00b.templates import _facing
    w, d = mounts.board_size(m)
    x, y = {"front": (along, 0), "back": (along, d), "left": (0, along), "right": (w, along)}[edge]
    wall, pos = _facing(p, m, x, y)
    u = {FRONT: pos, BACK: -pos, LEFT: -pos, RIGHT: pos}[wall]
    z = mounts.board_bottom(p, m) + mounts.BOARD_THICKNESS + height
    return wall, u, z - p.outer_height / 2, width / 2, tall / 2


def _edge_gap(p, m, edge):
    """Room between a board edge and the wall it faces."""
    from threedn00b.templates import _facing
    w, d = mounts.board_size(m)
    x, y = {"front": (w / 2, 0), "back": (w / 2, d), "left": (0, d / 2), "right": (w, d / 2)}[edge]
    wall, _ = _facing(p, m, x, y)
    fx, fy = mounts._to_floor(m, x - w / 2, y - d / 2)
    return {FRONT: fy + p.inner_depth / 2, BACK: p.inner_depth / 2 - fy,
            LEFT: fx + p.inner_width / 2, RIGHT: p.inner_width / 2 - fx}[wall]


@pytest.mark.parametrize("key", list(BOARD_SOCKETS))
def test_every_socket_has_an_opening_in_front_of_it(key):
    _check_sockets(templates.from_template(key), BOARD_SOCKETS[key], key)


EXAMPLE_SOCKETS = {"raspberry-pi-box": [PI3 + PI_SD, PI4 + PI_SD, PI5 + PI_SD],
                   "pi-zero-screwed-lid": [ZERO]}


@pytest.mark.parametrize("name", list(EXAMPLE_SOCKETS))
def test_example_boxes_have_openings_in_front_of_the_sockets(name):
    path = Path(__file__).parent.parent / "examples" / f"{name}.3dn00b"
    _check_sockets(project_io.load_project(path), EXAMPLE_SOCKETS[name], name)


def _check_sockets(p, variants, key):
    for m in p.mounts:
        for sockets in variants:
            for edge, along, height, width, tall, sticks_out in sockets:
                wall, u, v, hu, hv = _socket_on_wall(p, m, edge, along, height, width, tall)
                fits = any(h.surface == wall and h.kind == RECT
                           and abs(h.u - u) + hu <= h.width / 2 + 0.01
                           and abs(h.v - v) + hv <= h.height / 2 + 0.01 for h in p.holes)
                assert fits, f"{key}: {edge} socket at {along} mm ({wall} wall) has no opening"
                # The board must drop into the box without the socket catching on the wall,
                # and the socket mustn't sit so far in that a plug can't reach it.
                gap = _edge_gap(p, m, edge)
                assert gap >= sticks_out + 0.3, f"{key}: {edge} edge too close to the wall"
                assert gap - sticks_out <= 10, f"{key}: {edge} sockets too far from the wall"


# ---- printer and plastic -------------------------------------------------

from threedn00b import printers  # noqa: E402

MINI = printers.PRINTERS["prusa-mini"]


def test_parts_fit_turned_either_way():
    mk4 = printers.PRINTERS["prusa-mk4"]            # 250 × 210 × 220
    assert printers.fits((240, 200, 100), mk4)
    assert printers.fits((200, 240, 100), mk4)      # turned on the plate
    assert not printers.fits((240, 240, 100), mk4)
    assert not printers.fits((100, 100, 230), mk4)  # too tall
    assert not printers.fits((249, 100, 10), mk4)   # needs a little room at the edges


def test_two_parts_side_by_side():
    assert printers.fit_together([(80, 60, 40), (80, 60, 4)], MINI)
    assert printers.fit_together([(100, 170, 40), (60, 170, 4)], MINI)
    assert not printers.fit_together([(120, 170, 40), (120, 170, 4)], MINI)


def test_whole_lines_of_the_nozzle():
    assert printers.solid_lines(1.8, 0.4) == 2.0      # 4.5 lines: halfway goes up
    assert printers.solid_lines(1.7, 0.4) == 1.6
    assert printers.solid_lines(0.5, 0.4) == 0.8      # at least two lines
    assert printers.solid_lines(1.5, 0.6) == 1.8
    assert printers.lines(1.2, 0.4) == pytest.approx(3)


def test_grams_from_volume():
    assert printers.grams(10_000, "PLA") == pytest.approx(12.4)
    assert printers.grams(10_000, "ABS") < printers.grams(10_000, "PETG")


def test_part_too_big_for_the_printer():
    p = box_with_lid(width=200.0, depth=120.0)
    issues = validation.check(p, printer=MINI)
    big = [i for i in issues if "doesn't fit" in i.message]
    assert len(big) == 2 and all(i.level == validation.WARNING for i in big), messages(issues)
    assert "Prusa MINI+" in big[0].message
    assert not [i for i in validation.check(p) if "doesn't fit" in i.message]


def test_huge_box_warning_uses_the_printer():
    p = Project(width=320.0, depth=100.0, height=40.0)
    assert any("larger than most printers" in i.message for i in validation.check(p))
    xl = printers.PRINTERS["prusa-xl"]
    issues = validation.check(p, printer=xl)
    assert not any("printers" in i.message or "doesn't fit" in i.message for i in issues)


def test_box_and_lid_one_after_the_other():
    p = box_with_lid(width=170.0, depth=100.0)
    issues = validation.check(p, printer=MINI)
    together = [i for i in issues if "at the same time" in i.message]
    assert together and together[0].level == validation.INFO
    assert not any("doesn't fit" in i.message for i in issues)
    p.width = 80.0
    assert not any("at the same time" in i.message for i in validation.check(p, printer=MINI))


def test_walls_in_whole_lines_with_a_fix():
    p = box_with_lid(wall=1.8)
    issue = next(i for i in validation.check(p, printer=MINI) if "lines" in i.message)
    assert issue.level == validation.INFO and "4.5 lines" in issue.message
    assert issue.fix_values == {"wall": 2.0} and issue.fix_label == "Make them 2 mm"
    p.wall = 2.0
    assert not any("lines" in i.message for i in validation.check(p, printer=MINI))
    nozzle_06 = printers.Printer("printer", 220, 220, 250, 0.6)
    issue = next(i for i in validation.check(p, printer=nozzle_06) if "lines" in i.message)
    assert issue.fix_values == {"wall": 1.8}


def test_dividers_too_thin_for_a_big_nozzle():
    p = default_project(BOX)
    p.dividers.across = 2
    p.dividers.thickness = 1.2
    big = printers.Printer("printer", 220, 220, 250, 0.8)
    issue = next(i for i in validation.check(p, printer=big) if i.message.startswith("Dividers"))
    assert issue.level == validation.WARNING and "too thin" in issue.message
    assert issue.fix_values == {"dividers.thickness": 1.6}


# ---- fit test print ------------------------------------------------------

from manifold3d import CrossSection, Manifold  # noqa: E402
from threedn00b.model import VENT  # noqa: E402


def _height(m):
    b = m.bounding_box()
    return b[5] - b[2]


def _assert_printable(pieces):
    for name, m in pieces.items():
        assert geometry.is_valid_solid(m), name
        assert geometry.piece_count(m) == 1, name
        assert abs(m.bounding_box()[2]) < 1e-6, name        # on the plate


def test_fit_test_lid_and_low_openings():
    p = box_with_lid(holes=[Hole(FRONT, 8, 0, -8)])
    parts = geometry.build_parts(p)
    pieces = geometry.fit_test_parts(p, parts=parts)
    assert list(pieces) == ["box-openings", "box-top", "lid"]
    _assert_printable(pieces)
    assert _height(pieces["box-top"]) == pytest.approx(p.lid.lip_height + 3.0)
    assert _height(pieces["box-openings"]) == pytest.approx(8 + 2 * 2.0)
    # The lid keeps its edge and lip, not its middle.
    lid = parts.printable()["lid"]
    assert pieces["lid"].volume() < 0.6 * lid.volume()
    assert _height(pieces["lid"]) == pytest.approx(_height(lid))
    total = sum(m.volume() for m in pieces.values())
    assert total < 0.5 * sum(m.volume() for m in parts.printable().values())


def test_fit_test_pieces_close_together_are_one():
    p = box_with_lid(holes=[Hole(FRONT, 8, 0, 8)])      # just under the lid's lip
    pieces = geometry.fit_test_parts(p)
    assert list(pieces) == ["box", "lid"]
    _assert_printable(pieces)


def test_fit_test_choices():
    p = box_with_lid(holes=[Hole(FRONT, 8, 0, -8)])
    assert list(geometry.fit_test_parts(p, lid=False)) == ["box-openings"]
    assert list(geometry.fit_test_parts(p, openings=False)) == ["box-top", "lid"]
    p.holes = [Hole(FRONT, kind=VENT, u=0, v=0)]          # vents need no test
    assert geometry.fit_test_openings_band(p) is None
    p.lid.enabled = False
    assert geometry.fit_test_parts(p) == {}


@pytest.mark.parametrize("style", ["push", "snap", "screwed", "sliding"])
def test_fit_test_every_box_lid(style):
    p = box_with_lid()
    p.lid.style = style
    pieces = geometry.fit_test_parts(p)
    assert list(pieces) == ["box-top", "lid"]
    _assert_printable(pieces)


def test_fit_test_threaded_container():
    p = default_project(CYLINDER)
    p.lid.enabled, p.lid.style = True, "threaded"
    pieces = geometry.fit_test_parts(p)
    _assert_printable(pieces)
    assert _height(pieces["box-top"]) < 15


def test_fit_test_with_screw_posts_keeps_them_on_an_open_floor():
    p = templates.from_template("pi")
    parts = geometry.build_parts(p)
    pieces = geometry.fit_test_parts(p, lid=False, parts=parts)
    assert list(pieces) == ["box-openings"]
    piece = pieces["box-openings"]
    _assert_printable(pieces)
    floor = piece.slice(p.bottom / 2)
    whole_floor = parts.body.slice(p.bottom / 2)
    assert floor.area() < 0.6 * whole_floor.area()
    assert len(floor.decompose()) == 1
    # Every post still stands where it was, with floor under it.
    from threedn00b import mounts
    dx, dy = _shift(parts.body, piece)
    posts = piece.slice(p.bottom + 1.0)
    for m in p.mounts:
        screw = mounts.SCREWS[m.screw]
        middle = (screw.pilot + screw.post) / 4        # between the pilot hole and the outside
        for x, y in mounts.post_positions(m):
            spot = CrossSection.circle(0.3).translate([x + dx + middle, y + dy])
            full = spot.area()
            assert (posts ^ spot).area() > 0.99 * full and (floor ^ spot).area() > 0.99 * full


def _shift(body, piece):
    """How far a piece was moved sideways to centre it on the plate (compared to the body)."""
    b, q = body.bounding_box(), piece.bounding_box()
    return (q[0] + q[3]) / 2 - (b[0] + b[3]) / 2, (q[1] + q[4]) / 2 - (b[1] + b[4]) / 2


def test_screw_columns_are_joined_to_the_walls():
    p = box_with_lid()
    p.lid.style = "screwed"
    body = geometry.build_parts(p).body
    top = body ^ Manifold.cube([200, 200, 10]).translate([-100, -100, p.outer_height - 10])
    assert geometry.piece_count(top) == 1


@pytest.mark.parametrize("fmt", ["stl", "3mf"])
def test_export_fit_test(tmp_path, fmt):
    p = box_with_lid(name="Test box", holes=[Hole(FRONT, 8, 0, -8)])
    files = project_io.export_fit_test(p, tmp_path, fmt)
    if fmt == "3mf":
        assert [f.name for f in files] == ["test-box-fit-test.3mf"]
        assert [q["name"] for q in project_io.read_3mf(files[0])] == [
            "Test box fit test box-openings", "Test box fit test box-top", "Test box fit test lid"]
    else:
        assert [f.name for f in files] == ["test-box-fit-test-box-openings.stl",
                                           "test-box-fit-test-box-top.stl",
                                           "test-box-fit-test-lid.stl"]
        assert all(len(project_io.read_stl(f)) > 0 for f in files)


# ---- text labels ---------------------------------------------------------

from threedn00b import text  # noqa: E402
from threedn00b.model import (ENGRAVED, RAISED, Label, clamp_label,  # noqa: E402
                              label_half_extents)


def test_font_draws_european_letters():
    shape = text.outline("HEH", 10)
    x0, y0, x1, y1 = shape.bounds()
    assert y1 == pytest.approx(5, abs=0.05)              # capitals: 10 mm tall, centred
    assert y0 == pytest.approx(-5, abs=0.05)
    assert x0 == pytest.approx(-x1, abs=2.0)              # centred left to right
    assert len(text.outline("o", 10).decompose()) == 1    # a ring: one piece with a hole
    assert text.outline("o", 10).area() < text.outline("•", 10).area() * 3
    for word in ("Æøå", "Größe", "Žluťoučký", "€ 2,50", "⌀ 5 mm", "Ü"):
        assert text.missing_characters(word) == "", word
        assert text.outline(word, 8).area() > 0
    assert text.missing_characters("Hi 日本 ✓") == "日本"
    assert text.outline("   ", 8) is None
    # Accents sit above the capital height, tails below the baseline.
    assert text.text_size("Å", 10)[3] > 5.5 and text.text_size("g", 10)[1] < -5.5


def test_text_size_scales():
    w8 = text.text_size("Screws", 8)
    w16 = text.text_size("Screws", 16)
    assert (w16[2] - w16[0]) == pytest.approx(2 * (w8[2] - w8[0]), rel=1e-3)


@pytest.mark.parametrize("surface", [FRONT, BACK, LEFT, RIGHT, BOTTOM, LID])
@pytest.mark.parametrize("style", [RAISED, ENGRAVED])
def test_text_on_every_box_surface(surface, style):
    p = box_with_lid()
    plain = geometry.build_parts(p)
    p.labels = [Label("AB 12", surface, style, size=8, depth=0.6)]
    parts = geometry.build_parts(p)
    part = "lid" if surface == LID else "body"
    before, after = getattr(plain, part).volume(), getattr(parts, part).volume()
    letters = text.outline("AB 12", 8).area() * 0.6
    change = after - before if style == RAISED else before - after
    assert change == pytest.approx(letters, rel=0.03)
    assert geometry.is_valid_solid(getattr(parts, part))
    assert geometry.piece_count(getattr(parts, part)) == 1
    assert geometry.overlap_volume(parts.body, parts.lid) < 0.01


@pytest.mark.parametrize("style", [RAISED, ENGRAVED])
def test_text_wraps_round_the_container(style):
    p = default_project(CYLINDER)
    plain = geometry.build_parts(p).body
    p.labels = [Label("Coffee", SIDE, style, size=10, u=90)]
    body = geometry.build_parts(p).body
    assert geometry.is_valid_solid(body) and geometry.piece_count(body) == 1
    change = abs(body.volume() - plain.volume())
    assert change == pytest.approx(text.outline("Coffee", 10).area() * 0.6, rel=0.06)
    # It sits on the right-hand side (90°): raised text makes the container wider there.
    if style == RAISED:
        assert body.bounding_box()[3] == pytest.approx(p.outer_diameter / 2 + 0.6, abs=0.05)


def test_text_reads_the_right_way():
    """Not mirrored: the first letter is on the left as you look at the surface."""
    for surface, left in ((FRONT, (-1, 0)), (RIGHT, (0, -1)), (LID, (-1, 0)), (BOTTOM, (-1, 0))):
        p = box_with_lid()
        p.labels = [Label("L.", surface, RAISED, size=10)]        # tall on the left only
        piece = geometry.label_solid(p, p.labels[0])
        lo, hi = piece.bounding_box()[:3], piece.bounding_box()[3:]
        middle = [(lo[i] + hi[i]) / 2 for i in range(3)]
        tall = piece ^ Manifold.cube([400, 400, 400], True).translate(
            [middle[0] + 200 * left[0], middle[1] + 200 * left[1], 0] if left[0] or left[1] else [0, 0, 0])
        assert tall.volume() > 0.7 * piece.volume(), surface


def test_text_moves_with_the_shape():
    p = box_with_lid(labels=[Label("Hi", FRONT, u=5)])
    p.set_shape(CYLINDER)
    assert p.labels[0].surface == SIDE
    p.set_shape(BOX)
    assert p.labels[0].surface == FRONT


def test_text_round_trip(tmp_path):
    p = box_with_lid(labels=[Label("Tea & co", LID, ENGRAVED, size=9, depth=0.8, u=3, v=-2)])
    path = tmp_path / "t.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path).labels == p.labels
    data = project_io.to_dict(p)
    data["project"]["labels"][0]["style"] = "bubbly"
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)


def test_text_checks():
    p = box_with_lid()
    p.labels = [Label("Screws", FRONT)]
    assert not [i for i in validation.check(p) if i.label_id], messages(validation.check(p))
    p.labels = [Label("Much too long for this wall", FRONT)]
    issue = next(i for i in validation.check(p) if i.label_id)
    assert issue.level == validation.ERROR and "doesn't fit" in issue.message
    p.labels = [Label("Edge", FRONT, u=35)]
    issue = next(i for i in validation.check(p) if i.label_id)
    assert "over the edge" in issue.message and issue.fix == clamp_label(p, p.labels[0])
    p.labels = [Label("Tiny", FRONT, size=3)]
    issue = next(i for i in validation.check(p) if i.label_id)
    assert issue.level == validation.WARNING and issue.fix_values == {"size": 5.0}
    p.labels = [Label("Up", LID, RAISED)]
    issue = next(i for i in validation.check(p) if i.label_id)
    assert "upside down" in issue.message and issue.fix_values == {"style": ENGRAVED}
    p.labels = [Label("Deep", FRONT, ENGRAVED, depth=1.8)]
    issue = next(i for i in validation.check(p) if i.label_id)
    assert issue.level == validation.ERROR and issue.fix_values == {"depth": 0.6}
    p.labels = [Label("Lid", LID, ENGRAVED)]
    p.lid.enabled = False
    issue = next(i for i in validation.check(p) if i.label_id)
    assert issue.level == validation.ERROR and "lid is turned off" in issue.message


def test_text_running_into_holes_and_other_text():
    p = box_with_lid(holes=[Hole(FRONT, 8, 0, 0)])
    p.labels = [Label("Over", FRONT), Label("Hi", BACK), Label("Hi", BACK, u=2)]
    msgs = messages([i for i in validation.check(p) if i.label_id])
    assert "runs into Hole 1" in msgs and "runs into the text “Hi”" in msgs


def test_text_half_extents_and_clamp():
    label = Label("Wide text", FRONT, size=8)
    hu, hv = label_half_extents(label)
    assert hv == pytest.approx(4.3, abs=0.3) and hu > 20
    p = box_with_lid()
    label.u, label.v = 100, 100
    u, v = clamp_label(p, label)
    assert u + hu <= p.inner_width / 2 and v + hv < p.outer_height / 2


from threedn00b.model import CUT_THROUGH, label_thickness  # noqa: E402


def test_stencil_keeps_the_middles_of_letters():
    for word in ("O", "ABBA 08", "Æøå", "%@", "Hi"):
        shape = text.outline(word, 10)
        cut = text.stencil(shape, text.bridge_width(10))
        assert not [p for p in cut.to_polygons() if text._area(p) < 0], word   # no loose middles
        assert cut.area() <= shape.area() + 1e-6
    assert text.stencil(text.outline("Hi", 10), 1.2).area() == pytest.approx(
        text.outline("Hi", 10).area())                 # nothing to bridge
    assert text.bridge_width(8) == 1.2 and text.bridge_width(30) == 3.0


@pytest.mark.parametrize("shape, surface", [(BOX, FRONT), (BOX, LID), (BOX, BOTTOM),
                                            (CYLINDER, SIDE)])
def test_text_cut_right_through(shape, surface):
    p = default_project(shape)
    p.lid.enabled = True
    plain = geometry.build_parts(p)
    p.labels = [Label("BOB 80", surface, CUT_THROUGH, size=9, depth=0.2)]   # depth ignored
    parts = geometry.build_parts(p)
    part = "lid" if surface == LID else "body"
    solid = getattr(parts, part)
    assert geometry.is_valid_solid(solid) and geometry.piece_count(solid) == 1
    removed = getattr(plain, part).volume() - solid.volume()
    letters = text.stencil(text.outline("BOB 80", 9), text.bridge_width(9)).area()
    expected = letters * label_thickness(p, surface)
    assert removed == pytest.approx(expected, rel=0.06 if surface == SIDE else 0.01)
    assert not validation.has_errors(validation.check(p, parts))


def test_cut_through_text_round_trip_and_checks(tmp_path):
    p = box_with_lid(labels=[Label("Hole", LID, CUT_THROUGH)])
    path = tmp_path / "t.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path).labels[0].style == CUT_THROUGH
    issues = [i for i in validation.check(p) if i.label_id]
    assert issues == []                                # no "raised" or "too deep" warnings
    p.labels = [Label("BIG", FRONT, CUT_THROUGH, size=24)]
    assert any("bridges" in i.message for i in validation.check(p) if i.label_id)



def test_pi5_hat_case_has_room_for_the_hat():
    """M.2 HAT+ / AI HAT+ product briefs: 16 mm spacers, and a flat cable looping 5 mm out
    past the Pi 5's SD card edge."""
    from threedn00b.model import lid_ceiling
    p = templates.from_template("pi5-hat")
    m = p.mounts[0]
    assert _edge_gap(p, m, "left") >= 5.5
    hat_top = mounts.board_bottom(p, m) + mounts.BOARD_THICKNESS + 16.0 + 1.6
    assert lid_ceiling(p) - hat_top >= 6.0                 # header pins and an SSD on top
    assert not validation.has_errors(validation.check(p))


def test_board_names_say_what_they_fit():
    assert "Pico 2 W" in mounts.BOARDS["pico"].name
    assert "R4" in mounts.BOARDS["uno"].name and "Giga" in mounts.BOARDS["mega"].name
    nano = mounts.BOARDS["nano"]
    assert nano.size == (43.18, 17.78) and nano.screw == "M1.6"
    xs = sorted({round(x, 2) for x, _ in nano.holes})
    ys = sorted({round(y, 2) for _, y in nano.holes})
    assert xs[1] - xs[0] == pytest.approx(40.64) and ys[1] - ys[0] == pytest.approx(15.24)


# ---- cable notches ---------------------------------------------------------

from threedn00b.model import (NOTCH, fix_notches, keyhole_openings, keyhole_spacing,  # noqa: E402
                              lid_column_radius, notch_v, post_diameter, side_frame,
                              surface_frame, tab_sizes)


def _cable_passes(p, parts, surface, u, z):
    """Is there a free path for a cable straight through the wall (and the lid) here?"""
    c, n, r, _ = side_frame(p, u) if surface == SIDE else surface_frame(p, surface)
    point = np.array(c) + (np.array(r) * u if surface != SIDE else 0)
    start = list(np.array([point[0], point[1], z]) + np.array(n) * 5)
    end = list(np.array([point[0], point[1], z]) - np.array(n) * 12)
    hits = parts.body.ray_cast(start, end)
    if parts.lid is not None:
        hits = hits + parts.lid.ray_cast(start, end)
    return not hits


@pytest.mark.parametrize("style", [None, "push", "snap", "screwed"])
def test_cable_notch_lets_a_cable_out_with_the_lid_on(style):
    p = default_project(BOX)
    p.lid.enabled = style is not None
    if style:
        p.lid.style = style
    p.holes = [Hole(FRONT, kind=NOTCH, width=7, height=9, u=10)]
    fix_notches(p)
    parts = geometry.build_parts(p)
    assert _cable_passes(p, parts, FRONT, 10, p.outer_height - 2.0)      # through any lip too
    assert not _cable_passes(p, parts, FRONT, 10, p.outer_height - 12.0)  # below the notch
    assert geometry.piece_count(parts.body) == 1
    if parts.lid is not None:
        assert geometry.piece_count(parts.lid) == 1
        assert geometry.overlap_volume(parts.body, parts.lid) < 0.01
    issues = validation.check(p, parts)
    assert not [i for i in issues if i.hole_id and i.level != "info"], messages(issues)


def test_cable_notch_on_a_round_container():
    p = default_project(CYLINDER)
    p.lid.enabled = True
    p.holes = [Hole(SIDE, kind=NOTCH, width=6, height=8, u=30)]
    fix_notches(p)
    parts = geometry.build_parts(p)
    assert _cable_passes(p, parts, SIDE, 30, p.outer_height - 2.0)
    assert not validation.has_errors(validation.check(p, parts))


def test_cable_notch_stays_at_the_top():
    p = box_with_lid(holes=[Hole(FRONT, kind=NOTCH, width=7, height=9)])
    fix_notches(p)
    assert p.holes[0].v == pytest.approx(p.outer_height / 2 - 4.5)
    p.height = 60.0
    data = project_io.to_dict(p)
    assert project_io.from_dict(data).holes[0].v == pytest.approx(notch_v(p, p.holes[0]))
    hole = p.holes[0]
    hole.u, hole.v = 100.0, -10.0                      # dragged: it slides, but stays on top
    u, v = clamp_hole(p, hole)
    assert v == pytest.approx(notch_v(p, hole)) and u < p.inner_width / 2


def test_cable_notch_checks():
    p = box_with_lid()
    p.lid.style = "sliding"
    p.holes = [Hole(FRONT, kind=NOTCH, width=7, height=9)]
    fix_notches(p)
    assert any("sliding lid" in i.message for i in validation.check(p) if i.level == "error")
    p.lid.style = "push"
    p.holes[0].height = 5.0                            # shallower than wide
    fix_notches(p)
    assert any("less deep than it is wide" in i.message for i in validation.check(p))
    p.holes[0].height = 9.0
    p.lid.opening, p.lid.opening_side = "notch", FRONT
    fix_notches(p)
    assert any("finger notch" in i.message for i in validation.check(p))
    p.holes[0].surface = BOTTOM
    assert any("goes in the top of a wall" in i.message for i in validation.check(p))
    c = default_project(CYLINDER)
    c.lid.enabled, c.lid.style = True, "threaded"
    c.holes = [Hole(SIDE, kind=NOTCH, width=6, height=8)]
    fix_notches(c)
    assert any("thread" in i.message for i in validation.check(c) if i.level == "error")


def test_fit_test_reaches_the_cable_notch():
    p = box_with_lid(holes=[Hole(FRONT, kind=NOTCH, width=7, height=9)])
    fix_notches(p)
    band = geometry.fit_test_openings_band(p)
    assert band[1] == pytest.approx(p.outer_height)


# ---- fixing it in place ----------------------------------------------------

def test_screw_tabs():
    p = box_with_lid()
    plain = geometry.build_parts(p).body
    p.fixing.tabs = True
    body = geometry.build_parts(p).body
    t = tab_sizes(p)
    b = body.bounding_box()
    assert b[0] == pytest.approx(-p.outer_width / 2 - t.reach) and b[3] == pytest.approx(
        p.outer_width / 2 + t.reach)
    assert geometry.is_valid_solid(body) and geometry.piece_count(body) == 1
    assert body.volume() > plain.volume()
    x = p.outer_width / 2 + t.hole_from_wall                 # a screw goes down through it
    assert not body.ray_cast([x, 0.0, 10.0], [x, 0.0, -5.0])
    assert body.ray_cast([x + t.hole, 0.0, 10.0], [x + t.hole, 0.0, -5.0])   # the tab itself
    issues = validation.check(p)
    assert any("screw tabs take 4 mm screws" in i.message for i in issues)


def test_keyhole_slots():
    p = box_with_lid()
    p.fixing.keyholes = True
    body = geometry.build_parts(p).body
    holes = keyhole_openings(p)
    assert len(holes) == 4                                  # two keyholes: hole + slot each
    spacing = keyhole_spacing(p)
    assert spacing > 40
    for hole in holes[::2]:                                 # the round part
        z = p.outer_height / 2 + hole.v
        x = -hole.u                                          # the back wall's u runs right to left
        assert not body.ray_cast([x, p.outer_depth / 2 + 3, z], [x, p.outer_depth / 2 - 5, z])
        z_slot = z + hole.diameter / 2 + 3.0
        assert not body.ray_cast([x, p.outer_depth / 2 + 3, z_slot], [x, p.outer_depth / 2 - 5, z_slot])
    assert geometry.piece_count(body) == 1
    issues = validation.check(p)
    assert any(f"{spacing:.1f}".rstrip("0").rstrip(".") + " mm apart" in i.message for i in issues)
    p.fixing.keyhole_spacing = 200.0
    issue = next(i for i in validation.check(p) if "only has room" in i.message)
    assert issue.fix_values == {"fixing.keyhole_spacing": round(spacing, 1)}


def test_keyholes_on_a_round_container_stay_near_the_back():
    p = default_project(CYLINDER)
    p.fixing.keyholes = True
    us = [h.u for h in keyhole_openings(p)]
    assert all(abs(u - 180.0) <= 20.0 + 1e-6 for u in us)
    a, b = us[0], us[2]
    r = p.outer_diameter / 2
    chord = 2 * r * math.sin(math.radians(abs(b - a) / 2))
    assert chord == pytest.approx(keyhole_spacing(p))      # straight across, like the screws


def test_too_low_for_keyholes():
    p = Project(height=14.0)
    p.fixing.keyholes = True
    assert any("too low for keyhole" in i.message for i in validation.check(p))


def test_fixing_round_trip():
    p = box_with_lid()
    p.fixing.tabs, p.fixing.keyholes, p.fixing.screw, p.fixing.keyhole_spacing = True, True, 5.0, 50.0
    assert project_io.from_dict(project_io.to_dict(p)).fixing == p.fixing


# ---- heat-set inserts --------------------------------------------------------

def test_heat_set_inserts_in_posts():
    p = templates.from_template("pi")
    m = p.mounts[0]
    normal = mounts.post_radius(m)
    m.inserts = True
    assert mounts.post_radius(m) == pytest.approx(post_diameter("M2.5", True) / 2)
    assert mounts.post_radius(m) > normal
    body = geometry.build_parts(p).body
    assert geometry.piece_count(body) == 1
    x, y = mounts.post_positions(m)[0]
    top = p.bottom + m.length
    # Just inside the insert's hole (3.6 mm): open near the top, not near the floor.
    spot = x + 1.6
    assert not body.ray_cast([spot, y, top + 1], [spot, y, top - 3])
    hits = body.ray_cast([spot, y, top - 1], [spot, y, p.bottom - 1])      # down the hole
    assert hits and hits[0].position[2] == pytest.approx(top - 5.0, abs=0.05)   # 5 mm deep
    assert any("soldering iron" in i.message for i in validation.check(p))


def test_heat_set_insert_checks():
    p = default_project(BOX)
    p.mounts = [mounts.new_mount(p, "nano")]
    p.mounts[0].inserts = True                          # M1.6: no inserts that small
    assert any("no heat-set inserts for M1.6" in i.message for i in validation.check(p))
    q = templates.from_template("pi")
    q.mounts[0].inserts, q.mounts[0].length = True, 4.0
    assert any("too short for M2.5 heat-set inserts" in i.message for i in validation.check(q))


def test_heat_set_inserts_for_lid_screws():
    p = box_with_lid()
    p.lid.style = "screwed"
    plain_r = lid_column_radius(p)
    p.lid.inserts = True
    assert lid_column_radius(p) > plain_r
    parts = geometry.build_parts(p)
    assert geometry.piece_count(parts.body) == 1 and geometry.overlap_volume(parts.body, parts.lid) < 0.01
    msg = messages(validation.check(p, parts))
    assert "into heat-set inserts" in msg


# ---- boards without screw holes --------------------------------------------------

def _block(m, x0, y0, x1, y1, z0, z1):
    """A box over the board area (x0..x1, y0..y1 from its lower-left corner), z0..z1."""
    from manifold3d import Manifold
    corners = [templates._floor_point(m, x, y) for x, y in ((x0, y0), (x1, y1))]
    (ax, ay), (bx, by) = corners
    lo_x, hi_x, lo_y, hi_y = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
    return Manifold.cube([hi_x - lo_x, hi_y - lo_y, z1 - z0]).translate([lo_x, lo_y, z0])


@pytest.mark.parametrize("rotation", [0, 90])
def test_esp32_s3_rests_on_supports_clear_of_its_parts(rotation):
    """The DevKitC-1 (no screw holes) rests on its supports, the guides hold its corners,
    and nothing printed is where its sockets, antenna or pin headers are."""
    p = templates.from_template("esp32-s3")
    m = p.mounts[0]
    if rotation:                                   # USB end at the front
        p.width, p.depth, p.holes = p.depth, p.width, []
        m.rotation, (m.u, m.v) = 90, (0.0, m.u)
    body = geometry.build_body(p)
    assert geometry.piece_count(body) == 1
    low = mounts.board_bottom(p, m)
    top = low + mounts.BOARD_THICKNESS
    board = _block(m, 0, 0, 62.87, 25.4, low, top)
    assert geometry.overlap_volume(board, body) == 0
    # Each support is right under the board, and the board can't slide: the guides are
    # within 0.5 mm of each edge, near each corner, and reach 2 mm above the board.
    for x, y in mounts.post_positions(m):
        assert not body.ray_cast([x, y, low + 0.01], [x, y, low + 5])
        hit = body.ray_cast([x, y, low + 0.5], [x, y, low - 0.5])
        assert hit and hit[0].position[2] == pytest.approx(low, abs=0.02)
    for x, y, dx, dy in ((-0.5, 1.0, 1, 0), (2.0, -0.5, 0, 1), (63.37, 1.0, -1, 0),
                         (2.0, 25.9, 0, -1), (-0.5, 24.4, 1, 0), (60.0, 25.9, 0, -1)):
        fx, fy = templates._floor_point(m, x - 0.05 * dx, y - 0.05 * dy)
        hit = body.ray_cast([fx, fy, top + 3], [fx, fy, top - 1])
        assert hit and hit[0].position[2] == pytest.approx(top + 2.0, abs=0.02), (x, y)
        gx, gy = templates._floor_point(m, x + 0.1 * dx, y + 0.1 * dy)
        assert not body.ray_cast([gx, gy, top + 3], [gx, gy, top - 1]), (x, y)    # room
    # The micro USB sockets (8.2 mm wide, 0.87 mm out), the antenna (6.28 mm past the far
    # end) and the pin headers (plastic and pins, 8.5 mm below the board).
    for y in (6.0, 19.4):
        assert geometry.overlap_volume(_block(m, -0.87, y - 4.1, 5, y + 4.1, top, top + 3), body) == 0
    assert geometry.overlap_volume(_block(m, 62, 3.65, 62.87 + 6.28, 21.65, top, top + 3.2), body) == 0
    for y in (1.27, 25.4 - 1.27):
        header = _block(m, 6.44, y - 1.53, 62.82, y + 1.53, low - 8.5, low)
        assert geometry.overlap_volume(header, body) == 0


def test_boards_without_screw_holes():
    p = default_project(BOX)
    p.width, p.depth, p.height = 100.0, 60.0, 40.0
    m = mounts.new_mount(p, "esp32-s3")
    m.length = 10.0
    p.mounts = [m]
    assert mounts.has_guides(m) and not mounts.has_guides(Mount(board="nano"))
    assert mounts.post_radius(m) == mounts.SUPPORT_DIAMETER / 2
    # The area it takes up includes the guides, so it is kept further from the walls.
    hx, hy = mounts.half_extents(m)
    assert (hx, hy) == pytest.approx((62.87 / 2 + mounts.GUIDE_OUT, 25.4 / 2 + mounts.GUIDE_OUT))
    assert len(mounts.guide_shapes(m)) == 8
    parts = geometry.build_parts(p)
    assert geometry.piece_count(parts.body) == 1
    x, y = mounts.post_positions(m)[0]
    # Solid supports: no screw hole down the middle.
    top = p.bottom + m.length
    hit = parts.body.ray_cast([x, y, top + 1], [x, y, p.bottom - 1])
    assert hit and hit[0].position[2] == pytest.approx(top, abs=0.02)
    assert not [i for i in validation.check(p, parts) if i.level != "info"]
    # Inserts and screw sizes don't apply.
    m.inserts, m.screw = True, "M1"
    assert not [i for i in validation.check(p) if i.level != "info"]
    m.inserts, m.screw = False, "M3"
    # Against the wall: the guides touch it.
    m.u = p.inner_width / 2 - hx - 0.5
    msg = messages(validation.check(p))
    assert "the corner guides touch the wall" in msg
    # Another board can't sit under it.
    m.u = 0.0
    under = mounts.new_mount(p, "pico")
    under.length = 3.0
    p.mounts.append(under)
    m.length = 20.0
    assert "can't sit above" in messages(validation.check(p))


def test_fit_test_keeps_the_guides_on_the_floor():
    p = templates.from_template("esp32-s3")
    p.height = 60.0                            # the lid's band is a piece of its own
    pieces = geometry.fit_test_parts(p)
    assert "box-openings" in pieces
    test = pieces["box-openings"]
    assert geometry.piece_count(test) == 1
    # The guides are in it, whole (it was only moved to the middle of the plate).
    b = geometry.build_body(p).bounding_box()
    guide = geometry.guide_solid(p, p.mounts[0]).translate([-(b[0] + b[3]) / 2, -(b[1] + b[4]) / 2, 0])
    assert geometry.overlap_volume(guide, test) == pytest.approx(guide.volume(), rel=0.01)


def test_orange_pi_zero3_case_is_set_up_for_measuring():
    """Orange Pi's manual gives the size and the 3 mm holes only: the case uses the custom
    board, sized to it, and one opening along the socket edge."""
    p = templates.from_template("orange-pi-zero3")
    m = p.mounts[0]
    assert mounts.is_custom(m) and mounts.holes_on_board(m)
    assert (m.board_width, m.board_depth, m.screw) == (55.0, 50.0, "M2.5")
    assert "measure" in templates.TEMPLATES["orange-pi-zero3"].description
    # The opening spans the front (socket) edge, from below the board's top to above an
    # Ethernet socket's 13.5 mm, and the edge is close enough to the wall for the plugs.
    top = mounts.board_bottom(p, m) + mounts.BOARD_THICKNESS
    opening = next(h for h in p.holes if h.surface == FRONT)
    z0 = p.outer_height / 2 + opening.v - opening.height / 2
    assert z0 <= top - 1.5 and z0 + opening.height >= top + 14.0
    assert opening.width >= 55.0 - 6.0 - 1e-9 and abs(opening.u - m.u) < 1e-9
    assert 1.0 <= _edge_gap(p, m, "front") <= 5.0


# ---- lids held by magnets ---------------------------------------------------

from threedn00b.model import (MAGNET_SIZES, MAGNETS, has_finger_notch, has_lid_tab,  # noqa: E402
                              magnet_lid_thickness, magnet_pocket)


def magnet_box(shape=BOX, **kw):
    p = default_project(shape)
    p.lid.enabled, p.lid.style = True, MAGNETS
    for k, v in kw.items():
        setattr(p.lid, k, v)
    p.lid.thickness = max(p.lid.thickness, magnet_lid_thickness(p))
    return p


@pytest.mark.parametrize("shape,magnet", [(BOX, "6x3"), (BOX, "10x2"), (CYLINDER, "8x3")])
def test_magnet_lid_has_matching_pockets(shape, magnet):
    p = magnet_box(shape, magnet=magnet)
    parts = geometry.build_parts(p)
    body, lid = parts.body, parts.lid
    for solid in (body, lid):
        assert geometry.piece_count(solid) == 1 and _edges_shared_twice(solid)
    assert geometry.overlap_volume(body, lid) < 1e-6
    assert lid.bounding_box()[2] == pytest.approx(p.outer_height)        # flat: no lip
    h = p.outer_height
    d, depth = magnet_pocket(p)
    m = MAGNET_SIZES[magnet]
    assert (d, depth) == pytest.approx((m.diameter + 0.3, m.thickness + 0.2))
    positions = lid_column_positions(p)
    assert len(positions) == 4
    for x, y in positions:
        # A pocket in the top of each column, as wide and deep as the magnet needs ...
        down = body.ray_cast([x, y, h + 5], [x, y, -5])[0].position[2]
        assert down == pytest.approx(h - depth, abs=0.01)
        edge = x + (d / 2 - 0.1) * (1 if x < 0 else -1)          # just inside the pocket's rim
        assert body.ray_cast([edge, y, h + 5], [edge, y, -5])[0].position[2] == pytest.approx(h - depth, abs=0.05)
        rim = x + (d / 2 + 0.2) * (1 if x < 0 else -1)           # the column around it
        assert body.ray_cast([rim, y, h + 5], [rim, y, -5])[0].position[2] == pytest.approx(h, abs=0.01)
        # ... and one right above it in the lid, with plastic left over it.
        up = lid.ray_cast([x, y, h - 1], [x, y, h + 20])[0].position[2]
        assert up == pytest.approx(h + depth, abs=0.01)
        assert p.lid.thickness - depth >= 0.8 - 1e-9
    assert not validation.has_errors(validation.check(p, parts))


def test_magnet_lid_checks():
    p = default_project(BOX)
    p.lid.enabled, p.lid.style, p.lid.magnet, p.lid.thickness = True, MAGNETS, "8x3", 2.0
    issue = next(i for i in validation.check(p) if "too thin for 8 × 3 mm magnets" in i.message)
    assert issue.level == "error" and issue.fix_values == {"lid.thickness": 4.0}
    p.lid.thickness = 4.0
    issues = validation.check(p)
    assert not validation.has_errors(issues)
    assert any("8 round magnets of 8 × 3 mm" in i.message for i in issues)
    small = magnet_box(magnet="12x3")
    small.width = small.depth = 30.0                 # 26 mm inside; columns need 32
    assert any("too small for the corner columns" in i.message for i in validation.check(small))
    shallow = magnet_box(magnet="10x3")
    shallow.height = 6.0                             # 4 mm inside for a 3.2 mm pocket
    assert any("too shallow" in i.message for i in validation.check(shallow))


def test_magnet_lid_conflicts():
    p = magnet_box()
    x, y = lid_column_positions(p)[0]
    p.labels = [Label(text="AB", surface=LID, style=CUT_THROUGH, size=6, u=x + 3, v=y + 3)]
    assert "over a magnet's pocket" in messages(validation.check(p))
    p.labels[0].style = RAISED
    assert "over a magnet's pocket" not in messages(validation.check(p))
    p.labels = []
    p.holes = [Hole(LID, 4, x + 4, y + 4)]
    assert "too close to a pocket in the lid" in messages(validation.check(p))
    p.holes = [Hole(FRONT, 6, x + 3.0, 0)]           # where the column meets the front wall
    issue = next(i for i in validation.check(p) if i.hole_id)
    assert "magnet column" in issue.message


def test_magnet_lid_can_have_a_tab_and_notch():
    p = magnet_box()
    plain = geometry.build_lid(p).bounding_box()
    p.lid.opening = "both"
    assert has_lid_tab(p) and has_finger_notch(p)
    with_tab = geometry.build_lid(p).bounding_box()
    assert with_tab[1] < plain[1] - 4.0                     # the tab sticks out at the front
    body = geometry.build_body(p)
    front = -p.outer_depth / 2 + p.wall / 2
    hit = body.ray_cast([0, front, p.outer_height + 5], [0, front, 0])[0].position[2]
    assert hit < p.outer_height - 2.0                       # the notch in the wall's top
    assert not validation.has_errors(validation.check(p))


def test_magnet_lid_round_trip(tmp_path):
    p = magnet_box(magnet="10x3")
    path = tmp_path / "magnets.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    assert data["version"] >= 18
    data["project"]["lid"]["magnet"] = "7x7"
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)


# ---- posts under the lid ----------------------------------------------------------

from threedn00b import picking  # noqa: E402
from threedn00b.model import PUSH_ON, SCREWED as SCREWED_LID  # noqa: E402


def posts_lid_box(**kw):
    p = default_project(BOX)
    p.width, p.depth, p.height = 110.0, 80.0, 60.0
    p.lid.enabled = True
    for k, v in kw.items():
        setattr(p.lid, k, v)
    return p


@pytest.mark.parametrize("style", [PUSH_ON, SCREWED_LID, MAGNETS])
def test_posts_hang_under_the_lid(style):
    p = posts_lid_box(style=style)
    if style == MAGNETS:
        p.lid.thickness = magnet_lid_thickness(p)
    m = mounts.new_mount(p, "rpi-zero", LID)
    m.length = 6.0
    p.mounts = [m]
    assert not [i.message for i in validation.check(p) if i.level != "info"]
    parts = geometry.build_parts(p)
    assert geometry.piece_count(parts.lid) == 1 and geometry.piece_count(parts.body) == 1
    h = p.outer_height
    r = mounts.post_radius(m)
    for x, y in mounts.post_positions(m):
        # The post reaches 6 mm down from the lid, its screw hole stops at the lid ...
        ring = x + (r - 0.4)
        hit = parts.lid.ray_cast([ring, y, -5], [ring, y, h + 20])
        assert hit[0].position[2] == pytest.approx(h - 6.0, abs=0.02)
        hit = parts.lid.ray_cast([x, y, -5], [x, y, h + 20])
        assert hit[0].position[2] == pytest.approx(h, abs=0.02)
        # ... and nothing of it is in the box.
        assert not parts.body.ray_cast([ring, y, p.bottom + 0.5], [ring, y, h - 0.5])
    assert mounts.board_top(p, m) == pytest.approx(h - 6.0)
    assert mounts.reach(p, m) == pytest.approx((h - 6.0 - 1.6 - 4.0, h))


def test_posts_under_the_lid_checks():
    p = posts_lid_box()
    m = mounts.new_mount(p, "rpi-zero", LID)
    p.mounts = [m]
    p.lid.enabled = False
    assert "but there's no lid" in messages(validation.check(p))
    p.lid.enabled, p.lid.style = True, "sliding"
    assert "stop it from sliding in" in messages(validation.check(p))
    p.lid.style = PUSH_ON
    m.length = 54.0                                   # board and parts down to the floor
    assert "reach down to the floor" in messages(validation.check(p))
    m.length = 6.0
    m.u = p.inner_width / 2 - 65 / 2 - 1.0            # in the lid's lip
    issue = next(i for i in validation.check(p) if i.mount_id)
    assert "lid's lip" in issue.message and issue.fix is not None
    m.u, m.v = issue.fix
    assert not validation.has_errors(validation.check(p))
    esp = mounts.new_mount(p, "esp32-s3", LID)        # no screw holes: it would fall off
    p.mounts = [esp]
    assert "can't hang under the lid" in messages(validation.check(p))


def test_board_under_the_lid_and_board_on_the_floor():
    p = posts_lid_box()
    top = mounts.new_mount(p, "rpi-zero", LID)
    floor = mounts.new_mount(p, "rpi-zero")
    top.length, floor.length = 5.0, 45.0              # lid board's parts down to 49.4, floor's up to 52.6
    p.mounts = [top, floor]
    assert "would run into" in messages(validation.check(p))
    floor.length = 5.0                                 # now 37 mm apart
    issues = validation.check(p)
    assert not validation.has_errors(issues)
    low, _ = mounts.reach(p, top)
    _, high = mounts.reach(p, floor)
    assert low - high > mounts.STACK_AIR


def test_two_sets_under_the_lid():
    p = posts_lid_box()
    near = mounts.new_mount(p, "pico", LID)           # the Zero's posts are beside the Pico
    far = mounts.new_mount(p, "rpi-zero", LID)
    near.length, far.length = 4.0, 8.0                 # the Zero hangs 2.4 mm below the Pico
    p.mounts = [near, far]
    msg = messages(validation.check(p))
    assert "hangs only" in msg and "below" in msg
    far.length = 12.0
    assert not validation.has_errors(validation.check(p))


def test_fans_on_the_floor_and_under_the_lid():
    spacing = {"fan17": 13.5, "fan25": 20.0, "fan30": 24.0, "fan40": 32.0, "fan50": 40.0,
               "fan60": 50.0, "fan80": 71.5, "fan92": 82.5, "fan120": 105.0}
    assert sorted(k for k, b in mounts.BOARDS.items() if b.fan) == sorted([*spacing, "custom-fan"])
    for key, apart in spacing.items():
        xs = sorted({round(x, 3) for x, _ in mounts.BOARDS[key].holes})
        assert xs[1] - xs[0] == pytest.approx(apart)
    p = posts_lid_box()
    fan = mounts.new_mount(p, "fan40", LID)
    fan.length = 3.0
    floor_fan = mounts.new_mount(p, "fan30")
    floor_fan.u, floor_fan.length = -30.0, 3.0
    fan.u = 25.0
    p.mounts = [fan, floor_fan]
    issues = validation.check(p)
    assert not validation.has_errors(issues)
    assert "opening of 36 mm" in messages(issues)
    assert mounts.fan_opening(fan) == 36.0 and mounts.max_screw_length(fan) == 12.5
    parts = geometry.build_parts(p)
    h = p.outer_height
    # Air goes through the lid over the fan, and through the floor under the floor fan.
    assert not parts.lid.ray_cast([fan.u, fan.v, h + 10], [fan.u, fan.v, h - 1])
    assert not parts.body.ray_cast([floor_fan.u, floor_fan.v, -5], [floor_fan.u, floor_fan.v, 5])
    edge = fan.u + 18.0 + 0.6                          # just outside the opening: lid
    assert parts.lid.ray_cast([edge, fan.v, h + 10], [edge, fan.v, h - 1])
    assert geometry.piece_count(parts.lid) == 1 and geometry.piece_count(parts.body) == 1


def test_lid_posts_save_and_load(tmp_path):
    p = posts_lid_box()
    p.mounts = [mounts.new_mount(p, "rpi-zero", LID)]
    path = tmp_path / "lid-posts.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p
    data = project_io.to_dict(p)
    assert data["version"] >= 19
    data["project"]["mounts"][0]["surface"] = "wall"
    with pytest.raises(project_io.ProjectFileError):
        project_io.from_dict(data)


def test_lid_posts_are_not_in_the_floor_test_piece():
    p = posts_lid_box()
    m = mounts.new_mount(p, "rpi-zero", LID)
    p.mounts = [m]
    assert geometry.fit_test_openings_band(p) is None        # nothing on the floor to test


def test_grabbing_posts_under_the_lid():
    p = posts_lid_box()
    m = mounts.new_mount(p, "rpi-zero", LID)
    m.length = 6.0
    p.mounts = [m]
    offset = 20.0                                       # the lid is shown lifted this much
    z = p.outer_height - 6.0 + offset
    hit = picking.mount_plane_hit(p, m, (m.u, m.v, z + 50), (0.0, 0.0, -1.0), offset)
    assert hit[0] == pytest.approx(50.0)
    assert picking.mount_under_ray(p, (m.u, m.v, z + 50), (0.0, 0.0, -1.0), None, offset) is m
    assert picking.mount_under_ray(p, (m.u, m.v, z + 50), (0.0, 0.0, -1.0), None, offset,
                                   lid_visible=False) is None


# ---- cable notches in dividers ----------------------------------------------------

from threedn00b.model import (divider_place, divider_surfaces, hole_surfaces,  # noqa: E402
                              is_divider_surface, surface_label)


def tray_with_notch(surface="divider-x1", u=20.0, width=6.0, depth=8.0):
    p = default_project("tray")                        # 3 x 2 compartments, 25 mm tall
    hole = Hole(surface=surface, kind=NOTCH, width=width, height=depth, u=u)
    hole.v = notch_v(p, hole)
    p.holes = [hole]
    return p, hole


def test_divider_surfaces_and_names():
    p = default_project("tray")
    assert divider_surfaces(p) == ["divider-x1", "divider-x2", "divider-y1"]
    assert surface_label(p, "divider-y1") == "Side-to-side divider 1"
    p.dividers.deep = 1
    assert surface_label(p, "divider-x2") == "Divider 2 (between compartments 2 and 3)"
    assert divider_place(p, "divider-y1") is None and is_divider_surface("divider-y1")
    assert set(hole_surfaces(p)) == set(p.surfaces()) | {"divider-x1", "divider-x2"}


@pytest.mark.parametrize("surface,u", [("divider-x1", 20.0), ("divider-y1", -40.0)])
def test_divider_notch_cuts_down_from_the_top(surface, u):
    p, hole = tray_with_notch(surface, u)
    assert not [i.message for i in validation.check(p) if i.level != "info"]
    body = geometry.build_body(p)
    assert geometry.piece_count(body) == 1
    axis, at = divider_place(p, surface)
    top = divider_top(p)

    def floor_of_notch(along):
        x, y = (at, along) if axis == "x" else (along, at)
        return body.ray_cast([x, y, top + 10], [x, y, 0])[0].position[2]
    assert floor_of_notch(u) == pytest.approx(top - 8.0, abs=0.02)        # 8 mm deep
    assert floor_of_notch(u + 2.0) > top - 8.0 + 0.3                     # round bottom
    assert floor_of_notch(u + 4.0) == pytest.approx(top, abs=0.02)        # 6 mm wide


def test_divider_notch_checks():
    p, hole = tray_with_notch(u=0.0)                   # where the side-to-side divider crosses
    issue = next(i for i in validation.check(p) if i.hole_id)
    assert "another divider crosses" in issue.message and issue.fix is not None
    hole.u, hole.v = issue.fix
    assert not [i for i in validation.check(p) if i.hole_id]
    hole.height = 30.0                                 # deeper than the divider is tall
    assert "doesn't fit in front-to-back divider 1" in messages(validation.check(p))
    hole.height = 8.0
    hole.u = 46.0                                      # the wall is at 48.4
    assert "runs off the end" in messages(validation.check(p))
    p.dividers.across = 1                              # that divider is gone
    assert "isn't there any more" in messages(validation.check(p))


def test_divider_notch_follows_the_divider_top():
    p, hole = tray_with_notch()
    p.dividers.height = 15.0
    fix_notches(p)
    assert p.outer_height / 2 + hole.v + hole.height / 2 == pytest.approx(p.bottom + 15.0)
    body = geometry.build_body(p)
    _, at = divider_place(p, "divider-x1")
    assert body.ray_cast([at, hole.u, 40], [at, hole.u, 0])[0].position[2] == pytest.approx(
        p.bottom + 15.0 - 8.0, abs=0.02)


def test_double_click_on_a_divider():
    p = default_project("tray")
    _, at = divider_place(p, "divider-x1")
    t = p.dividers.thickness
    found = picking.surface_at(p, (at + t / 2, 10.0, 15.0), (1.0, 0.0, 0.0), "body")
    assert found == ("divider-x1", 10.0, 15.0 - p.outer_height / 2)
    _, y = divider_place(p, "divider-y1")
    found = picking.surface_at(p, (-30.0, y - t / 2, 12.0), (0.0, -1.0, 0.0), "body")
    assert found[0] == "divider-y1" and found[1] == pytest.approx(-30.0)


# ---- weather lids: a skirt down the outside of the walls ------------------------------

from threedn00b.model import (LID_STYLE_LABELS, LID_TOP, NOTCH, RAISED, WEATHER,  # noqa: E402
                              Label, fix_notches, hole_center_3d)

def weather_box(shape=BOX, **kw):
    p = default_project(shape)
    p.lid.enabled, p.lid.style = True, WEATHER
    for k, v in kw.items():
        setattr(p.lid if hasattr(p.lid, k) else p, k, v)
    return p


@pytest.mark.parametrize("shape", [BOX, CYLINDER])
@pytest.mark.parametrize("fit", ["tight", "normal", "loose"])
@pytest.mark.parametrize("skirt,lip", [(6.0, 3.0), (10.0, 5.0), (15.0, 20.0)])
def test_weather_lid_fits_and_clicks(shape, fit, skirt, lip):
    p = weather_box(shape, fit=fit, skirt_height=skirt, lip_height=lip)
    assert not validation.has_errors(validation.check(p))
    parts = geometry.build_parts(p)
    assert geometry.piece_count(parts.body) == geometry.piece_count(parts.lid) == 1
    assert geometry.overlap_volume(parts.body, parts.lid) == pytest.approx(0.0, abs=1e-6)
    # The ridges sit in their grooves; lifted a little they catch under the grooves' top.
    assert geometry.overlap_volume(parts.body, parts.lid.translate([0, 0, 0.8])) > 0.5
    # It covers the outside of the walls all round, as deep as the skirt is set.
    lo, hi = geometry._bounds(parts.lid)
    grow = p.lid.gap + 2.0
    assert hi[0] == pytest.approx(p.outer_width / 2 + grow, abs=0.02)
    assert hi[1] == pytest.approx(p.outer_depth / 2 + grow, abs=0.02)
    assert lo[2] == pytest.approx(p.outer_height - max(skirt, lip), abs=0.001)


@pytest.mark.parametrize("radius,inside", [(0.0, "sharp"), (15.0, "sharp"), (4.0, "rounded")])
def test_weather_lid_follows_the_corners(radius, inside):
    p = weather_box(corner_radius=radius, inside_corners=inside)
    parts = geometry.build_parts(p)
    assert geometry.overlap_volume(parts.body, parts.lid) == pytest.approx(0.0, abs=1e-6)
    assert not validation.has_errors(validation.check(p, parts))


def test_weather_lid_checks():
    p = weather_box()
    assert "isn't watertight" in messages(validation.check(p))
    p.holes = [Hole(FRONT, 6.0, 0.0, 14.0)]                    # 6 mm below the top: under the skirt
    issue = next(i for i in validation.check(p) if i.hole_id)
    assert "weather lid covers the wall" in issue.message
    p.holes[0].u, p.holes[0].v = issue.fix
    assert not validation.has_errors(validation.check(p))
    p.holes = [Hole(LID, 6.0)]
    assert "openings on top" in messages(validation.check(p))
    p.holes = []
    p.lid.skirt_height = 39.0                                   # almost down to the table
    issue = next(i for i in validation.check(p) if i.level == validation.ERROR)
    assert "as deep as the box" in issue.message and issue.fix_values == {"lid.skirt_height": 37.0}
    p.fixing.tabs = True
    issue = next(i for i in validation.check(p) if i.level == validation.ERROR)
    assert "screw tabs" in issue.message
    p.lid.skirt_height = issue.fix_values["lid.skirt_height"]
    assert not validation.has_errors(validation.check(p))
    p.fixing.tabs, p.lid.skirt_height = False, 10.0
    p.wall = 1.0
    assert "too thin for the grooves" in messages(validation.check(p))
    p.wall, p.lid.fit, p.lid.custom_gap = 2.0, "custom", 0.55
    assert "won't click" in messages(validation.check(p))
    p.lid.fit, p.fixing.keyholes = "normal", True
    assert "about 6.5 mm out" in messages(validation.check(p))   # the lid holds it off the wall


@pytest.mark.parametrize("shape,surface", [(BOX, RIGHT), (BOX, FRONT), (CYLINDER, SIDE)])
def test_cable_notch_with_a_weather_lid(shape, surface):
    p = weather_box(shape)
    u = 40.0 if surface == SIDE else 5.0
    p.holes = [Hole(surface=surface, kind=NOTCH, width=6.0, height=9.0, u=u)]
    fix_notches(p)
    parts = geometry.build_parts(p)
    assert geometry.piece_count(parts.lid) == 1
    assert "rain can get in along the cable" in messages(validation.check(p, parts))
    # A 5 mm cable at the bottom of the notch comes out past the closed lid ...
    (x, y, _), (nx, ny, _) = hole_center_3d(p, p.holes[0])
    z = p.outer_height - 9.0 + 3.0

    def through(height):
        start = [x + 10 * nx, y + 10 * ny, height]
        end = [x - 10 * nx, y - 10 * ny, height]
        return not parts.lid.ray_cast(start, end) and not parts.body.ray_cast(start, end)
    assert through(z) and through(z + 2.0) and through(z - 2.0)
    # ... and above it the skirt still covers the notch in the wall.
    assert not through(p.outer_height - 1.0)


def test_weather_lid_without_a_cut_in_the_skirt_for_a_deep_notch():
    p = weather_box(skirt_height=6.0)
    p.holes = [Hole(surface=FRONT, kind=NOTCH, width=5.0, height=16.0)]
    fix_notches(p)
    assert geometry.notch_skirt_top(p, p.holes[0]) is None       # the cable comes out below it
    whole = geometry.build_lid(weather_box(skirt_height=6.0))
    lo, _ = geometry._bounds(whole)
    skirt = geometry.build_lid(p)
    front = -p.outer_depth / 2 - 1.0
    assert skirt.ray_cast([0, front - 5, lo[2] + 2.0], [0, front + 0.5, lo[2] + 2.0])


def test_weather_lid_fit_test_and_saving(tmp_path):
    p = weather_box(skirt_height=12.0)
    pieces = geometry.fit_test_parts(p)
    assert set(pieces) == {"box-top", "lid"}
    assert all(geometry.piece_count(m) == 1 for m in pieces.values())
    lo, hi = geometry._bounds(pieces["box-top"])
    assert hi[2] - lo[2] >= 12.0                                # all that the skirt covers
    path = tmp_path / "weather.3dn00b"
    project_io.save_project(p, path)
    assert project_io.load_project(path) == p


def test_a_click_on_the_skirt_is_not_the_lids_top():
    p = weather_box()
    assert picking.surface_at(p, (0, -32.0, 35.0), (0, -1, 0), "lid") is None
    assert picking.surface_at(p, (3.0, 4.0, 42.0), (0, 0, 1), "lid") == (LID, 3.0, 4.0)


# ---- posts on top of the lid ------------------------------------------------------------

@pytest.mark.parametrize("style", list(LID_STYLE_LABELS))
def test_posts_on_top_of_every_lid(style):
    p = posts_lid_box(style=style)
    if style == "threaded":
        p = weather_box(CYLINDER, style=style, thickness=2.0)
        p.diameter = 90.0
    if style == MAGNETS:
        p.lid.thickness = 4.0
    m = mounts.new_mount(p, "pico", LID_TOP)
    p.mounts = [m]
    assert not validation.has_errors(validation.check(p))
    parts = geometry.build_parts(p)
    assert geometry.piece_count(parts.lid) == 1
    top = mounts.base_z(p, m)
    assert geometry._bounds(parts.lid)[1][2] == pytest.approx(top + 6.0, abs=0.01)
    x, y = mounts.post_positions(m)[0]
    assert parts.lid.ray_cast([x + 2.0, y, top + 20], [x + 2.0, y, top + 3])      # the post
    assert not parts.lid.ray_cast([x, y, top + 20], [x, y, top + 3])              # its screw hole
    # It is printed the right way up: the ends of the posts are the highest points.
    lid = parts.printable()["lid"]
    lo, hi = geometry._bounds(lid)
    assert parts.lid_upright and lo[2] == pytest.approx(0.0, abs=1e-6)
    assert lid.slice(hi[2] - 0.5).area() < 100.0
    text = messages(validation.check(p, parts))
    if style in (SCREWED_LID, MAGNETS, "sliding"):
        assert "right way up" in text and "supports" not in text
    else:
        assert "can't lie flat" in text
    # The fit test lid leaves those posts out, and is printed upside down as usual.
    ring = geometry.fit_test_parts(p)["lid"]
    assert ring.slice(0.2).area() > 100.0 and geometry.piece_count(ring) == 1


def test_posts_on_top_of_the_lid_checks():
    p = posts_lid_box(style=SCREWED_LID)
    m = mounts.new_mount(p, "rpi-zero", LID_TOP)
    p.mounts = [m]
    p.lid.enabled = False
    assert "but there's no lid" in messages(validation.check(p))
    p.lid.enabled = True
    m.u = 40.0                                                   # two posts past the edge
    issue = next(i for i in validation.check(p) if i.mount_id and i.level == validation.ERROR)
    assert "off the edge" in issue.message
    m.u, m.v = issue.fix
    assert not validation.has_errors(validation.check(p))
    m.u, m.v = 22.0, -24.0                                       # over the lid's screw
    assert "screw" in messages(i for i in validation.check(p) if i.mount_id and i.level != "info")
    m.u, m.v = mounts.clamp_mount(p, m, 22.0, -24.0)
    assert not [i for i in validation.check(p) if i.mount_id and i.level != "info"]
    x, y = mounts.post_positions(m)[0]
    p.holes = [Hole(LID, 5.0, x, y)]
    assert "is under a post" in messages(validation.check(p))
    p.holes = []
    p.labels = [Label(text="Hi", surface=LID, u=x, v=y, style=RAISED)]
    issues = messages(validation.check(p))
    assert "is under a post" in issues and "upside down" not in issues
    p.labels = []
    p.mounts = [mounts.new_mount(p, "pico", LID_TOP), mounts.new_mount(p, "pico", LID),
                mounts.new_mount(p, "pico")]                     # over, under and in the box
    issues = validation.check(p)
    assert not validation.has_errors(issues) and "both sides" in messages(issues)
    assert geometry.piece_count(geometry.build_lid(p)) == 1


def test_fit_test_lid_has_no_posts():
    p = weather_box(CYLINDER, style="threaded", wall=3.0, thickness=3.0)
    p.diameter, p.height = 118.0, 72.0
    m = mounts.new_mount(p, "rpi-cam-gs", LID)
    m.u, m.v = mounts.clamp_mount(p, m, 60.0, 0.0)               # as near the thread as it goes
    p.mounts = [m]
    assert not validation.has_errors(validation.check(p))
    with_posts = geometry.fit_test_parts(p)["lid"]
    p.mounts = []
    assert geometry.piece_count(with_posts) == 1
    assert with_posts.volume() == pytest.approx(geometry.fit_test_parts(p)["lid"].volume())


@pytest.mark.parametrize("board", ["single", "fan17", "fan25", "fan40", "custom-fan"])
@pytest.mark.parametrize("u,v,turn", [(0, 0, 0), (20, 0, 0), (12, 17, 90), (-30, 20, 0)])
def test_fit_test_keeps_posts_on_the_floor_in_one_piece(board, u, v, turn):
    for shape in (BOX, CYLINDER):
        p = default_project(shape)
        p.width, p.depth, p.diameter, p.height = 140.0, 120.0, 140.0, 60.0
        m = mounts.new_mount(p, board)
        m.u, m.v, m.rotation = float(u), float(v), turn
        p.mounts = [m]
        assert not validation.has_errors(validation.check(p))
        assert all(geometry.piece_count(q) == 1 for q in geometry.fit_test_parts(p).values())


def test_a_board_wider_than_the_lid():
    p = default_project(BOX)
    p.width, p.depth, p.height, p.lid.enabled = 75.0, 64.0, 40.0, True
    m = mounts.new_mount(p, "rpi-ab", LID_TOP)
    p.mounts = [m]
    issues = validation.check(p)
    assert not validation.has_errors(issues)
    assert "sticks out past the edge of the lid" in messages(issues)
    p.lid.style = "sliding"                                      # a smaller lid, between the walls
    m.u, m.v = mounts.clamp_mount(p, m, m.u, m.v)
    m.length = 1.0
    issue = next(i for i in validation.check(p) if i.mount_id and i.level == validation.ERROR)
    assert "walls beside the sliding lid" in issue.message
    m.length = issue.fix_values["length"]
    assert not validation.has_errors(validation.check(p))


def test_boards_without_screw_holes_can_stand_on_the_lid():
    p = posts_lid_box(style=SCREWED_LID)
    p.mounts = [mounts.new_mount(p, "esp32-s3", LID_TOP)]
    issues = validation.check(p)
    assert not validation.has_errors(issues) and "corner guides hold it" in messages(issues)
    assert geometry.piece_count(geometry.build_lid(p)) == 1


def test_fan_on_top_of_the_lid_blows_through_it():
    p = posts_lid_box(style=SCREWED_LID)
    fan = mounts.new_mount(p, "fan40", LID_TOP)
    p.mounts = [fan]
    lid = geometry.build_lid(p)
    top = p.outer_height + p.lid.thickness
    assert not lid.ray_cast([fan.u, fan.v, top + 20], [fan.u, fan.v, top - 5])
    assert "opening of 36 mm" in messages(validation.check(p))
    fan.v = 22.0
    assert "over the edge of the box" in messages(validation.check(p))


def test_posts_under_a_threaded_lid():
    p = weather_box(CYLINDER, style="threaded")
    p.diameter = 90.0
    m = mounts.new_mount(p, "rpi-cam", LID)
    p.mounts = [m]
    issues = validation.check(p)
    assert not validation.has_errors(issues) and "turns with the lid" in messages(issues)
    parts = geometry.build_parts(p)
    assert geometry.piece_count(parts.lid) == 1 and not parts.lid_upright
    m.u = 25.0
    issue = next(i for i in validation.check(p) if i.mount_id and i.level == validation.ERROR)
    assert "container's neck" in issue.message and issue.fix is not None
    # Turning with the lid, it sweeps over what stands beside it on the floor.
    m.u, m.length = 15.0, 40.0
    post = mounts.new_mount(p, "single")
    post.u, post.length = -20.0, 60.0
    p.mounts = [m, post]
    assert "would run into" in messages(validation.check(p))


def test_picking_posts_on_top_of_the_lid():
    p = posts_lid_box()
    m = mounts.new_mount(p, "pico", LID_TOP)
    p.mounts = [m]
    z = mounts.post_end(p, m) + 9.0                              # the lid is drawn 9 mm higher
    hit = picking.mount_plane_hit(p, m, (5.0, 0.0, 200.0), (0.0, 0.0, -1.0), 9.0)
    assert hit == pytest.approx((200.0 - z, 5.0, 0.0))
    assert picking.mount_under_ray(p, (5.0, 0.0, 200.0), (0.0, 0.0, -1.0), None, 9.0) is m
    assert picking.mount_under_ray(p, (5.0, 0.0, 200.0), (0.0, 0.0, -1.0), None, 9.0, False) is None


# ---- cameras, more fans, and the kinds in the list -----------------------------------------

def test_every_board_has_a_kind():
    listed = [key for kind in mounts.KIND_LABELS for key in mounts.boards_of(kind)]
    assert sorted(listed) == sorted(mounts.BOARDS)
    assert "rpi-ab" in mounts.boards_of(mounts.KIND_BOARD)
    assert "rpi-cam3" in mounts.boards_of(mounts.KIND_CAMERA)
    assert "fan25" in mounts.boards_of(mounts.KIND_FAN)


@pytest.mark.parametrize("key,size,apart", [
    ("rpi-cam", (25, 24), (21, 12.5)), ("rpi-cam3", (25, 24), (21, 12.5)),
    ("rpi-cam-ai", (25, 24), (21, 12.5)), ("rpi-cam-hq", (38, 38), (30, 30)),
    ("rpi-cam-gs", (38, 38), (30, 30)), ("ada-ov5640", (22.86, 35.56), (17.78, 0)),
    ("ada-picowbell-cam", (52.07, 20.32), (0, 11.43)), ("ada-memento", (63.5, 63.5), (54.61, 54.61)),
    ("ada-mlx90640", (25.4, 17.78), (20.32, 12.7)), ("ada-amg8833", (25.4, 25.4), (20.32, 20.32))])
def test_camera_sizes(key, size, apart):
    board = mounts.BOARDS[key]
    assert board.size == size
    xs, ys = zip(*board.holes)
    assert (max(xs) - min(xs), max(ys) - min(ys)) == pytest.approx(apart)
    assert all(abs(x) < size[0] / 2 and abs(y) < size[1] / 2 for x, y in board.holes)


@pytest.mark.parametrize("key", mounts.boards_of(mounts.KIND_CAMERA))
@pytest.mark.parametrize("surface", [BOTTOM, LID, LID_TOP])
def test_cameras_have_room_for_the_parts_underneath(key, surface):
    p = posts_lid_box(style=SCREWED_LID)
    m = mounts.new_mount(p, key, surface)
    p.mounts = [m]
    assert m.length >= mounts.BOARDS[key].underside + mounts.CABLE_ROOM
    assert not [i for i in validation.check(p) if i.mount_id and i.level != "info"]
    m.length = 2.0                                               # its cable socket hits the floor
    issue = next(i for i in validation.check(p) if i.mount_id and i.level == validation.WARNING)
    assert "parts under the board" in issue.message
    m.length = issue.fix_values["length"]
    assert "parts under the board" not in messages(validation.check(p))


def test_parts_underneath_can_be_changed_and_count_when_stacking():
    p = posts_lid_box()
    low, high = mounts.new_mount(p, "pico"), mounts.new_mount(p, "rpi-zero")
    low.length, high.length = 4.0, 11.0                          # 5.4 mm between the boards
    p.mounts = [low, high]
    assert not validation.has_errors(validation.check(p))
    high.underside = 3.0                                         # not enough any more
    assert "needs 8 mm of room" in messages(validation.check(p))
    assert mounts.underside(mounts.new_mount(p, "fan40")) == 0.0
    # Designs from before keep working as they were: nothing under their boards.
    data = project_io.to_dict(p)
    for raw in data["project"]["mounts"]:
        del raw["underside"]
    del data["project"]["lid"]["skirt_height"]
    data["version"] = 19
    old = project_io.from_dict(data)
    assert [mounts.underside(m) for m in old.mounts] == [0.0, 0.0]


@pytest.mark.parametrize("key", mounts.boards_of(mounts.KIND_FAN))
def test_every_fan_fits_its_posts_and_opening(key):
    p = posts_lid_box(style=SCREWED_LID)
    p.width, p.depth, p.height = 200.0, 200.0, 90.0
    p.mounts = [mounts.new_mount(p, key, s) for s in (BOTTOM, LID, LID_TOP)]
    issues = validation.check(p)
    assert not validation.has_errors(issues)
    parts = geometry.build_parts(p)
    assert geometry.piece_count(parts.lid) == geometry.piece_count(parts.body) == 1


def test_a_fan_of_another_size():
    p = posts_lid_box(style=SCREWED_LID)
    m = mounts.new_mount(p, "custom-fan", LID)
    m.board_width, m.spacing_x = 35.0, 29.0
    p.mounts = [m]
    assert mounts.board_size(m) == (35.0, 35.0)
    xs, ys = zip(*mounts.post_positions(m))
    assert max(xs) - min(xs) == max(ys) - min(ys) == 29.0
    assert mounts.fan_opening(m) == 31.0
    assert not validation.has_errors(validation.check(p))
    m.spacing_x = 6.0
    assert "too close together" in messages(validation.check(p))
    m.spacing_x = 40.0
    assert "don't fit on the fan" in messages(validation.check(p))
