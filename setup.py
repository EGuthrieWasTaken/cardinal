"""Packaging hook: bundle the player and the lesson schema into the wheel.

Everything else lives in pyproject.toml. The server serves the player (`web/`) and checks
lessons against the schema (`schema/`), and in a checkout both are folders at the repository
root. A wheel cannot reach outside the package, so building one copies them to
`cardinal/_assets/`, which `cardinal.paths` falls back to when there is no checkout.
"""

from pathlib import Path
import shutil

from setuptools import setup
from setuptools.command.build_py import build_py

HERE = Path(__file__).resolve().parent
BUNDLED = ("web", "schema")
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules", ".DS_Store")


class BuildPy(build_py):
    def run(self) -> None:
        super().run()
        if self.editable_mode:  # a development install uses the checkout directly
            return
        target = Path(self.build_lib) / "cardinal" / "_assets"
        shutil.rmtree(target, ignore_errors=True)
        for name in BUNDLED:
            source = HERE / name
            if not source.is_dir():
                raise SystemExit(f"cannot build: {source} is missing, so the wheel would have no player")
            shutil.copytree(source, target / name, ignore=SKIP)


setup(cmdclass={"build_py": BuildPy})
