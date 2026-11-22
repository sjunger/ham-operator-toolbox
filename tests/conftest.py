import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def eigenes_home(tmp_path, monkeypatch):
    """Jeder Test bekommt eigene Konfigurations- und Datenordner."""
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path / "home"))
    yield
