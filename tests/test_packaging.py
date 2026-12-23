"""Task 5.1: the wheel carries the player, the schema and the bundled lessons, and an installed
cardinal runs without a checkout next to it.

The wheel is built from a copy of the tracked source in a temporary folder (so the repository
gets no `build/` clutter) with pip's normal isolated build, which fetches a current setuptools.
It is then unpacked and run with that copy first on the path and the working directory somewhere
unrelated, the way an installed package is run.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

import pytest

from serverkit import ROOT, clean_env

SOURCE_FILES = ["pyproject.toml", "setup.py", "MANIFEST.in", "README.md", "LICENSE"]
SOURCE_DIRS = ["src", "web", "schema", "docs"]


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> dict:
    work = tmp_path_factory.mktemp("package")
    tree = work / "tree"
    tree.mkdir()
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info", "node_modules")
    for name in SOURCE_FILES:
        shutil.copy2(ROOT / name, tree / name)
    for name in SOURCE_DIRS:
        shutil.copytree(ROOT / name, tree / name, ignore=ignore)
    out = work / "wheels"
    done = subprocess.run(
        [sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "--quiet", "-w", str(out)],
        cwd=tree, capture_output=True, text=True, timeout=300,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    [wheel] = out.glob("cardinal-*.whl")
    unpacked = work / "installed"
    with zipfile.ZipFile(wheel) as z:
        names = z.namelist()
        z.extractall(unpacked)
    return {"wheel": wheel, "names": names, "installed": unpacked, "work": work}


def run_installed(built: dict, *args: str, env: dict[str, str] | None = None, timeout: int = 60):
    """`python -m cardinal.cli ...` with the unpacked wheel in front, from an unrelated folder."""
    cwd = built["work"] / "elsewhere"
    cwd.mkdir(exist_ok=True)
    return subprocess.run(
        [sys.executable, "-m", "cardinal.cli", *args],
        cwd=cwd, capture_output=True, text=True, timeout=timeout,
        env=clean_env({"PYTHONPATH": str(built["installed"]), **(env or {})}),
    )


def test_the_wheel_bundles_exactly_the_player_and_the_schema(built):
    tracked = subprocess.check_output(["git", "ls-files", "web", "schema"], cwd=ROOT, text=True).split()
    bundled = {n.removeprefix("cardinal/_assets/") for n in built["names"] if n.startswith("cardinal/_assets/")}
    assert sorted(set(tracked) - bundled) == []
    assert sorted(bundled - set(tracked)) == []
    assert not [n for n in built["names"] if "__pycache__/" in n and "_assets" in n]


def test_the_wheel_carries_the_migrations_and_the_command(built):
    assert "cardinal/server/migrations/001_initial.sql" in built["names"]
    entry = (built["installed"] / "cardinal-0.1.0.dist-info" / "entry_points.txt").read_text()
    assert re.search(r"^cardinal = cardinal\.cli:main$", entry, re.M)


def test_the_wheel_carries_the_authoring_guide_and_an_installed_cardinal_can_read_it(built):
    assert "cardinal/mcp_server/authoring_guide.md" in built["names"]
    code = "from cardinal.mcp_server import guide; print(guide.text().splitlines()[0])"
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=built["work"] / "installed", capture_output=True, text=True,
        env=clean_env({"PYTHONPATH": str(built["installed"])}),
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "# Cardinal authoring guide"


def test_an_installed_cardinal_finds_its_bundled_files_not_a_checkout(built):
    code = "from cardinal import paths; print(paths.repo_root()); print(paths.schema_path().is_file(), paths.widgets_dir().is_dir(), paths.bundled_lessons_dir().is_dir())"
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=built["work"] / "installed", capture_output=True, text=True,
        env=clean_env({"PYTHONPATH": str(built["installed"])}),
    )
    assert done.returncode == 0, done.stderr
    root, found = done.stdout.splitlines()
    assert Path(root) == built["installed"] / "cardinal" / "_assets"
    assert found == "True True True"


def test_an_installed_cardinal_imports_the_bundled_lessons_and_serves_the_player(built, tmp_path):
    data = tmp_path / "data"
    done = run_installed(built, "import", "--bundled", "--data-dir", str(data))
    assert done.returncode == 0, done.stdout + done.stderr
    assert "4 lesson(s) imported" in done.stdout

    from serverkit import spawn_serve, wait_for_address

    proc = spawn_serve(["--port", "0", "--data-dir", str(data)], {"PYTHONPATH": str(built["installed"])})
    try:
        address, _ = wait_for_address(proc)
        base = re.sub(r"//[^:/]+:", "//127.0.0.1:", address)

        def fetch(path: str):
            with urllib.request.urlopen(base + path, timeout=10) as r:
                return r.status, r.headers.get("content-type", ""), r.read()

        assert fetch("healthz")[0] == 200
        status, kind, body = fetch("")
        assert status == 200 and kind.startswith("text/html") and b"<title>" in body
        assert fetch("manifest.webmanifest")[0] == 200
        assert fetch("icons/icon-512.png")[:2] == (200, "image/png")
        assert fetch("vendor/katex/katex.mjs")[0] == 200
        status, kind, sw = fetch("sw.js")
        assert status == 200 and b"__CARDINAL_" not in sw  # the placeholders were filled in
        lessons = json.loads(fetch("api/lessons")[2])["lessons"]
        assert len(lessons) == 4
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_an_installed_cardinal_validates_lessons_against_the_bundled_schema(built):
    lesson = ROOT / "web" / "lessons" / "regression" / "regression-you-can-push.json"
    done = run_installed(built, "validate", str(lesson))
    assert done.returncode == 0, done.stdout + done.stderr
