import pytest


@pytest.fixture(autouse=True)
def _prazdny_xdg_config(tmp_path_factory, monkeypatch):
    """Testy nečtou uživatelovo ~/.config (kwinrc, kdeglobals …): výchozí hodnoty z něj
    počítané (okno.odsazeni, barvy lišty) by se jinak lišily podle počítače."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg-config")))
