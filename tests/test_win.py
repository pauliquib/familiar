# Windows: párování session s oknem terminálu přes konzoli (Windows Terminal má všechna okna
# v jednom procesu) a lišta se záložkami. Rozmístění s klíčem „volno“ běží na všech systémech.
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from familiar import hub, rozmisteni

jen_windows = pytest.mark.skipif(os.name != "nt", reason="jen Windows")

AREA = {"x": 0, "y": 48, "width": 2560, "height": 1392}
OKNO = 5001         # hwnd okna Windows Terminalu


def terminal(**zmeny):
    """Okno Windows Terminalu: lišta 40 px, záložky do x = 700, tlačítka okna od x = 1150."""
    w = {"internalId": str(OKNO), "resourceClass": "CASCADIA_HOSTING_WINDOW_CLASS", "caption": "✳ Claude Code",
         "pid": -OKNO, "normalWindow": True, "dialog": False, "minimized": False, "onAllDesktops": True,
         "desktops": [], "activities": [], "frameGeometry": {"x": 100, "y": 300, "width": 1200, "height": 700},
         "clientGeometry": {"x": 100, "y": 340, "width": 1200, "height": 660}, "volno": (700, 1150)}
    w.update(zmeny)
    return w


def nase(caption, w, h):
    return {"internalId": caption, "resourceClass": "familiar", "caption": caption, "pid": 1, "normalWindow": False,
            "dialog": False, "minimized": False, "onAllDesktops": True, "desktops": [], "activities": [],
            "frameGeometry": {"x": 0, "y": 0, "width": w, "height": h},
            "clientGeometry": {"x": 0, "y": 0, "width": w, "height": h}}


def postavicka(strana="vpravo", chuze=0):
    return nase(f"familiar|{-OKNO}|idle|0|{strana}|150|4|8|navrchu|vpravo-dole|7|{chuze}", 48, 48)


def rozmisti(*okna, pruchodu=1):
    """{(metoda, číslo): poslední hodnota} hlášení; polohy zůstanou v oknech."""
    hlaseni = {}
    r = rozmisteni.Rozmisteni(hlas=lambda m, n, v: hlaseni.__setitem__((m, n), v))
    for _ in range(pruchodu):
        r.layout(rozmisteni.Plocha(list(okna), oblast=AREA))
    return hlaseni


def test_postavicka_sedi_na_liste_se_zalozkami():
    p = postavicka()
    h = rozmisti(terminal(), p)
    g = p["frameGeometry"]
    assert (g["x"], g["y"] + g["height"]) == (1300 - 150 - 4 - 48, 342)     # vlevo od tlačítek, stojí na liště
    assert h["meze", "7"] == str(g["x"] - 700 - 4)      # procházka jen k záložkám


def test_postavicka_vlevo_stoji_az_za_zalozkami():
    p = postavicka("vlevo")
    h = rozmisti(terminal(), p)
    assert p["frameGeometry"]["x"] == 704
    assert h["meze", "7"] == str(1150 - 704 - 48)


def test_titulek_jen_ve_volnem_miste_a_nic_nezakryva():
    t = nase(f"familiar-titulek|{-OKNO}|3|200", 200, 40)
    p = postavicka()
    h = rozmisti(terminal(), p, t, pruchodu=2)
    x = t["frameGeometry"]["x"]
    assert x >= 700 and x + 200 <= p["frameGeometry"]["x"]
    lista = h["lista", "3"].split("|")[0].split(",")
    assert lista[7:] == ["0", "0"]          # původní text je v záložce, nezakrývá se


def test_okno_u_horniho_okraje_postavicka_nevisi_v_textu():
    t = terminal(frameGeometry={"x": 100, "y": 48, "width": 1200, "height": 700},
                 clientGeometry={"x": 100, "y": 89, "width": 1200, "height": 659})
    p = postavicka()
    p["frameGeometry"]["height"] = 64
    rozmisti(t, p)
    assert p["frameGeometry"]["y"] == 27        # spodek na liště, přes okraj jen místo nad hlavou
    del t["volno"]
    rozmisti(t, p)
    assert p["frameGeometry"]["y"] == 48        # jiné terminály beze změny


def test_titulek_bez_zakryvani_nema_podklad():
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QApplication

    from familiar.titulek_kresba import Kresba
    app = QApplication.instance() or QApplication([])
    assert app
    for zakryva, kryti in ((True, 255), (False, 0)):
        k = Kresba()
        k.zakryva = zakryva
        img = QImage(200, 40, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        k.kresli(p, QRectF(0, 0, 200, 40), "x", 0.0)
        p.end()
        assert img.pixelColor(1, 1).alpha() == kryti


# --- párování procesu s oknem ---

STROM = {50: ("claude", 40), 40: ("pwsh", 30), 30: ("explorer", 0), 80: ("claude", 70), 70: ("wezterm-gui", 30),
         90: ("claude", 30)}


@pytest.fixture
def strom(monkeypatch):
    if os.name != "nt":
        pytest.skip("jen Windows")
    from familiar import win
    monkeypatch.setattr(hub, "_stat", STROM.get)
    monkeypatch.setattr(win, "procesy", lambda cerstve=False: STROM)
    monkeypatch.setattr(win, "konzole", lambda cerstve=False: {40: OKNO})
    monkeypatch.setattr(win, "_trida_okna", lambda h: win.WT_OKNO)
    return win


def test_terminal_je_okno_konzole_jinak_proces(strom):
    assert hub.find_terminal(50) == -OKNO       # Windows Terminal mezi předky není, rozhodne okno
    assert hub.find_terminal(80) == 70          # emulátor mezi předky
    assert hub.find_terminal(90) is None
    assert hub.find_terminal(50, terminals={"kitty"}) is None      # Windows Terminal vyřazený v configu


def test_samostatne_okno_konzole(strom, monkeypatch):
    monkeypatch.setattr(strom, "_trida_okna", lambda h: strom.KONZOLE_OKNO)
    assert hub.find_terminal(50, terminals={"kitty"}) == -OKNO


def test_tty_je_proces_ktery_zalozil_konzoli(strom):
    assert hub.tty_of(50) == 40


@jen_windows
def test_konzole_cte_skutecna_okna():
    from familiar import win
    for pid, hwnd in win.konzole(cerstve=True).items():
        assert pid > 0 and win._trida_okna(hwnd) in (win.WT_OKNO, win.KONZOLE_OKNO)


@jen_windows
def test_bezi_a_jmeno_procesu():
    from familiar import titulek_okno, win
    assert titulek_okno._zije(os.getpid()) and not titulek_okno._zije(None)
    assert titulek_okno._jmeno_procesu(-OKNO) == win.WT_PROCES
