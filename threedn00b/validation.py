"""Rule-based checks that explain problems in everyday language.

Each rule returns Issue objects. "error" blocks export (the result would be
broken or unprintable), "warning" is probably a mistake, "info" is advice.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

from . import geometry, mounts, printers, text
from .model import (SIDE_LABELS, ALONG_V, BACK, BOTTOM, BOX, CYLINDER, FRONT, LEFT, LID, MIN_EDGE, RIGHT,
                    SCREWS, SIDE, SNAP_BUMP, SURFACE_LABELS, VENT, Hole, Project, has_lip,
                    THREADED, SLIDING, MAGNETS, MAGNET_SIZES, has_corner_columns, has_magnet_lid, has_screw_lid,
                    has_sliding_lid, lid_column_radius, magnet_lid_thickness, magnet_pocket,
                    divider_place, is_divider_surface, surface_label, has_snap_lid, has_threaded_lid,
                    slide_engage, slide_groove, thread_sizes,
                    lid_ceiling, lid_pilot_depth, lid_column_positions, wall_corner_zone, clamp_hole, comfortable_margin,
                    compartment_depths, compartment_size, compartment_widths, divider_fillet,
                    has_set_sizes, divider_positions, divider_top,
                    has_dividers, has_frame,
                    hole_edge_clearance, hole_limits, inside_fillet, lip_outer_offset, lip_wall, opening_gap,
                    point_near_opening, CUT_THROUGH, ENGRAVED, NOTCH, WALL_SURFACES, has_finger_notch,
                    notch_size, KEYHOLE_SURFACE, keyhole_max_spacing, keyhole_openings,
                    keyhole_sizes, keyhole_spacing, tab_sizes, INSERTS, LABEL_DEPTH_RANGE, LABEL_MIN_SIZE, RAISED, RECT,
                    Label, clamp_label, label_half_extents, label_limits, label_thickness,
                    ROUND, SCREWED, flat_clearance, has_weather_lid, lid_is_flat_below, lid_overhang,
                    lid_prints_upright, lid_reach, skirt_groove_depth, tab_positions)

ERROR, WARNING, INFO = "error", "warning", "info"
_ORDER = {ERROR: 0, WARNING: 1, INFO: 2}


@dataclass
class Issue:
    level: str
    message: str
    hint: str = ""
    hole_id: str | None = None
    # Optional one-click fix: move hole `hole_id` (or posts `mount_id`) to (u, v).
    fix: tuple[float, float] | None = None
    fix_label: str = ""
    mount_id: str | None = None
    # Or a fix that sets settings of the design, e.g. {"wall": 2.0} or
    # {"dividers.thickness": 1.6}.
    fix_values: dict | None = None
    label_id: str | None = None    # a text label the issue is about (fixes then change it)


def _mm(value: float) -> str:
    return f"{value:.1f} mm".replace(".0 mm", " mm")


def hole_name(project: Project, hole: Hole) -> str:
    index = next((i for i, h in enumerate(project.holes) if h.id == hole.id), 0) + 1
    return f"Hole {index}"


def label_name(project: Project, label: Label, start: bool = True) -> str:
    """"The text “Screws”" (or "the text …" in the middle of a sentence)."""
    text = label.text.strip()
    if not text:
        index = next((i for i, t in enumerate(project.labels) if t.id == label.id), 0) + 1
        return f"Text {index}"
    return f"{'The' if start else 'the'} text “{text if len(text) <= 18 else text[:16] + '…'}”"


def _check_labels(p: Project) -> list[Issue]:
    out = []
    placed: list[tuple[Label, Hole]] = []
    for label in p.labels:
        name = label_name(p, label)
        where = SURFACE_LABELS.get(label.surface, label.surface).lower()
        here = label.id
        if not label.text.strip():
            out.append(Issue(WARNING, f"{name} is empty.", "Type some text, or remove it.",
                             label_id=here))
            continue
        if label.surface not in p.surfaces():
            if label.surface == LID:
                out.append(Issue(ERROR, f"{name} is on the lid, but the lid is turned off.",
                                 "Turn the lid back on, or put the text somewhere else.",
                                 label_id=here))
            else:
                out.append(Issue(ERROR, f"{name} is on a surface this shape doesn't have.",
                                 "Put it somewhere else, or remove it.", label_id=here))
            continue
        missing = text.missing_characters(label.text)
        if missing:
            out.append(Issue(WARNING, f"{name} has letters that can't be made: {missing}",
                             "They are left out. Use other letters or signs.", label_id=here))
        if label_limits(p, label) is None:
            out.append(Issue(ERROR, f"{name} doesn't fit on the {where}.",
                             "Make the letters smaller or the text shorter.", label_id=here))
            continue
        fix = clamp_label(p, label)
        if fix is not None and (abs(fix[0] - label.u) > 0.01 or abs(fix[1] - label.v) > 0.01):
            out.append(Issue(ERROR, f"{name} goes over the edge of the {where}.",
                             "Move it further in.", fix=fix, fix_label="Move it onto the surface",
                             label_id=here))
        elif fix is None:
            out.append(Issue(ERROR, f"{name} doesn't fit on the {where}.",
                             "Make the letters smaller or the text shorter.", label_id=here))
            continue
        if label.size < LABEL_MIN_SIZE - 1e-6:
            out.append(Issue(WARNING, f"{name} has letters only {_mm(label.size)} tall. "
                             "They may not print clearly.",
                             f"{_mm(LABEL_MIN_SIZE)} or taller prints well.",
                             fix_values={"size": LABEL_MIN_SIZE},
                             fix_label=f"Make them {_mm(LABEL_MIN_SIZE)}", label_id=here))
        if label.style == RAISED and (label.surface == BOTTOM or
                                      (label.surface == LID and not lid_prints_upright(p))):
            if label.surface == LID:
                why = ("The lid is printed upside down, so raised text would be underneath "
                       "it and need supports.")
            else:
                why = "Raised text on the bottom makes the box wobble, and it needs supports."
            out.append(Issue(WARNING, f"{name} stands out from the {where}. {why}",
                             "Engraved text prints neatly here.", fix_values={"style": ENGRAVED},
                             fix_label="Engrave it instead", label_id=here))
        if label.style == CUT_THROUGH and label.surface in (FRONT, BACK, LEFT, RIGHT, SIDE) \
                and label.size > 20 + 1e-6:
            out.append(Issue(INFO, f"{name} is cut through the wall in big letters. Their top "
                             "edges print as bridges over the gaps.",
                             "That's normally fine; if they sag, make the letters smaller.",
                             label_id=here))
        if label.style == ENGRAVED:
            thickness = label_thickness(p, label.surface)
            left = thickness - label.depth
            if left < 0.8 - 1e-6:
                deepest = round(max(LABEL_DEPTH_RANGE[0], min(0.6, thickness - 0.8)), 1)
                out.append(Issue(ERROR if left < 0.4 - 1e-6 else WARNING,
                                 f"{name} is cut in {_mm(label.depth)} deep: only "
                                 f"{_mm(max(left, 0.0))} of the {where} is left behind it.",
                                 "Make it shallower, or the " + where + " thicker.",
                                 fix_values={"depth": deepest},
                                 fix_label=f"Make it {_mm(deepest)} deep", label_id=here))
        hu, hv = label_half_extents(label)
        area = Hole(surface=label.surface, kind=RECT, width=2 * hu, height=2 * hv,
                    u=label.u, v=label.v)
        hit = next((h for h in p.holes if h.surface == label.surface
                    and opening_gap(p, area, h) < 0), None)
        if hit is not None:
            out.append(Issue(WARNING, f"{name} runs into {hole_name(p, hit)}.",
                             "Move the text or the hole.", label_id=here))
        other = next((t for t, a in placed
                      if t.surface == label.surface and opening_gap(p, area, a) < 0), None)
        if other is not None:
            out.append(Issue(WARNING, f"{name} runs into {label_name(p, other, start=False)}.",
                             "Move one of them.", label_id=here))
        placed.append((label, area))
    return out


def _check_inside_corners(p: Project) -> list[Issue]:
    f = inside_fillet(p)
    if f <= 0:
        return []
    room = min(p.inner_height - 2, min(p.inner_width, p.inner_depth) / 2 - 2)
    if has_threaded_lid(p):
        room = min(room, thread_sizes(p).slope_bottom - p.bottom - 1)
    if has_dividers(p):
        room = min(room, min(compartment_size(p)) / 2 - 2)   # dividers get the same joints
    if f > room:
        return [Issue(ERROR, f"Inside corners of {_mm(f)} are too big for this size.",
                      f"Use {_mm(max(room, 0))} or less, or make the object bigger.")]
    return []


def _check_divider_size(p: Project) -> list[Issue]:
    if not has_dividers(p):
        return []
    out = []
    d = p.dividers
    for sizes, count, chosen, across in ((compartment_widths(p), d.across, d.widths, "wide"),
                                         (compartment_depths(p), d.deep, d.depths, "deep")):
        if min(sizes) >= 3:
            continue
        if not has_set_sizes(chosen, count):
            out.append(Issue(ERROR, "There are too many compartments for this size; they'd be "
                                    "too narrow.", "Use fewer compartments, thinner dividers or a "
                                                   "bigger box."))
        elif sizes[-1] < 3:
            direction = "left to right" if across == "wide" else "front to back"
            out.append(Issue(ERROR, f"The compartment sizes set {direction} add up to more than "
                                    f"fits: the last one would be {_mm(sizes[-1])} {across}.",
                             "Make the others smaller, use fewer compartments, or make the box "
                             "bigger."))
        else:
            out.append(Issue(ERROR, f"A compartment only {_mm(min(sizes))} {across} is too narrow "
                                    "to print.", "Make it at least 3 mm."))
    return list({i.message: i for i in out}.values())     # say the same thing once


def check_size(project: Project) -> list[Issue]:
    """Only the basic size rules; cheap, and needed before geometry can be built."""
    issues = _check_size(project)
    if not has_errors(issues):
        issues += _check_divider_size(project) + _check_inside_corners(project)
    return sorted(issues, key=lambda i: _ORDER[i.level])


def check(project: Project, parts: geometry.Parts | None = None,
          printer: printers.Printer | None = None) -> list[Issue]:
    """All checks. With the user's printer, also whether the parts fit on it and
    suit its nozzle."""
    issues: list[Issue] = []
    issues += _check_size(project, printer is None)
    if not has_errors(issues):
        issues += _check_divider_size(project) + _check_inside_corners(project)
    if not has_errors(issues):
        issues += _check_lid(project)
        issues += _check_lid_printing(project)
        issues += _check_holes(project)
        issues += _check_dividers(project)
        issues += _check_mounts(project)
        issues += _check_fixing(project)
        if any(m.inserts for m in project.mounts) or (has_screw_lid(project) and project.lid.inserts):
            issues.append(Issue(INFO, "Heat-set inserts: press them in with a soldering iron "
                                "(about 220 °C for PLA), slowly and straight.",
                                "They give strong metal threads that don't wear out."))
        label_issues = _check_labels(project)
        issues += label_issues
        if parts is None:
            parts = geometry.build_parts(project)
        # Text hanging over the edge makes loose pieces; that is already explained.
        issues += _check_geometry(project, parts, count_pieces=not has_errors(label_issues))
        if printer is not None:
            issues += _check_printer(project, parts, printer)
    issues.sort(key=lambda i: _ORDER[i.level])
    return issues


def has_errors(issues: list[Issue]) -> bool:
    return any(i.level == ERROR for i in issues)


# ---------------------------------------------------------------------------

def _check_size(p: Project, generic_printer: bool = True) -> list[Issue]:
    out = []
    if p.inner_width < 2 or p.inner_depth < 2:
        out.append(Issue(ERROR, "The walls are too thick for this size, so there's no room left inside.",
                         "Make the walls thinner or the object bigger."))
    if p.inner_height < 1:
        out.append(Issue(ERROR, "The bottom is as thick as the whole object.",
                         "Make the bottom thinner or the object taller."))
    largest = max(p.outer_width, p.outer_depth, p.outer_height)
    if largest > 300 and generic_printer:          # with a printer set, its size is checked
        out.append(Issue(WARNING, f"The object is {_mm(largest)} across. That's larger than most printers.",
                         "Check your printer's build size."))
    if p.wall < 1.2:
        out.append(Issue(WARNING, f"Walls of {_mm(p.wall)} are thin and can break easily.",
                         "1.6 to 2.4 mm is a good everyday wall thickness."))
    if p.bottom < 1.0:
        out.append(Issue(WARNING, f"A bottom of {_mm(p.bottom)} is thin and may be see-through or weak.",
                         "1.2 mm or more is recommended."))
    return out


def _check_lid(p: Project) -> list[Issue]:
    if not p.lid.enabled:
        return []
    if has_screw_lid(p):
        return _check_screw_lid(p)
    if has_magnet_lid(p):
        return _check_magnet_lid(p)
    if has_sliding_lid(p):
        return _check_sliding_lid(p)
    if p.lid.style == THREADED:
        return _check_threaded_lid(p)
    lid = p.lid
    out = []
    lip_inside = min(p.inner_width, p.inner_depth) - 2 * (lip_outer_offset(p) + lip_wall(p))
    if lip_inside <= 1:
        out.append(Issue(ERROR, "The box is too small inside to hold a lid.",
                         "Make the box bigger or the walls thinner."))
    if lid.lip_height > p.inner_height - 1:
        out.append(Issue(ERROR, "The lid's lip is deeper than the box.",
                         "Make the lip shorter or the box taller."))
    if lid.thickness < 1.2:
        out.append(Issue(WARNING, f"A lid top of {_mm(lid.thickness)} is thin and may bend.",
                         "1.6 mm or more is recommended."))
    if lid.lip_height < 2:
        out.append(Issue(WARNING, "A very short lip won't hold the lid in place well.",
                         "3 to 6 mm works well for most boxes."))
    out += _check_fit_gap(lid)
    if has_weather_lid(p):
        out += _check_weather_lid(p)
    elif has_snap_lid(p):
        if lid.lip_height < 3.0:
            out.append(Issue(ERROR, "The lip is too short for the snap-on ridges.",
                             "Make the lip at least 3 mm deep."))
        left = p.wall - (SNAP_BUMP - lid.gap + 0.15)
        if left < 0.8:
            out.append(Issue(ERROR, f"The walls are too thin for the snap-on grooves "
                             f"(only {_mm(left)} would be left).", "Use walls of 2 mm or more."))
        out.append(Issue(INFO, "Press the lid down until it clicks into place.",
                         "If it's too hard to close or open, choose a looser fit and reprint "
                         "just the lid."))
    else:
        out.append(Issue(INFO, "How well the lid fits depends on your printer and material.",
                         "If it's too tight or too loose, change the Fit and reprint just the lid."))
    return out


def _check_weather_lid(p: Project) -> list[Issue]:
    out = []
    lid = p.lid
    skirt = lid.skirt_height
    deepest = p.outer_height - 3.0
    if p.fixing.tabs and tab_positions(p):
        deepest = min(deepest, p.outer_height - tab_sizes(p).thickness - 2.0)
    if skirt > deepest + 1e-6:
        what = "would hit the screw tabs" if p.fixing.tabs else "is as deep as the box"
        fits = deepest >= 5.0
        out.append(Issue(ERROR, f"The lid's skirt {what}.",
                         "Make the skirt shorter or the box taller.",
                         fix_values={"lid.skirt_height": math.floor(deepest * 2) / 2} if fits else None,
                         fix_label=f"Make the skirt {_mm(math.floor(deepest * 2) / 2)} deep" if fits else ""))
    if skirt < 4.0:
        out.append(Issue(ERROR, "The skirt is too short for the ridges that hold the lid.",
                         "Make it at least 5 mm deep."))
    left = p.wall - skirt_groove_depth(p)
    if left < 0.8 - 1e-6:
        out.append(Issue(ERROR, f"The walls are too thin for the grooves the lid clicks into "
                         f"(only {_mm(left)} would be left).", "Use walls of 1.6 mm or more."))
    if lid.gap > SNAP_BUMP - 0.05:
        out.append(Issue(WARNING, f"With a gap of {lid.gap:.2f} mm the lid's ridges don't reach the "
                         "walls, so it won't click into place.", "Use the Normal or Loose fit."))
    out.append(Issue(INFO, "Press the lid down until it clicks. To open it, push its lower edge up "
                     "with your thumbs.", "If it's too hard to close or open, choose a looser fit "
                     "and reprint just the lid."))
    in_lid = [h for h in p.holes if h.surface == LID] \
        + [m for m in p.mounts if mounts.with_lid(m) and mounts.is_fan(m)] \
        + [t for t in p.labels if t.surface == LID and t.style == CUT_THROUGH and t.text.strip()]
    if in_lid:
        out.append(Issue(INFO, "The lid has openings on top, so rain can get in there.",
                         "Put openings low in the walls instead, or cover them (a camera's hole "
                         "with a piece of clear plastic, for example)."))
    out.append(Issue(INFO, "This lid keeps rain and splashes out, but the box isn't watertight: "
                     "damp air still gets in slowly.", "For electronics outdoors, put a small bag "
                     "of silica gel in the box, and print it in PETG or ASA, which stand sun and "
                     "heat better than PLA."))
    return out


def _check_lid_printing(p: Project) -> list[Issue]:
    """Posts on top of the lid turn it the right way up for printing: does it need supports?"""
    if not lid_prints_upright(p):
        return []
    if lid_is_flat_below(p):
        return [Issue(INFO, "The lid is printed the right way up, because posts stand on it.",
                      "It's flat underneath, so it doesn't need supports.")]
    if any(mounts.on_lid(m) for m in p.mounts):
        return [Issue(WARNING, "The lid has posts on both sides, so it can't lie flat on the printer.",
                      "Turn on supports for the lid in your slicer, or keep the posts on one side.")]
    part = "thread" if has_threaded_lid(p) else "skirt" if has_weather_lid(p) else "lip"
    return [Issue(WARNING, f"The lid has posts on top and a {part} underneath, so it can't lie flat "
                  "on the printer.", "Turn on supports for the lid in your slicer, or choose a flat "
                  "lid (screwed down, held by magnets or sliding).",
                  fix_values={"lid.style": SCREWED}, fix_label="Use a screwed-down lid")]


def _check_fit_gap(lid) -> list[Issue]:
    if lid.gap < 0.1:
        return [Issue(WARNING, f"A fit gap of {lid.gap:.2f} mm is very tight. The lid may not go "
                      "on at all.", "Try the Normal fit first.")]
    if lid.gap > 0.6:
        return [Issue(WARNING, f"A fit gap of {lid.gap:.2f} mm is loose. The lid may fall off.",
                      "Try the Normal or Loose fit.")]
    return []


def _check_threaded_lid(p: Project) -> list[Issue]:
    lid = p.lid
    if p.shape != CYLINDER:
        return [Issue(ERROR, "Threaded lids only work on round containers.",
                      "Choose another type of lid, or make it a round container.")]
    out = []
    t = thread_sizes(p)
    if t.opening < 8:                                  # under 16 mm across is hardly usable
        out.append(Issue(ERROR, "The container is too narrow for a threaded lid.",
                         "Make it at least 30 mm across."))
    if t.slope_bottom - p.bottom < 5:
        out.append(Issue(ERROR, "The container is too short for a threaded lid.",
                         f"Make it at least {_mm(p.outer_height - t.slope_bottom + p.bottom + 5)} tall."))
    if lid.thickness < 1.2:
        out.append(Issue(WARNING, f"A lid of {_mm(lid.thickness)} is thin and may bend.",
                         "1.6 mm or more is recommended."))
    out += _check_fit_gap(lid)
    out.append(Issue(INFO, f"Screw the lid on clockwise. The opening at the top is "
                     f"{2 * t.opening:.0f} mm across, a little narrower than the inside.",
                     "If it's stiff, choose a looser fit and reprint just the lid."))
    return out


def _check_sliding_lid(p: Project) -> list[Issue]:
    lid = p.lid
    if p.shape != BOX:
        return [Issue(ERROR, "Sliding lids only work on boxes.", "Choose another type of lid.")]
    out = []
    left = p.wall - slide_engage(p) - lid.gap
    if left < 0.6:
        out.append(Issue(ERROR, f"The walls are too thin to hold a sliding lid (only {_mm(left)} "
                         "would be left beside the groove).", "Use walls of 2 mm or more."))
    if slide_groove(p)[0] - p.bottom < 5:
        out.append(Issue(ERROR, "The box is too low for a sliding lid.", "Make it taller."))
    if lid.thickness < 1.2:
        out.append(Issue(WARNING, f"A lid of {_mm(lid.thickness)} is thin and may bend.",
                         "1.6 mm or more is recommended."))
    out += _check_fit_gap(lid)
    out.append(Issue(INFO, f"Slide the lid in from the {SIDE_LABELS[lid.slide_from].lower()}.",
                     "If it's stiff, choose a looser fit and reprint just the lid."))
    return out


def _columns_crowded(p: Project, r: float) -> bool:
    """Do the four corner columns (radius r) leave too little room between them?"""
    positions = lid_column_positions(p)
    if p.shape == CYLINDER:
        return math.dist(positions[0], positions[1]) < 2 * r + 1
    return min(p.inner_width, p.inner_depth) < 4 * r + 2


def _magnet_label(p: Project) -> str:
    m = MAGNET_SIZES[p.lid.magnet]
    return f"{m.diameter:g} × {m.thickness:g} mm"


def _check_magnet_lid(p: Project) -> list[Issue]:
    out = []
    lid = p.lid
    positions = lid_column_positions(p)
    size = _magnet_label(p)
    pocket_d, pocket_depth = magnet_pocket(p)
    if _columns_crowded(p, lid_column_radius(p)):
        out.append(Issue(ERROR, f"The box is too small for the corner columns that hold {size} "
                         "magnets.", "Make the box bigger, or use smaller magnets or a push-on lid."))
    if p.inner_height < pocket_depth + 1.0:
        out.append(Issue(ERROR, f"The box is too shallow for the magnets' pockets "
                         f"({_mm(pocket_depth)} deep).", "Make the box taller."))
    needed = round(magnet_lid_thickness(p), 2)
    if lid.thickness < needed - 1e-6:
        out.append(Issue(ERROR, f"The lid is too thin for {size} magnets: it needs to be at least "
                         f"{_mm(needed)} thick to cover them.", "Make the lid thicker, or use "
                         "thinner magnets.", fix_values={"lid.thickness": needed},
                         fix_label=f"Make the lid {_mm(needed)} thick"))
    n = len(positions)
    out.append(Issue(INFO, f"You need {2 * n} round magnets of {size}: {n} in the box's corners "
                     f"and {n} in the lid.",
                     "Glue the box's magnets in first, all with the same side up. Then stick a "
                     "magnet onto each one, mark its top, and glue it into the lid with that mark "
                     "facing down into the pocket, so each pair pulls together."))
    # Text cut deep into the lid would break into a pocket.
    for label in p.labels:
        if label.surface != LID or label.style == RAISED or not label.text.strip():
            continue
        deep = label.style == CUT_THROUGH or label.depth > lid.thickness - pocket_depth - 0.4
        hx, hy = label_half_extents(label)
        near = any(abs(label.u - x) < hx + pocket_d / 2 + 0.5 and abs(label.v - y) < hy + pocket_d / 2 + 0.5
                   for x, y in positions)
        if deep and near:
            out.append(Issue(WARNING, f"{label_name(p, label)} is over a magnet's pocket and would "
                             "cut into it.", "Move the text away from the corner, or make it raised.",
                             label_id=label.id))
    out += _column_conflicts(p, "magnet columns", pocket_d)
    return out


def _check_screw_lid(p: Project) -> list[Issue]:
    out = []
    lid = p.lid
    screw = SCREWS[lid.screw]
    positions = lid_column_positions(p)
    if _columns_crowded(p, screw.post / 2):
        out.append(Issue(ERROR, "The box is too small for the lid's screw columns.",
                         "Make the box bigger, or use smaller screws or a push-on lid."))
    depth = lid_pilot_depth(p)
    if depth < 5:
        out.append(Issue(WARNING, f"The lid screws only have {_mm(depth)} to bite into.",
                         "Make the box taller so they hold better."))
    if lid.thickness < 1.6:
        out.append(Issue(WARNING, f"A lid of {_mm(lid.thickness)} is thin and may crack at the screws.",
                         "2 mm or more is recommended."))
    if lid.screw == "M1":
        out.append(Issue(WARNING, f"Holes for M1 screws are tiny ({screw.pilot} mm) and may close "
                         "up when printed.", "You may need to drill them out."))
    insert = INSERTS.get(lid.screw) if lid.inserts else None
    if lid.inserts and insert is None:
        out.append(Issue(WARNING, f"There are no heat-set inserts for {lid.screw} screws.",
                         "Use M2 to M4 screws, or plain holes."))
    if insert is not None:
        if depth < insert.depth - 1e-6:
            out.append(Issue(WARNING, f"The corner columns are too short for {lid.screw} heat-set "
                             f"inserts ({_mm(insert.depth)} deep).", "Make the box taller."))
        longest = math.floor((lid.thickness + min(insert.depth, depth) - 0.5) * 2) / 2
        out.append(Issue(INFO, f"The lid needs {len(positions)} {lid.screw} screws, up to {longest:g} mm "
                         "long, into heat-set inserts in the corner columns.",
                         "Press the inserts in with a soldering iron before you fit the lid."))
    else:
        longest = math.floor((lid.thickness + depth - 0.5) * 2) / 2
        out.append(Issue(INFO, f"The lid needs {len(positions)} {lid.screw} screws, up to {longest:g} mm "
                         "long. They cut their own thread into the corner columns.",
                         "Don't overtighten them, or the thread in the plastic can strip."))
    out += _column_conflicts(p, "screw columns", screw.clearance)
    return out


def _column_conflicts(p: Project, what: str, lid_hole: float) -> list[Issue]:
    """Holes and boards that would run into the lid's corner columns (`what`), and lid
    holes too close to the holes or pockets (`lid_hole` across) above them."""
    out = []
    positions = lid_column_positions(p)
    r = lid_column_radius(p)
    in_lid = "pocket" if p.lid.style == MAGNETS else "screw hole"
    for hole in p.holes:
        name = hole_name(p, hole)
        hu, _ = hole.half_extents
        if hole.surface == SIDE:
            inner_r = p.outer_diameter / 2 - p.wall
            for x, y in positions:
                angle = math.degrees(math.atan2(x, -y))
                arc = math.radians(abs((hole.u - angle + 180.0) % 360.0 - 180.0)) * inner_r
                if arc - hu - r < MIN_EDGE:
                    out.append(Issue(ERROR, f"{name} runs into one of the lid's {what}.",
                                     "Turn it so it sits between two columns.", hole.id))
                    break
        elif hole.surface == BOTTOM:
            if any(point_near_opening(p, hole, x, y, r) for x, y in positions):
                out.append(Issue(WARNING, f"{name} is under one of the lid's {what}.",
                                 "Move it away from the corner.", hole.id))
        elif hole.surface == LID:
            for x, y in positions:
                column_hole = Hole(LID, diameter=lid_hole, u=x, v=y)
                if opening_gap(p, hole, column_hole) < 1.0:
                    out.append(Issue(WARNING, f"{name} is too close to a {in_lid} in the lid.",
                                     "Move it away from the corner.", hole.id))
                    break
    for m in p.mounts:
        if mounts.on_top(m):
            name, room = mount_name(p, m), mounts.COLUMN_ROOM - 1e-6
            if mounts.top_post_column_clearance(p, m) < room:
                out.append(Issue(ERROR, f"{name}: a post is in the way of one of the lid's screws.",
                                 "Move it away from the corner.", mount_id=m.id,
                                 fix=mounts.clamp_mount(p, m, m.u, m.v),
                                 fix_label="Move to the nearest spot that fits"))
            elif mounts.column_clearance(p, m) < room:
                out.append(Issue(WARNING, f"{name}: the board covers one of the lid's screws, so you "
                                 "have to take it off to open the box.",
                                 "Move or turn it, or make the box bigger.", mount_id=m.id))
            continue
        if mounts.column_clearance(p, m) < mounts.COLUMN_ROOM - 1e-6:
            out.append(Issue(ERROR, f"{mount_name(p, m)} runs into one of the lid's {what}.",
                             "Move it away from the corner.", mount_id=m.id,
                             fix=mounts.clamp_mount(p, m, m.u, m.v),
                             fix_label="Move to the nearest spot that fits"))
    return out


def _check_holes(p: Project) -> list[Issue]:
    out = []
    margin = comfortable_margin(p)
    valid_surfaces = p.surfaces()
    placed: list[Hole] = []
    for hole in p.holes:
        name = hole_name(p, hole)
        where = SURFACE_LABELS.get(hole.surface, hole.surface).lower()
        if is_divider_surface(hole.surface):
            divider_issues = _check_divider_notch(p, hole, name, margin)
            out += divider_issues
            if not any(i.level == ERROR for i in divider_issues):
                placed.append(hole)
            continue
        if hole.surface not in valid_surfaces:
            if hole.surface == LID:
                out.append(Issue(ERROR, f"{name} is on the lid, but the lid is turned off.",
                                 "Turn the lid back on, or remove this hole.", hole.id))
            else:
                out.append(Issue(ERROR, f"{name} is on a surface this shape doesn't have.",
                                 "Move it to another surface or remove it.", hole.id))
            continue
        if hole.kind == NOTCH and hole.surface not in WALL_SURFACES:
            out.append(Issue(ERROR, f"{name} is a cable notch, which goes in the top of a wall.",
                             "Put it on a wall.", hole.id))
            continue
        if hole_limits(p, hole, MIN_EDGE) is None:
            out.append(Issue(ERROR, f"{name} ({hole.size_label}) is too big for the {where}.",
                             "Make the hole smaller or the object bigger.", hole.id))
            continue
        placed.append(hole)
        clearance = hole_edge_clearance(p, hole)
        fix = clamp_hole(p, hole, margin)
        fix_label = "Move to the nearest safe spot"
        if hole.kind == NOTCH:
            out += _check_notch(p, hole, name, where, clearance, margin, fix, fix_label)
            continue
        if _on_neck(p, hole):
            out.append(Issue(ERROR, f"{name} is on the neck, where the lid screws on.",
                             "Move the hole lower.", hole.id, fix, fix_label))
        elif _in_slide_groove(p, hole):
            out.append(Issue(ERROR, f"{name} is where the sliding lid's groove is.",
                             "Move the hole lower.", hole.id, fix, fix_label))
        elif _behind_lip(p, hole) and has_weather_lid(p):
            out.append(Issue(ERROR, f"{name} is where the weather lid covers the wall.",
                             "Move the hole lower, or make the lid's skirt and lip shorter.", hole.id,
                             fix, fix_label))
        elif _behind_lip(p, hole):
            out.append(Issue(ERROR, f"{name} is behind the lid's lip, so the lid would cover it from inside.",
                             "Move the hole lower, or make the lid's lip shorter.", hole.id, fix, fix_label))
        elif clearance < MIN_EDGE and _near_screw_column(p, hole):
            kind = "magnet" if has_magnet_lid(p) else "screw"
            out.append(Issue(ERROR, f"{name} runs into the lid's {kind} column in the corner.",
                             "Move it further from the corner or make it smaller.", hole.id, fix,
                             fix_label))
        elif clearance < MIN_EDGE:
            out.append(Issue(ERROR, f"{name} runs off the edge of the {where}.",
                             "Move it further in or make it smaller.", hole.id, fix, fix_label))
        elif clearance < margin - 1e-6:
            out.append(Issue(WARNING, f"Only {_mm(clearance)} of material is left next to {name}.",
                             f"Keep at least {_mm(margin)} so the edge doesn't break.",
                             hole.id, fix, fix_label))
        if hole.kind == VENT:
            out += _check_vent(hole, name)
        # The printer has to bridge across the top of an opening in a wall.
        bridge = (hole.slot if hole.kind == VENT and hole.slot_direction == ALONG_V
                  else hole.half_extents[0] * 2)
        if hole.surface not in (BOTTOM, LID) and bridge > 15:
            out.append(Issue(INFO, f"{name} is wide. Its top edge may print a bit rough.",
                             "That's normal for big openings in walls and usually fine.", hole.id))

    for a, b in itertools.combinations(placed, 2):
        if a.surface != b.surface:
            continue
        gap = opening_gap(p, a, b)
        if gap < 0:
            out.append(Issue(WARNING, f"{hole_name(p, a)} and {hole_name(p, b)} overlap and will become one opening.",
                             "Move them apart if you wanted two holes.", b.id))
        elif gap < min(1.5, margin):
            out.append(Issue(WARNING, f"{hole_name(p, a)} and {hole_name(p, b)} are only {_mm(gap)} apart.",
                             "The thin strip between them may break. Move them further apart.", b.id))
    if p.holes:
        out.append(Issue(INFO, "Printed holes often come out 0.2 to 0.4 mm smaller than designed.",
                         "For screws or cables, make the hole a little bigger than needed."))
    return out


def _check_divider_notch(p: Project, hole: Hole, name: str, margin: float) -> list[Issue]:
    """A cable notch in a divider, so a cable can go from one compartment to the next."""
    place = divider_place(p, hole.surface)
    if place is None:
        return [Issue(ERROR, f"{name} is in a divider that isn't there any more.",
                      "Move it to a wall or another divider, or remove it.", hole.id)]
    if hole.kind != NOTCH:
        return [Issue(ERROR, f"{name} is in a divider, where only cable notches can go.",
                      "Make it a cable notch, or move it to a wall.", hole.id)]
    label = surface_label(p, hole.surface)
    where = label[0].lower() + label[1:]
    if hole_limits(p, hole, MIN_EDGE) is None:
        return [Issue(ERROR, f"{name} ({hole.size_label}) doesn't fit in {where}.",
                      "Make it narrower or less deep, or the dividers taller.", hole.id)]
    out = []
    clearance = hole_edge_clearance(p, hole)
    fix = clamp_hole(p, hole, margin)
    fix_label = "Move to the nearest safe spot"
    if clearance < MIN_EDGE:
        out.append(Issue(ERROR, f"{name} runs off the end of {where}.",
                         "Move it along the divider, or make it narrower or less deep.", hole.id,
                         fix, fix_label))
    elif clearance < margin - 1e-6:
        out.append(Issue(WARNING, f"Only {_mm(clearance)} of material is left next to {name}.",
                         f"Keep at least {_mm(margin)} so the divider doesn't break there.",
                         hole.id, fix, fix_label))
    if hole.height < hole.width - 1e-6:
        out.append(Issue(WARNING, f"{name} is less deep than it is wide, so a round cable "
                         "would stick out above the divider.",
                         f"Make it at least {_mm(hole.width)} deep.", hole.id))
    # Where another divider crosses, that divider still blocks the way.
    axis, _ = place
    xs, ys = divider_positions(p)
    reach = hole.half_extents[0] + p.dividers.thickness / 2
    limits = hole_limits(p, hole, margin)
    for cross in (ys if axis == "x" else xs):
        if abs(hole.u - cross) < reach + 0.5:
            spots = [u for u in (cross - reach - 1.0, cross + reach + 1.0)
                     if limits and limits[0] - 1e-9 <= u <= limits[1] + 1e-9]
            best = min(spots, key=lambda u: abs(u - hole.u)) if spots else None
            out.append(Issue(WARNING, f"{name} is where another divider crosses, so that divider "
                             "still blocks the cable.", "Move it along the divider, into the "
                             "middle of a compartment.", hole.id,
                             (round(best, 2), hole.v) if best is not None else None,
                             "Move it next to the crossing"))
            break
    return out


def _check_notch(p: Project, hole: Hole, name: str, where: str, clearance: float,
                 margin: float, fix, fix_label: str) -> list[Issue]:
    out = []
    if has_sliding_lid(p):
        out.append(Issue(ERROR, f"{name} is a cable notch, which doesn't work with a sliding lid: "
                         "the lid slides in grooves at the top of the walls.",
                         "Use another kind of lid, or a hole lower down.", hole.id))
        return out
    if has_threaded_lid(p):
        out.append(Issue(ERROR, f"{name} is a cable notch, which would cut into the thread "
                         "of the screw-on lid.", "Use a hole lower down instead.", hole.id))
        return out
    if clearance < MIN_EDGE:
        out.append(Issue(ERROR, f"{name} runs off the edge of the {where}.",
                         "Move it further in, or make it narrower or less deep.", hole.id, fix,
                         fix_label))
    elif clearance < margin - 1e-6:
        out.append(Issue(WARNING, f"Only {_mm(clearance)} of material is left next to {name}.",
                         f"Keep at least {_mm(margin)} so the edge doesn't break.", hole.id, fix,
                         fix_label))
    if hole.height < hole.width - 1e-6:
        out.append(Issue(WARNING, f"{name} is less deep than it is wide, so a round cable "
                         "would stick out above the top of the wall.",
                         f"Make it at least {_mm(hole.width)} deep.", hole.id))
    if has_finger_notch(p) and _same_side(p, hole, p.lid.opening_side):
        width, _ = notch_size(p)
        if abs(_side_offset(p, hole)) < width / 2 + hole.width / 2 + 1.0:
            out.append(Issue(WARNING, f"{name} runs into the finger notch.",
                             "Move one of them along the wall.", hole.id))
    if has_weather_lid(p):
        out.append(Issue(WARNING, f"{name} also makes an opening in the lid's skirt, so some rain can "
                         "get in along the cable.", "A round hole low in a wall, just big enough for "
                         "the cable, keeps more water out. Let the cable hang down outside before "
                         "it goes up again, so the drops fall off.", hole.id))
    elif has_lip(p):
        out.append(Issue(INFO, f"{name}: the lid's lip gets a matching notch, so the cable fits "
                         "with the lid on.", "", hole.id))
    return out


def _same_side(p: Project, hole: Hole, side: str) -> bool:
    """Is the hole on that side of the box (for a round container: within 45° of it)?"""
    if p.shape != BOX:
        angle = {FRONT: 0.0, RIGHT: 90.0, BACK: 180.0, LEFT: -90.0}[side]
        return abs((hole.u - angle + 180.0) % 360.0 - 180.0) < 45.0
    return hole.surface == side


def _side_offset(p: Project, hole: Hole) -> float:
    """How far (mm) along the wall the hole is from the middle of that side."""
    if p.shape != BOX:
        angle = {FRONT: 0.0, RIGHT: 90.0, BACK: 180.0, LEFT: -90.0}[p.lid.opening_side]
        return math.radians((hole.u - angle + 180.0) % 360.0 - 180.0) * p.outer_diameter / 2
    return hole.u


def _check_fixing(p: Project) -> list[Issue]:
    out = []
    f = p.fixing
    screw = f"{f.screw:g} mm"
    if f.keyholes:
        sizes = keyhole_sizes(p)
        if sizes is None:
            out.append(Issue(ERROR, "The box is too low for keyhole slots in the back.",
                             "Make it taller, or use smaller screws."))
        else:
            best = keyhole_max_spacing(p)
            spacing = keyhole_spacing(p)
            if f.keyhole_spacing > best + 1e-6:
                out.append(Issue(ERROR, f"The keyholes are {_mm(f.keyhole_spacing)} apart, but the "
                                 f"back only has room for {_mm(best)}.",
                                 "Put them closer together, or make the box wider.",
                                 fix_values={"fixing.keyhole_spacing": round(best, 1)},
                                 fix_label=f"Make it {_mm(round(best, 1))}"))
            elif 0 < f.keyhole_spacing < sizes.head + 2.0:
                out.append(Issue(ERROR, f"The keyholes are only {_mm(f.keyhole_spacing)} apart, so "
                                 "they run into each other.", "Put them further apart.",
                                 fix_values={"fixing.keyhole_spacing": round(best, 1)},
                                 fix_label=f"Make it {_mm(round(best, 1))}"))
            else:
                where = SURFACE_LABELS[KEYHOLE_SURFACE[p.shape]].lower()
                keyholes = keyhole_openings(p)
                for hole in p.holes:
                    if any(h.surface == hole.surface and opening_gap(p, h, hole) < 1.0
                           for h in keyholes):
                        out.append(Issue(WARNING, f"{hole_name(p, hole)} runs into a keyhole slot.",
                                         "Move the hole away from the top of the back wall.",
                                         hole.id))
                if p.shape == BOX and has_dividers(p):
                    xs, _ = divider_positions(p)
                    half = p.dividers.thickness / 2 + sizes.head / 2 + 1.0
                    if any(abs(-h.u - x) < half for h in keyholes for x in xs):
                        out.append(Issue(WARNING, "A keyhole is where a divider meets the back "
                                         "wall, so the screw head can't get through.",
                                         "Change the keyhole spacing, or the compartments."))
                if p.wall < 2.0 - 1e-6:
                    out.append(Issue(WARNING, f"Keyholes in a {_mm(p.wall)} wall may break.",
                                     "Walls of 2 mm or more hold better."))
                # A weather lid sticks out at the back and holds the box off the wall.
                out_by = f"{4 + math.ceil(lid_overhang(p) * 2) / 2:g} mm"
                if spacing > 0:
                    text = (f"Hang it on two {screw} screws {_mm(round(spacing, 1))} apart (middle "
                            f"to middle), with their heads about {out_by} out from the wall.")
                else:
                    text = (f"Hang it on one {screw} screw, with its head about {out_by} out from "
                            "the wall.")
                out.append(Issue(INFO, text, f"The keyholes are in the {where}: put the heads "
                                 "through the big holes and let the box slide down."))
    if f.tabs:
        t = tab_sizes(p)
        out.append(Issue(INFO, f"The screw tabs take {screw} screws ({_mm(t.hole)} holes).",
                         "Screw it down through the tabs."))
        for hole in p.holes:
            if hole.surface not in WALL_SURFACES:
                continue
            low = p.outer_height / 2 + hole.v - hole.half_extents[1]
            if low > t.thickness + 1.0:
                continue
            if p.shape == BOX and hole.surface in (LEFT, RIGHT):
                near = abs(hole.u) < t.width / 2 + hole.half_extents[0]
            elif p.shape != BOX and hole.surface == SIDE:
                arc = min(abs((hole.u - a + 180.0) % 360.0 - 180.0) for a in (90.0, -90.0))
                near = math.radians(arc) * p.outer_diameter / 2 < t.width / 2 + hole.half_extents[0]
            else:
                near = False
            if near:
                out.append(Issue(WARNING, f"{hole_name(p, hole)} is just above a screw tab.",
                                 "Move it up, or along the wall.", hole.id))
    return out


def _check_dividers(p: Project) -> list[Issue]:
    out = []
    if p.shape != BOX:
        if p.dividers.enabled:
            out.append(Issue(INFO, "Dividers are only for boxes, so this round container has none.",
                             "They come back if you switch to a box."))
        return out
    if not p.dividers.enabled:
        return out
    d = p.dividers
    w, dp = compartment_size(p)
    if min(w, dp) < 12:
        same = not has_set_sizes(d.widths, d.across) and not has_set_sizes(d.depths, d.deep)
        what = "Each compartment is" if same else "The smallest compartments are"
        out.append(Issue(WARNING, f"{what} only {_mm(w)} × {_mm(dp)}, which is hard "
                         "to reach into.", "Use fewer or bigger compartments, or a bigger box."))
    if d.thickness < 1.0:
        out.append(Issue(WARNING, f"Dividers of {_mm(d.thickness)} are thin and may break.",
                         "1.2 to 2 mm works well."))
    if has_lip(p) and d.height == 0:
        out.append(Issue(INFO, "The dividers have small notches at their ends so the lid's lip fits.",
                         "They also stop just below the lid."))
    if inside_fillet(p) > 0 and divider_fillet(p) == 0:
        out.append(Issue(INFO, "The dividers are lower than the inside corners are big, so where "
                         "they meet the floor and the walls stays sharp.",
                         "Make the dividers taller or the corners smaller to round them too."))
    xs, ys = divider_positions(p)
    top = divider_top(p)
    half = d.thickness / 2 + divider_fillet(p)      # the rounded joint isn't flat either
    for hole in p.holes:
        hu, hv = hole.half_extents
        if hole.surface == BOTTOM:
            hit = (any(abs(hole.u - x) < hu + half for x in xs)
                   or any(abs(hole.v - y) < hv + half for y in ys))
        elif hole.surface in (FRONT, BACK, LEFT, RIGHT):
            along = {FRONT: xs, BACK: [-x for x in xs], LEFT: [-y for y in ys], RIGHT: ys}[hole.surface]
            low = p.outer_height / 2 + hole.v - hv
            hit = low < top and any(abs(hole.u - pos) < hu + half for pos in along)
        else:
            continue
        if hit:
            out.append(Issue(WARNING, f"{hole_name(p, hole)} is where a divider meets the "
                             f"{SURFACE_LABELS[hole.surface].lower()}, so the divider blocks part of it.",
                             "Move the hole into one of the compartments.", hole.id))
    return out


def mount_name(p: Project, m) -> str:
    index = next((i for i, x in enumerate(p.mounts) if x.id == m.id), 0) + 1
    where = ", under the lid" if mounts.on_lid(m) else ", on the lid" if mounts.on_top(m) else ""
    return f"Posts {index} ({mounts.BOARDS[m.board].short}{where})"


def _check_lid_mount(p: Project, m, name: str) -> list[Issue]:
    """What only posts under the lid need: a lid that doesn't slide, a board with screw
    holes, and room below for the board and its parts."""
    if not p.lid.enabled:
        return [Issue(ERROR, f"{name}: the posts are under the lid, but there's no lid.",
                      "Turn the lid on, or move the posts to the floor.", mount_id=m.id)]
    if p.lid.style == SLIDING:
        return [Issue(ERROR, f"{name}: posts under the lid would stop it from sliding in.",
                      "Use another kind of lid, or put the posts on top of the lid or on the "
                      "floor.", mount_id=m.id)]
    if mounts.has_guides(m):
        return [Issue(ERROR, f"{name}: this board has no screw holes, so it can't hang under "
                      "the lid.", "Move it to the floor, or on top of the lid.", mount_id=m.id)]
    out = []
    if has_threaded_lid(p):
        out.append(Issue(INFO, f"{name}: the {'board turns' if mounts.board_size(m) else 'posts turn'} "
                         "with the lid when you screw it on.",
                         "Leave its cables long enough to twist a few turns, or plug them in last.",
                         mount_id=m.id))
    if mounts.BOARDS[m.board].kind == mounts.KIND_CAMERA:
        out.append(Issue(INFO, f"{name}: the lens points down into the box.",
                         "To look out through the lid, screw the camera on the other way round, with "
                         "its lens towards the lid: set “Parts underneath” to the height of the lens, "
                         "and add a hole for it in the lid.", mount_id=m.id))
    low, _ = mounts.reach(p, m)
    what = "board and its parts" if mounts.board_size(m) else "posts"
    if low < p.bottom + 1.0:
        out.append(Issue(ERROR, f"{name}: the {what} would reach down to the floor.",
                         "Make the posts shorter or the box taller.", mount_id=m.id))
    elif has_dividers(p) and divider_top(p) > low:
        xs, ys = divider_positions(p)
        x0, x1, y0, y1 = mounts.footprint_box(m)
        half = p.dividers.thickness / 2
        if any(x0 - half < x < x1 + half for x in xs) or any(y0 - half < y < y1 + half for y in ys):
            out.append(Issue(WARNING, f"{name}: the {what} would hit a divider when the lid is on.",
                             "Use lower dividers, shorter posts, or move it into one compartment.",
                             mount_id=m.id))
    if mounts.BOARDS[m.board].fan:
        out.append(Issue(INFO, f"{name}: the lid gets a round opening of "
                         f"{_mm(mounts.fan_opening(m))} for the fan to blow through.",
                         "Turn the fan so it blows the way you want: the arrow on its side shows "
                         "which way.", mount_id=m.id))
    for hole in p.holes:
        if hole.surface == LID and any(point_near_opening(p, hole, x, y, mounts.post_radius(m))
                                       for x, y in mounts.post_positions(m)):
            out.append(Issue(WARNING, f"{hole_name(p, hole)} is over a post of {name}.",
                             "Move the hole or the posts.", hole.id))
    return out


def _check_top_mount(p: Project, m, name: str) -> list[Issue]:
    """What only posts on top of the lid need: a lid, and a place on it."""
    if not p.lid.enabled:
        return [Issue(ERROR, f"{name}: the posts are on the lid, but there's no lid.",
                      "Turn the lid on, or move the posts to the floor.", mount_id=m.id)]
    out = []
    fix = mounts.clamp_mount(p, m, m.u, m.v)
    fix_label = "Move to the nearest spot that fits"
    guided = mounts.has_guides(m)
    if mounts.top_post_clearance(p, m) < -1e-6:
        out.append(Issue(ERROR, f"{name}: a {'corner guide' if guided else 'post'} is off the edge of "
                         "the lid.", "Move it further in, or turn it.", mount_id=m.id, fix=fix,
                         fix_label=fix_label))
    elif mounts.clearance(p, m) < -1e-6:
        if has_sliding_lid(p):
            low = p.outer_height + 0.5 - mounts.board_bottom(p, m) + mounts.underside(m)
            if low > 1e-6:
                longer = math.ceil((m.length + low) * 2) / 2
                out.append(Issue(ERROR, f"{name}: the board would hit the walls beside the sliding "
                                 "lid.", f"Make the posts at least {_mm(longer)} long.",
                                 mount_id=m.id, fix_values={"length": longer},
                                 fix_label=f"Make the posts {_mm(longer)} long"))
        else:
            better = fix if fix is not None and mounts.clearance(p, m, *fix) >= -1e-6 else None
            out.append(Issue(WARNING, f"{name}: the board sticks out past the edge of the lid.",
                             "That works, but it's easy to knock against. Move or turn it, or make "
                             "the box bigger.", mount_id=m.id, fix=better,
                             fix_label=fix_label if better else ""))
    if guided:
        out.append(Issue(INFO, f"{name}: this board has no screw holes, so on the lid only its "
                         "corner guides hold it.", "Hold it down with a strip of tape or a rubber "
                         "band if the box moves around.", mount_id=m.id))
    if mounts.is_fan(m):
        d = mounts.fan_opening(m)
        if flat_clearance(p, LID, m.u, m.v) < d / 2 - 1e-6:
            out.append(Issue(WARNING, f"{name}: part of the fan's opening is over the edge of the box, "
                             "so less air gets through.", "Move it further in, or use a smaller fan.",
                             mount_id=m.id))
        out.append(Issue(INFO, f"{name}: the lid gets a round opening of {_mm(d)} for the fan to "
                         "blow through.", "Turn the fan so it blows the way you want: the arrow on "
                         "its side shows which way.", mount_id=m.id))
    r = mounts.post_radius(m)
    posts = mounts.post_positions(m)
    for hole in p.holes:
        if hole.surface == LID and any(point_near_opening(p, hole, x, y, r) for x, y in posts):
            out.append(Issue(WARNING, f"{hole_name(p, hole)} is under a post of {name}.",
                             "Move the hole or the posts.", hole.id))
    for label in p.labels:
        if label.surface != LID or not label.text.strip():
            continue
        hu, hv = label_half_extents(label)
        area = Hole(surface=LID, kind=RECT, width=2 * hu, height=2 * hv, u=label.u, v=label.v)
        if any(opening_gap(p, area, Hole(surface=LID, kind=ROUND, diameter=2 * r, u=x, v=y)) < 0
               for x, y in posts):
            out.append(Issue(WARNING, f"{label_name(p, label)} is under a post of {name}.",
                             "Move the text or the posts.", label_id=label.id))
    return out


def _check_mounts(p: Project) -> list[Issue]:
    out = []
    xs, ys = divider_positions(p) if has_dividers(p) else ([], [])
    div_top = divider_top(p)
    for m in p.mounts:
        name = mount_name(p, m)
        guided = mounts.has_guides(m)
        if m.inserts and not guided:
            insert = INSERTS.get(m.screw)
            if insert is None:
                out.append(Issue(WARNING, f"{name}: there are no heat-set inserts for {m.screw} "
                                 "screws.", "Use plain holes, or M2 to M4 screws.", mount_id=m.id))
            elif m.length < insert.depth + 0.6 - 1e-6:
                out.append(Issue(WARNING, f"{name}: the posts are too short for {m.screw} heat-set "
                                 f"inserts ({_mm(insert.depth)} deep).",
                                 f"Make the posts at least {_mm(insert.depth + 0.6)} tall.",
                                 mount_id=m.id))
        screw = mounts.SCREWS[m.screw]
        size = mounts.board_size(m)
        top = mounts.board_bottom(p, m) + (mounts.BOARD_THICKNESS if size else 0.0)
        top = max(top, mounts.holder_top(p, m))          # corner guides reach above the board
        ceiling = lid_ceiling(p)
        lid_mount, on_top = mounts.on_lid(m), mounts.on_top(m)
        if lid_mount:
            out += _check_lid_mount(p, m, name)
            if not p.lid.enabled or p.lid.style == SLIDING or guided:
                continue                             # nothing else to check until that's fixed
        if on_top and not p.lid.enabled:
            out += _check_top_mount(p, m, name)
            continue
        if mounts.is_custom(m) and not mounts.holes_on_board(m):
            what = "the hole is outside" if m.board == "custom1" else "the holes don't fit on"
            thing = "fan" if mounts.is_fan(m) else "board"
            out.append(Issue(ERROR, f"{name}: {what} the {thing}.",
                             f"Check the {thing}'s size and where the holes are.", mount_id=m.id))
            continue
        if mounts.is_fan(m) and mounts.fan_opening(m) < 5.0:
            out.append(Issue(ERROR, f"{name}: the screw holes are too close together for this screw "
                             "size.", "Check how far apart they are, or use smaller screws.",
                             mount_id=m.id))
            continue
        if on_top:
            out += _check_top_mount(p, m, name)
        below = mounts.underside(m)
        if below > 0 and m.length < mounts.shortest_post(m) - 1e-6:
            longer = mounts.roomy_post(m)
            out.append(Issue(WARNING, f"{name}: the parts under the board are about {_mm(below)} tall, "
                             f"but the posts are only {_mm(m.length)} long.",
                             "Make the posts longer, or change “Parts underneath” if yours are lower.",
                             mount_id=m.id, fix_values={"length": longer},
                             fix_label=f"Make the posts {_mm(longer)} long"))
        if m.board == "custom2" and m.spacing_x == 0 and m.spacing_y == 0:
            out.append(Issue(ERROR, f"{name}: both holes are in the same place.",
                             "Set how far apart the holes are.", mount_id=m.id))
            continue
        if top > ceiling and not mounts.with_lid(m):
            what = "board" if size else "posts"
            out.append(Issue(ERROR, f"{name}: the {what} would stick out of the top of the box.",
                             "Make the posts shorter or the box taller.", mount_id=m.id))
        room = mounts.clearance(p, m)
        need = mounts.needed_clearance(p, m)
        fix = mounts.clamp_mount(p, m, m.u, m.v) if room < need - 1e-6 else None
        fix_label = "Move to the nearest spot that fits"
        under_lip = lid_mount and has_lip(p)        # under the lid: measured inside its lip
        if on_top:
            pass                                    # its place on the lid: see _check_top_mount
        elif room < need - 1e-6 and lid_mount and has_threaded_lid(p):
            what = "board" if size else "posts"
            out.append(Issue(ERROR if room < 0 else WARNING, f"{name}: the {what} "
                             f"{'would hit' if room < 0 else 'nearly touches'} the container's neck "
                             "when the lid turns.", "Move it to the middle of the lid, or use a wider "
                             "container.", mount_id=m.id, fix=fix, fix_label=fix_label))
        elif room < 0 and under_lip:
            what = "board" if size else "posts"
            out.append(Issue(ERROR, f"{name}: the {what} would hit the lid's lip.",
                             "Move it further in, or turn it.", mount_id=m.id, fix=fix,
                             fix_label=fix_label))
        elif room < 0:
            what = "The board doesn't fit" if size else "A post runs into the wall"
            out.append(Issue(ERROR, f"{name}: {what[0].lower() + what[1:]} there.",
                             "Move it further in, or turn it.", mount_id=m.id, fix=fix,
                             fix_label=fix_label))
        elif room < need - 1e-6 and under_lip:
            out.append(Issue(WARNING, f"{name}: the board touches the lid's lip.",
                             "Leave at least 1 mm of room so the lid goes on easily.",
                             mount_id=m.id, fix=fix, fix_label=fix_label))
        elif room < need - 1e-6:
            what = "corner guides" if guided else "board"
            if need > 1.0:
                msg = f"{name}: the {what} would hit the lid's lip."
                hint = "Move it away from the wall, or make the posts shorter."
            else:
                msg = f"{name}: the {what} touch{'' if guided else 'es'} the wall."
                hint = "Leave at least 1 mm of room so it goes in easily."
            out.append(Issue(WARNING if need <= 1.0 else ERROR, msg, hint, mount_id=m.id,
                             fix=fix, fix_label=fix_label))
        if m.screw == "M1" and not guided:
            out.append(Issue(WARNING, f"{name}: holes for M1 screws are tiny ({screw.pilot} mm) and "
                             "may close up when printed.", "You may need to drill them out.",
                             mount_id=m.id))
        elif m.screw == "M1.6" and not guided:
            out.append(Issue(INFO, f"{name}: holes for M1.6 screws are small ({screw.pilot} mm).",
                             "If a screw won't go in, open the hole up with a 1.3 mm drill.",
                             mount_id=m.id))
        if m.length > 12 * mounts.post_radius(m):
            out.append(Issue(WARNING, f"{name}: the posts are tall and thin and may snap.",
                             "Use shorter posts." if guided else
                             "Use shorter posts or a bigger screw size.", mount_id=m.id))
        r = mounts.post_radius(m)
        posts = mounts.post_positions(m)
        reach = r + 0.8 + divider_fillet(p)
        if mounts.with_lid(m):
            pass                                    # dividers and floor holes: see _check_lid_mount
        elif any(abs(x - dx) < reach for x, _ in posts for dx in xs) or \
                any(abs(y - dy) < reach for _, y in posts for dy in ys):
            out.append(Issue(WARNING, f"{name}: a post stands on a divider.",
                             "Move the posts into a compartment.", mount_id=m.id))
        elif size and div_top > mounts.board_bottom(p, m):
            corners = mounts.outline_corners(m)
            lo_x, hi_x = min(c[0] for c in corners), max(c[0] for c in corners)
            lo_y, hi_y = min(c[1] for c in corners), max(c[1] for c in corners)
            if any(lo_x < x < hi_x for x in xs) or any(lo_y < y < hi_y for y in ys):
                out.append(Issue(WARNING, f"{name}: the board would rest on a divider.",
                                 "Move it into one compartment, or use lower dividers.",
                                 mount_id=m.id))
        for hole in p.holes:
            if not mounts.with_lid(m) and hole.surface == BOTTOM and any(
                    point_near_opening(p, hole, x, y, r) for x, y in posts):
                out.append(Issue(WARNING, f"{hole_name(p, hole)} is under a post of {name}.",
                                 "Move the hole or the posts.", hole.id))
        out += _check_frames(p, m, name)
    for a, b in itertools.combinations(p.mounts, 2):
        out += _check_stacking(p, a, b)
    return out


FRAME_ROOM = 0.5      # room kept between a board and a hole's strengthening frame


def _check_frames(p: Project, m, name: str) -> list[Issue]:
    """Does the board (or its corner guides) run into the frame around a strengthened
    wall hole?"""
    corners = mounts.board_corners(m)
    if not corners or not any(has_frame(p, h) for h in p.holes):
        return []
    outline = geometry.CrossSection([corners]).offset(FRAME_ROOM, geometry.JoinType.Miter)
    z = mounts.board_bottom(p, m)
    board = geometry.Manifold.extrude(outline, mounts.BOARD_THICKNESS).translate([0.0, 0.0, z])
    guides = geometry.guide_solid(p, m)
    out = []
    for hole in p.holes:
        frame = geometry.frame_solid(p, hole)
        if frame is None:
            continue
        hit = geometry.overlap_volume(board, frame) > 0.001
        if guides is not None and not hit and geometry.overlap_volume(guides, frame) > 0.001:
            out.append(Issue(ERROR, f"{name}: a corner guide runs into the frame around "
                             f"{hole_name(p, hole)}.",
                             "Move the board away from the wall, or turn off the hole's frame.",
                             mount_id=m.id))
        elif hit:
            out.append(Issue(ERROR, f"{name}: the board runs into the frame around "
                             f"{hole_name(p, hole)}.",
                             "Move the board away from the wall, change the post length, or turn "
                             "off the hole's frame.", mount_id=m.id))
    return out


def _swept_box(p: Project, m, other) -> tuple[float, float, float, float]:
    """The area a set covers, as far as `other` is concerned. Under a lid that screws on it
    passes over everything it can reach while turning."""
    if not (has_threaded_lid(p) and mounts.on_lid(m) and not mounts.on_lid(other)):
        return mounts.footprint_box(m)
    points = mounts.outline_corners(m) or mounts.post_positions(m)
    r = max(math.hypot(x, y) for x, y in points)
    r += 0.0 if mounts.board_size(m) else mounts.post_radius(m)
    return -r, r, -r, r


def _check_stacking(p: Project, a, b) -> list[Issue]:
    """Two sets of posts whose areas overlap, seen from above.

    That's fine when one board sits high enough above the other: flat boards
    are approved, boards with tall connectors get a reminder to check.
    """
    if mounts.on_top(a) != mounts.on_top(b):
        return []                                   # the lid is between them
    ax0, ax1, ay0, ay1 = _swept_box(p, a, b)
    bx0, bx1, by0, by1 = _swept_box(p, b, a)
    if ax1 <= bx0 or bx1 <= ax0 or ay1 <= by0 or by1 <= ay0:
        return []
    if mounts.on_lid(a) != mounts.on_lid(b):
        floor_set, lid_set = (b, a) if mounts.on_lid(a) else (a, b)
        room = mounts.reach(p, lid_set)[0] - mounts.reach(p, floor_set)[1]
        if room < mounts.STACK_AIR - 1e-6:
            return [Issue(ERROR, f"{mount_name(p, lid_set)} would run into {mount_name(p, floor_set)} "
                          "when the lid is on.", "Make the posts shorter, or move one of them so "
                          "they don't overlap.", mount_id=lid_set.id)]
        if not mounts.BOARDS[floor_set.board].flat or not mounts.BOARDS[lid_set.board].flat:
            return [Issue(INFO, f"{mount_name(p, lid_set)} is {_mm(room)} above "
                          f"{mount_name(p, floor_set)} when the lid is on.",
                          "Check that the tallest parts of both fit: their height varies between "
                          "board versions.", mount_id=lid_set.id)]
        return []
    # Both on the floor, both under the lid or both on it: "lower" is the one nearer its
    # surface, and heights are measured from that surface (down for posts under the lid).
    lower, upper = sorted((a, b), key=lambda m: m.length)
    low_name, up_name = mount_name(p, lower), mount_name(p, upper)
    lid = mounts.on_lid(a)
    above, taller, sits = ("below", "longer", "hangs") if lid else ("above", "taller", "sits")
    if mounts.has_guides(upper):
        # Its supports and corner guides stand on the floor, all over its area.
        return [Issue(ERROR, f"{up_name} can't sit above {low_name}: its supports and corner "
                      f"guides stand on the {'lid' if mounts.on_top(upper) else 'floor'}.",
                      "Move one of them so they don't overlap.",
                      mount_id=upper.id)]
    # The posts of the farther set reach past the nearer board: not through it.
    corners = mounts.outline_corners(lower)
    if corners:
        x0, x1 = min(c[0] for c in corners), max(c[0] for c in corners)
        y0, y1 = min(c[1] for c in corners), max(c[1] for c in corners)
        r = mounts.post_radius(upper)
        if upper.length > lower.length and any(
                x0 - r < x < x1 + r and y0 - r < y < y1 + r for x, y in mounts.post_positions(upper)):
            return [Issue(ERROR, f"A post of {up_name} would have to go through the board of "
                          f"{low_name}.", "Turn or move one of them so the posts are beside the "
                          "other board.", mount_id=upper.id)]
    lower_board = mounts.BOARD_THICKNESS if mounts.board_size(lower) else 0.0
    gap = upper.length - (lower.length + lower_board)       # between the two boards
    if not mounts.board_size(lower):
        if mounts.board_size(upper) and gap >= -1e-6:
            return []           # a single post under a board just supports it
        return [Issue(WARNING, f"{low_name} and {up_name} overlap.", "Move one of them.",
                      mount_id=b.id)]
    need = mounts.room_above(lower) + mounts.underside(upper)
    if gap < need - 1e-6:
        if gap <= 0:
            return [Issue(ERROR, f"{low_name} and {up_name} overlap at the same height.",
                          f"Move one of them, or make the posts of one at least {_mm(need - gap)} "
                          f"{taller} so it {sits} {above} the other.", mount_id=b.id)]
        return [Issue(ERROR, f"{up_name} {sits} only {_mm(gap)} {above} {low_name}, which needs "
                      f"{_mm(need)} of room {above} it.",
                      f"Make the posts of {up_name} {_mm(need - gap)} {taller}.", mount_id=upper.id)]
    if not mounts.BOARDS[lower.board].flat:
        what = mounts.BOARDS[lower.board].tall_parts or "parts"
        return [Issue(WARNING, f"{up_name} {sits} {_mm(gap)} {above} {low_name}. Check that the "
                      f"{what} of {low_name} fit {'above it' if lid else 'underneath'}.",
                      "Their height varies between board versions; measure yours.",
                      mount_id=upper.id)]
    return []


def _check_vent(hole: Hole, name: str) -> list[Issue]:
    out = []
    across = hole.width if hole.slot_direction == ALONG_V else hole.height
    if hole.slot > across:
        out.append(Issue(ERROR, f"The slots of {name} are wider than the vent itself.",
                         "Make the slots narrower or the vent bigger.", hole.id))
    if hole.gap < 1.2:
        out.append(Issue(WARNING, f"The strips between the slots of {name} are only {_mm(hole.gap)} "
                         "and may break.", "A gap of 1.5 to 2 mm is stronger.", hole.id))
    if hole.slot < 1.2:
        out.append(Issue(WARNING, f"The slots of {name} are only {_mm(hole.slot)} wide and may "
                         "close up when printed.", "1.5 mm or wider is more reliable.", hole.id))
    return out


def _near_screw_column(p: Project, hole: Hole) -> bool:
    """Is a wall hole stopped by a corner column (rather than by the wall's end)?"""
    if not has_corner_columns(p) or hole.surface not in (FRONT, BACK, LEFT, RIGHT):
        return False
    span = p.inner_width if hole.surface in (FRONT, BACK) else p.inner_depth
    reach = abs(hole.u) + hole.half_extents[0]
    room_with_column = span / 2 - wall_corner_zone(p, hole.surface) - reach
    room_without = span / 2 - p.inner_corner_radius - reach
    return room_with_column < MIN_EDGE <= room_without


def _on_neck(p: Project, hole: Hole) -> bool:
    if not has_threaded_lid(p) or hole.surface in (BOTTOM, LID):
        return False
    z = p.outer_height / 2 + hole.v
    return z + hole.half_extents[1] > thread_sizes(p).slope_bottom


def _in_slide_groove(p: Project, hole: Hole) -> bool:
    if not has_sliding_lid(p) or hole.surface in (BOTTOM, LID):
        return False
    z = p.outer_height / 2 + hole.v
    return z + hole.half_extents[1] > slide_groove(p)[0]


def _behind_lip(p: Project, hole: Hole) -> bool:
    if not has_lip(p) or hole.surface in (BOTTOM, LID):
        return False
    z = p.outer_height / 2 + hole.v
    return z + hole.half_extents[1] > p.outer_height - lid_reach(p)


PART_NAMES = {"body": "box", "lid": "lid"}


def _check_printer(p: Project, parts: geometry.Parts, printer: printers.Printer) -> list[Issue]:
    out = []
    sizes = {}
    for name, solid in parts.printable().items():
        lo, hi = geometry._bounds(solid)
        sizes[name] = tuple(float(hi[i] - lo[i]) for i in range(3))
    bed = f"{printer.width:g} × {printer.depth:g} × {printer.height:g} mm"
    for name, size in sizes.items():
        label = PART_NAMES[name] if p.shape == BOX or name == "lid" else "container"
        if not printers.fits(size, printer):
            out.append(Issue(WARNING, f"The {label} ({_mm3(size)}) doesn't fit on your "
                             f"{printer.name} ({bed}).",
                             "Make it smaller, or print it on a bigger printer."))
    if len(sizes) == 2 and all(printers.fits(s, printer) for s in sizes.values()) \
            and not printers.fit_together(list(sizes.values()), printer):
        body = "box" if p.shape == BOX else "container"
        out.append(Issue(INFO, f"The {body} and the lid don't fit on your {printer.name}'s plate "
                         "at the same time.", "Print them one after the other."))
    # Walls print best as a whole number of lines from the nozzle.
    nozzle = printer.nozzle
    for attr, value, what in (("wall", p.wall, "Walls"),
                              ("dividers.thickness", p.dividers.thickness, "Dividers")):
        if attr.startswith("dividers") and not has_dividers(p):
            continue
        count = printers.lines(value, nozzle)
        better = printers.solid_lines(value, nozzle)
        if count < 2 - 1e-6:
            out.append(Issue(WARNING, f"{what} of {_mm(value)} are too thin for your "
                             f"{nozzle:g} mm nozzle.", f"It needs at least {_mm(2 * nozzle)} "
                             "(two lines of plastic).", fix_values={attr: better},
                             fix_label=f"Make them {_mm(better)}"))
        elif abs(count - round(count)) > 0.15:
            out.append(Issue(INFO, f"{what} of {_mm(value)} are {count:.1f} lines of your "
                             f"{nozzle:g} mm nozzle.", f"{_mm(better)} ({round(better / nozzle)} "
                             "lines) prints more solidly.", fix_values={attr: better},
                             fix_label=f"Make them {_mm(better)}"))
    return out


def _mm3(size) -> str:
    return " × ".join(f"{v:.0f}" for v in size) + " mm"


def _check_geometry(p: Project, parts: geometry.Parts, count_pieces: bool = True) -> list[Issue]:
    out = []
    for label, solid in (("box", parts.body), ("lid", parts.lid)):
        if solid is None:
            continue
        if not geometry.is_valid_solid(solid):
            out.append(Issue(ERROR, f"The {label} could not be built correctly.",
                             "Try different measurements. If this keeps happening, please report it."))
            continue
        pieces = geometry.piece_count(solid) if count_pieces else 1
        if pieces > 1:
            out.append(Issue(ERROR, f"The {label} would fall apart into {pieces} separate pieces.",
                             "Holes are probably cutting it apart. Make them smaller or move them."))
    if parts.lid is not None and geometry.overlap_volume(parts.body, parts.lid) > 0.01:
        out.append(Issue(ERROR, "The lid bumps into the box and would not fit.",
                         "Use a looser fit or check the lid's lip size."))
    return out
