import os, tempfile

import pytest

if os.name == "nt":
    # Windows berou domovskou složku z USERPROFILE a APPDATA, ne z HOME. Bez tohoto by testy
    # (instalace, config, hooky) přepsaly skutečné ~/.claude/settings.json a ~/.config uživatele.
    # Platí už při importu testů; setenv("HOME", …) v testech pak přesměruje všechny proměnné.
    def _domov(d):
        return {"USERPROFILE": d, "LOCALAPPDATA": os.path.join(d, "AppData", "Local"),
                "APPDATA": os.path.join(d, "AppData", "Roaming")}

    _docasny = tempfile.mkdtemp(prefix="familiar-testy-")
    os.environ.update(_domov(_docasny), HOME=_docasny)
    for _v in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_BIN_HOME",
               "CODEX_HOME", "GEMINI_CLI_HOME", "CLAUDE_CONFIG_DIR"):
        os.environ.pop(_v, None)
    _setenv = pytest.MonkeyPatch.setenv

    def _setenv_domov(self, name, value, prepend=None):
        _setenv(self, name, value, prepend)
        if name == "HOME":
            for k, v in _domov(str(value)).items():
                _setenv(self, k, v)
    pytest.MonkeyPatch.setenv = _setenv_domov


@pytest.fixture(autouse=True)
def _prazdny_xdg_config(tmp_path_factory, monkeypatch):
    """Testy nečtou uživatelovo ~/.config (kwinrc, kdeglobals …): výchozí hodnoty z něj
    počítané (okno.odsazeni, barvy lišty) by se jinak lišily podle počítače."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg-config")))
