import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)


@pytest.fixture(autouse=True)
def hermes_home(tmp_path, monkeypatch):
    """Every test gets an empty HERMES_HOME and no MICP_* from the real environment."""
    home = tmp_path / "hermes"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.delenv("MICP_URL", raising=False)
    monkeypatch.delenv("MICP_TOKEN", raising=False)
    return home
