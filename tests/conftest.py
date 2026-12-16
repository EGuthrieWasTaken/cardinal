import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(autouse=True)
def _widgets_dir(monkeypatch):
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(Path(__file__).parent / "fixtures" / "widgets"))
