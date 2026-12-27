"""Optional end-to-end check: exported STLs must load and slice in a real slicer.

Runs only when PrusaSlicer is installed (e.g. `sudo apt install prusa-slicer`).
"""

import shutil
import subprocess
from pathlib import Path

import pytest

from threedn00b import mounts, project_io, templates, validation
from threedn00b.model import CYLINDER, LID_TOP, SCREWED, WEATHER, default_project

SLICER = shutil.which("prusa-slicer")
EXAMPLES = sorted((Path(__file__).parent.parent / "examples").glob("*.3dn00b"))

pytestmark = pytest.mark.skipif(SLICER is None, reason="PrusaSlicer is not installed")


@pytest.mark.parametrize("path", EXAMPLES, ids=[p.stem for p in EXAMPLES])
def test_examples_slice_in_prusaslicer(path, tmp_path):
    project = project_io.load_project(path)
    for stl in project_io.export_stl_files(project, tmp_path, path.stem):
        info = subprocess.run([SLICER, "--info", str(stl)], capture_output=True, text=True,
                              timeout=120).stdout
        assert "manifold = yes" in info, info
        assert "number_of_parts =  1" in info, info
        gcode = stl.with_suffix(".gcode")
        result = subprocess.run([SLICER, "--export-gcode", "--center", "100,100", str(stl),
                                 "-o", str(gcode)], capture_output=True, text=True, timeout=600)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "estimated printing time" in gcode.read_text()


@pytest.mark.parametrize("path", EXAMPLES, ids=[p.stem for p in EXAMPLES])
def test_examples_open_as_3mf_in_prusaslicer(path, tmp_path):
    project = project_io.load_project(path)
    out = project_io.export_3mf_file(project, tmp_path, path.stem)
    info = subprocess.run([SLICER, "--info", str(out)], capture_output=True, text=True,
                          timeout=120).stdout
    parts = 2 if project.lid.enabled else 1
    assert info.count("manifold = yes") == parts, info
    gcode = out.with_suffix(".gcode")
    result = subprocess.run([SLICER, "--export-gcode", str(out), "-o", str(gcode)],
                            capture_output=True, text=True, timeout=600)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("key", list(templates.TEMPLATES))
def test_templates_slice_in_prusaslicer(key, tmp_path):
    project = templates.from_template(key)
    for stl in project_io.export_stl_files(project, tmp_path, key):
        result = subprocess.run([SLICER, "--export-gcode", "--center", "100,100", str(stl),
                                 "-o", str(stl.with_suffix(".gcode"))],
                                capture_output=True, text=True, timeout=600)
        assert result.returncode == 0, result.stdout + result.stderr


def _weather_lid(p):
    p.lid.style = WEATHER


def _weather_lid_round(p):
    p.set_shape(CYLINDER)
    p.lid.style = WEATHER


def _posts_on_a_flat_lid(p):
    p.lid.style = SCREWED
    p.mounts = [mounts.new_mount(p, "rpi-cam3", LID_TOP)]


def _posts_on_a_lid_with_a_lip(p):
    p.mounts = [mounts.new_mount(p, "rpi-cam3", LID_TOP)]


@pytest.mark.parametrize("change,needs_supports", [
    (_weather_lid, False), (_weather_lid_round, False), (_posts_on_a_flat_lid, False),
    (_posts_on_a_lid_with_a_lip, True)])
def test_our_word_on_supports_is_the_slicers(change, needs_supports, tmp_path):
    project = default_project()
    project.lid.enabled = True
    change(project)
    assert any("supports" in i.hint for i in validation.check(project)
               if i.level == validation.WARNING) == needs_supports
    warned = ""
    for stl in project_io.export_stl_files(project, tmp_path, "lid"):
        result = subprocess.run([SLICER, "--export-gcode", "--center", "100,100", str(stl),
                                 "-o", str(stl.with_suffix(".gcode"))],
                                capture_output=True, text=True, timeout=600)
        assert result.returncode == 0, result.stdout + result.stderr
        warned += "".join((result.stdout + result.stderr).partition("print warning")[1:])
    assert ("Consider enabling supports" in warned) == needs_supports, warned
